"""Scan the files of a run, one process or several, into the items the report lists."""

from __future__ import annotations

import bisect
import csv
import multiprocessing
import re
import warnings
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import NamedTuple

from ._counting import Counted
from ._item import Item
from ._masking import masked, printable, redacted
from ._paths import relative, shown
from ._setup import build
from ..readers import Document, read
from ..scanner import Scanner
from ..scanner._config import Config
from ..types import Support


_WORKER: tuple[Scanner, Counted | None, float]
_SPECIAL_VALUES = "each matching value is special-use"


class Outcome(NamedTuple):
    """What reading one file gave: its items, its problem, and what the adjudicator was asked."""

    items: list[Item] | None
    problem: str | None
    asked: int = 0
    unanswered: int = 0
    warnings: tuple[str, ...] = ()


def outcomes(
    scanner: Scanner,
    counter: Counted | None,
    config: Config | None,
    paths: Sequence[Path],
    threshold: float,
    workers: int,
) -> Iterator[Outcome]:
    """Yield the outcome of each path in order.

    Workers are forked from the built-in scanner where the platform offers `fork`; with a `config`,
    and where it does not, each worker is spawned and builds its own scanner from `config`.
    """

    size = min(workers, len(paths))

    if size <= 1:
        yield from (_scan_file(scanner, counter, path, threshold) for path in paths)

        return

    global _WORKER
    forked = config is None and "fork" in multiprocessing.get_all_start_methods()

    if forked:
        _warm(scanner)
        _WORKER = (scanner, counter, threshold)

    context = multiprocessing.get_context("fork" if forked else "spawn")

    with ProcessPoolExecutor(
        size,
        mp_context=context,
        initializer=_start_worker,
        initargs=(threshold, config),
    ) as pool:
        biggest_first = sorted(range(len(paths)), key=lambda index: -_size(paths[index]))
        futures = {index: pool.submit(_scan_in_worker, paths[index]) for index in biggest_first}

        for index in range(len(paths)):
            yield futures[index].result()


def _warm(scanner: Scanner) -> None:
    # What a first scan loads is loaded once here, so every forked worker inherits it.
    scanner.scan(
        "+1 202 555 0143 ada@example.org 4111 1111 1111 1111 "
        + "Zk3Qp9xY"
        + "t2LmW8vB"
        + "1nRc7HjD",
    )


def _start_worker(threshold: float, config: Config | None) -> None:
    global _WORKER

    if "_WORKER" not in globals():
        built = build(config)
        _WORKER = (built.scanner, built.counter, threshold)


def _scan_in_worker(path: Path) -> Outcome:
    scanner, counter, threshold = _WORKER

    return _scan_file(scanner, counter, path, threshold)


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _scan_file(scanner: Scanner, counter: Counted | None, path: Path, threshold: float) -> Outcome:
    if counter is None:
        return _outcome(scanner, path, threshold)

    asked, unanswered = counter.asked, counter.unanswered

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        outcome = _outcome(scanner, path, threshold)

    return outcome._replace(
        asked=counter.asked - asked,
        unanswered=counter.unanswered - unanswered,
        warnings=tuple(dict.fromkeys(redacted(scanner, str(w.message)) for w in caught)),
    )


def _outcome(scanner: Scanner, path: Path, threshold: float) -> Outcome:
    try:
        return Outcome(_scan(scanner, path, threshold), None)
    except RecursionError:
        return Outcome(None, redacted(scanner, f"{shown(path)}: nested too deeply to read"))
    except (OSError, ValueError, ImportError, csv.Error) as error:
        return Outcome(None, redacted(scanner, f"{shown(path)}: {error}"))


def _scan(scanner: Scanner, path: Path, threshold: float) -> list[Item] | None:
    documents = read(path, relative(path))

    if not documents:
        return None

    items: list[Item] = []

    for document in documents:
        if document.text is None:
            items += _field_items(scanner, document, threshold)
        else:
            items += _text_items(scanner, document.name, document.text, threshold)

    return items


def _field_items(scanner: Scanner, document: Document, threshold: float) -> list[Item]:
    verdicts = scanner.classify(list(document.fields))
    keys = dict.fromkeys(
        field.path[1:end] for field in document.fields for end in range(2, len(field.path) + 1)
    )

    return [
        *(
            Item(
                document.name,
                verdict.entity,
                verdict.score,
                field=_key(scanner, verdict.path[1:]),
                special_use=_special_values(verdict.support),
            )
            for verdict in verdicts
            if verdict.entity is not None and verdict.score >= threshold
        ),
        *(
            Item(
                document.name,
                leak.entity,
                leak.score,
                field=_key(scanner, verdict.path[1:]),
                values=leak.distinct,
                special_use=_SPECIAL_VALUES if leak.special_use else None,
            )
            for verdict in verdicts
            for leak in verdict.leaks
            if leak.score >= threshold
        ),
        *_named(scanner, document.name, list(keys), threshold),
    ]


def _text_items(scanner: Scanner, name: str, text: str, threshold: float) -> list[Item]:
    breaks = [match.start() for match in re.finditer("\n", text)]

    return [
        Item(
            name,
            finding.entity,
            finding.score,
            line=(line := bisect.bisect_left(breaks, finding.start)) + 1,
            column=finding.start - (breaks[line - 1] + 1 if line else 0) + 1,
            excerpt=masked(text[finding.start : finding.end], finding.decoded),
            special_use=finding.special_use,
        )
        for finding in scanner.scan(text)
        if finding.score >= threshold
    ]


def _named(
    scanner: Scanner,
    name: str,
    keys: Sequence[tuple[str, ...]],
    threshold: float,
) -> list[Item]:
    items = []

    for key in keys:
        if found := [f for f in scanner.scan(key[-1]) if f.score >= threshold]:
            best = max(found, key=lambda finding: finding.score)
            items.append(
                Item(
                    name,
                    best.entity,
                    best.score,
                    field=_key(scanner, key),
                    excerpt=masked(key[-1][best.start : best.end], best.decoded),
                    named=True,
                    special_use=best.special_use,
                ),
            )

    return items


def _key(scanner: Scanner, key: Sequence[str]) -> str:
    return ".".join(_field_name(scanner, name) for name in key)


def _field_name(scanner: Scanner, name: str) -> str:
    return masked(name) if scanner.scan(name) else printable(name)


def _special_values(support: Sequence[Support]) -> str | None:
    matched = [entry for entry in support if entry.share is not None]

    return _SPECIAL_VALUES if matched and all(entry.special_use for entry in matched) else None
