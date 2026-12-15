"""What a run scans with: the config it reads, if any, and the scanner built from it."""

from __future__ import annotations

import os
import shlex
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, NamedTuple

from ._counting import Counted
from ._files import Target
from ._paths import nearby
from ._search import only
from ._trust import standing
from ..scanner import Scanner
from ..scanner._assembly import assemble
from ..scanner._config import CONFIG_FILE, Config, check
from ..scanner._contract import Detector


__all__ = ["Built", "Setup", "build", "default_workers", "footnotes", "prepare"]

_TRUSTED, _NAMED = "trusted", "named"
_WAYS = "pass --config FILE or --no-config, or run shtum once for each config"
_NER_THREADS = 4
_NER_WORKER_MEMORY = 4 * 2**30


class Built(NamedTuple):
    """A scanner, its counting adjudicator where it has one, and the detectors a config added."""

    scanner: Scanner
    counter: Counted | None
    added: tuple[Detector, ...]


class Setup(NamedTuple):
    """The config a run reads, how it came to be read, and what was built from it."""

    config: Config | None
    how: Literal["trusted", "named"] | None
    built: Built


def prepare(config_file: Path | None, no_config: bool, targets: Sequence[Target]) -> Setup:
    """Return the setup of a run: the config named, else the trusted one the paths reach, else none.

    Raises `ValueError` for targets that reach different configs, for a config found that is not
    trusted or changed since, for one that cannot be read, and for one that is invalid, listing
    every problem.
    """

    if no_config:
        return Setup(None, None, build(None))

    path = config_file if config_file is not None else only(CONFIG_FILE, targets, "config", _WAYS)

    if path is None:
        return Setup(None, None, build(None))

    shown = nearby(path)

    try:
        data = path.read_bytes()
    except OSError as error:
        raise ValueError(f"{shown}: cannot read the config: {error.strerror}") from error

    if config_file is None:
        _require_trusted(shown, standing(path, data))

    config, problems = check(data, Path(shown))

    return Setup(
        config,
        _NAMED if config_file is not None else _TRUSTED,
        build(config, problems),
    )


def build(config: Config | None, problems: Sequence[str] = ()) -> Built:
    """Build the scanner `config` describes, the built-in one for None.

    Raises `ValueError` listing `problems` and every problem building finds.
    """

    if config is None:
        return Built(Scanner(), None, ())

    if _runs_ner(config):
        os.environ.setdefault("OMP_NUM_THREADS", str(_NER_THREADS))

    parts = assemble(config, problems)
    counter = None if parts.adjudicator is None else Counted(parts.adjudicator)

    return Built(
        Scanner(parts.detectors, taxonomy=parts.taxonomy, adjudicator=counter),
        counter,
        parts.added,
    )


def default_workers(config: Config | None, cpus: int, memory: int | None) -> int:
    """Return how many files are read at once when `--workers` is not given.

    One per usable CPU. With `ner`, one per four, each worker's model running four threads, and no
    more than `memory` bytes hold models; a `memory` of None sets no such bound.
    """

    if config is None or not _runs_ner(config):
        return cpus

    workers = cpus // _NER_THREADS

    if memory is not None:
        workers = min(workers, memory // _NER_WORKER_MEMORY)

    return max(1, workers)


def footnotes(setup: Setup, asked: int, unanswered: int) -> list[str]:
    """Return what the report's summary line adds for the config read and its adjudicator."""

    notes = []

    if setup.config is not None:
        notes.append(f"config {nearby(setup.config.source)} ({setup.how})")

    if (counter := setup.built.counter) is not None:
        notes.append(
            f"adjudicator {counter.name} asked {asked} field{'' if asked == 1 else 's'}, "
            f"{unanswered} left unanswered",
        )

    return notes


def _runs_ner(config: Config) -> bool:
    return any(spec.use == "ner" for spec in config.detectors)


def _require_trusted(shown: str, state: str) -> None:
    if state == "trusted":
        return

    reason = "changed since it was trusted" if state == "changed" else "is not trusted"
    command = f"`shtum trust {shlex.quote(shown)}`"
    remedy = f"run {command} again" if state == "changed" else f"run {command}"

    raise ValueError(f"{shown} {reason}; review it, then {remedy}, or pass --config or --no-config")
