"""Measure every dataset once per state of the code, data and model, and save the result."""

from __future__ import annotations

import hashlib
import multiprocessing
import os
import pickle
import re
import sys
import tempfile
import time
import tomllib
from collections.abc import Callable, Generator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import contextmanager
from functools import cache
from importlib.metadata import distributions
from pathlib import Path
from typing import Any

from scripts import progress
from .precision import Counts


REPO_ROOT = Path(__file__).resolve().parents[2]
NAMED_DEV_SETS = ("schemapile-", "opendata-")
MODULES = (
    "fetch_dataset.py",
    "accuracy_report/__init__.py",
    "accuracy_report/measurement.py",
    "accuracy_report/precision.py",
    "progress/__init__.py",
)
PACKAGES = ("datasets",)
_NER_ON_TAB = "tab with the NER extra"


def measurement_key(
    root: Path = REPO_ROOT,
    data: Path | None = None,
    model: Path | None = None,
    python: str | None = None,
    packages: Mapping[str, str] | None = None,
) -> str:
    """The sha256 of everything a measurement is computed from, by content.

    That is the package, the evaluation modules and their recorded data, the script modules a
    measurement runs, the converted datasets, the NER model files, the interpreter, and the version
    of each installed package, by name in `packages`, that `uv.lock` resolves shtum and its `all`
    extra to. The baseline and comparison pins are outputs and inputs of other tools, not of a
    measurement, and neither are the dev extra's tools nor the code writing the document.
    """

    from shtum.extras.ner._model import default_directory
    from tests.eval._harness import fetch_script

    data = fetch_script().cache_root() if data is None else data
    model = default_directory() if model is None else model
    python = sys.version if python is None else python
    installed = (
        {_normalized(d.metadata["Name"]): d.version for d in distributions()}
        if packages is None
        else packages
    )
    evaluation = (
        path
        for path in (root / "tests" / "eval").rglob("*")
        if path.name not in ("baseline.json", "compared.toml") and not path.name.startswith("test_")
    )
    classes = {
        "package": (root, (root / "src" / "shtum").rglob("*")),
        "evaluation": (root, evaluation),
        "module": (
            root,
            (
                root / "tests" / "__init__.py",
                *(root / "scripts" / n for n in MODULES),
                *(p for n in PACKAGES for p in (root / "scripts" / n).rglob("*")),
            ),
        ),
        "dataset": (
            data,
            (p for p in data.glob("*/*") if p.name == "provenance.json" or p.suffix == ".jsonl"),
        ),
        "model": (model, model.rglob("*")),
    }
    digest = hashlib.sha256()

    for kind, (base, paths) in classes.items():
        for path in sorted(p for p in paths if p.is_file() and "__pycache__" not in p.parts):
            with path.open("rb") as handle:
                content = hashlib.file_digest(handle, "sha256").hexdigest()

            digest.update(f"{kind}\0{path.relative_to(base)}\0{content}\n".encode())

    digest.update(f"python\0{python}\n".encode())

    for name in sorted(_runtime(root / "uv.lock") & set(installed)):
        digest.update(f"package\0{name}=={installed[name]}\n".encode())

    return digest.hexdigest()


def measurement() -> dict[str, Any]:
    """Every dataset scored, the verdict pools, the adjudication and TAB with the NER extra.

    The datasets and each model's replay over each hold-out set run at once in a pool of processes,
    and the TAB documents with the NER extra in a pool of their own beside it.
    """

    from tests.eval._disputed import disputed_fields
    from tests.eval._harness import (
        DATASETS,
        FIELD_SETS,
        LANGUAGE_FIELD_SETS,
        LANGUAGE_HOLDOUT_SETS,
        LLM_FIELD_SETS,
        REAL_FIELD_SETS,
        predict_fields,
        public_strings,
    )
    from tests.eval._replay import MODELS

    kept = {
        *FIELD_SETS,
        *LLM_FIELD_SETS,
        *LANGUAGE_HOLDOUT_SETS,
        *(name for name in LANGUAGE_FIELD_SETS if name.startswith(NAMED_DEV_SETS)),
    }
    replays = [(name, model) for model in MODELS for name in ("disputed-fields", *FIELD_SETS)]
    tab = public_strings("tab")
    everything: dict[str, Any] = {}
    verdicts: dict[str, tuple[Any, ...]] = {}
    replayed: dict[tuple[str, str], tuple[tuple[Any, ...], tuple[Any, ...]]] = {}
    steps = (*DATASETS, *map(_replay_step, replays), _NER_ON_TAB)

    with (
        progress.run("measurement", steps, overlapping=True),
        _pool(text=False) as pool,
        _pool(text=True) as ner_pool,
    ):
        started = time.monotonic()
        documents = [ner_pool.submit(_ner_findings, item.text) for item in tab]
        scoring = {pool.submit(_scored, name, name in kept): name for name in DATASETS}
        replaying = {pool.submit(_replayed, replay): replay for replay in replays}
        disputed = disputed_fields("holdout")
        plain = list(zip(disputed, predict_fields([i.field for i in disputed]), strict=True))
        unread = len(documents)

        for future in as_completed([*documents, *scoring, *replaying]):
            if future in scoring:
                name = scoring[future]
                everything[name], pairs, took = future.result()

                if pairs is not None:
                    verdicts[name] = pairs

                progress.ended(name, took)
            elif future in replaying:
                replay = replaying[future]
                judged, changed, took = future.result()
                replayed[replay] = (judged, changed)
                progress.ended(_replay_step(replay), took)
            else:
                unread -= 1

                if not unread:
                    progress.ended(_NER_ON_TAB, time.monotonic() - started)

        found = [document.result() for document in documents]

    pools: dict[str, list[tuple[str, float, bool]]] = {"real": [], "synthetic": []}

    for name in FIELD_SETS:
        for item, verdict in verdicts[name]:
            if verdict.entity:
                pool_name = "real" if name in REAL_FIELD_SETS else "synthetic"
                pools[pool_name].append(
                    (verdict.entity, verdict.score, verdict.entity == item.entity),
                )

    natural = [pair for name in FIELD_SETS for pair in verdicts[name]]
    rows, judged_pools, unchanged = adjudicated(
        replayed,
        {"disputed-fields": plain, "natural": natural},
    )
    pools.update(judged_pools)

    return {
        "measured": everything,
        "sizes": {name: len(verdicts[name]) for name in FIELD_SETS},
        "llm_sizes": {name: len(verdicts[name]) for name in LLM_FIELD_SETS},
        "language_sizes": {name: len(verdicts[name]) for name in LANGUAGE_HOLDOUT_SETS},
        "language_names": {
            name: _named_columns([item for item, _ in verdicts[name]])
            for name in LANGUAGE_FIELD_SETS
            if name.startswith(NAMED_DEV_SETS)
        },
        "pools": pools,
        "rows": rows,
        "unchanged": unchanged,
        "ner": tab_with_ner(tab, found),
    }


def saved_measurement(
    compute: Callable[[], dict[str, Any]] = measurement,
    key: Callable[[], str] = measurement_key,
    folder: Path | None = None,
) -> dict[str, Any]:
    """The measurement saved for the current inputs, made and saved first when there is none.

    Raises `RuntimeError`, saving nothing, when an input changed while it was being made.
    """

    from tests.eval._harness import fetch_script

    folder = fetch_script().cache_root().parent / "measurements" if folder is None else folder
    current = key()
    path = folder / f"{current}.pkl"

    if path.is_file():
        print(f"read the saved measurement {current[:12]} ({path})")

        return pickle.loads(path.read_bytes())

    print(f"no saved measurement for {current[:12]}; measuring")
    result = compute()

    if key() != current:
        raise RuntimeError(f"an input changed while measuring {current[:12]}; nothing saved")

    folder.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(
        dir=folder,
        prefix=f"{current}.",
        suffix=".partial",
        delete=False,
    ) as partial:
        try:
            pickle.dump(result, partial)
        except BaseException:
            Path(partial.name).unlink()
            raise

    Path(partial.name).replace(path)
    print(f"saved the measurement {current[:12]} ({path})")

    return result


def adjudicated(
    replayed: Mapping[tuple[str, str], tuple[Sequence[Any], Sequence[Any]]],
    plain: Mapping[str, Sequence[tuple[Any, Any]]],
) -> tuple[
    list[tuple[str, str, int, int, Counts, Counts]],
    dict[str, list[tuple[str, float, bool]]],
    tuple[int, int, int, int],
]:
    """The adjudication table's rows, and (entity, score, correct) per verdict fused again by model.

    `replayed` holds, by hold-out set or `disputed-fields` and model, each field beside its verdict
    with the model's recorded answers, then the pairs an answer changed. `plain` holds the verdicts
    without answers under `disputed-fields` and `natural`, every hold-out set's in a row. Last come
    how many replayed answers name an entity the shipped adjudicated curves score 0 at
    every fused score, how many of those changed a verdict, how many answers name `financial` or an
    entity under it and how many of those name neither the field's label nor a group above it.
    """

    from shtum import Taxonomy
    from shtum.classify import Calibration
    from tests.eval._harness import FIELD_SETS, answered
    from tests.eval._replay import MODELS

    calibration, taxonomy = Calibration.shipped().adjudication(), Taxonomy()
    knots = {
        raw
        for curve in (
            *calibration.entities.values(),
            *calibration.groups.values(),
            calibration.pooled,
        )
        for raw, _ in curve
    }

    def unchanging(answer: str | None) -> bool:
        return answer not in (None, "none") and not any(
            calibration.score(answer, raw, taxonomy) for raw in (*knots, 1.0)
        )

    rows = []
    named = changed = financial = against = 0

    for model, described in MODELS.items():
        judged = {
            "disputed-fields": list(replayed["disputed-fields", model][0]),
            "natural": [pair for name in FIELD_SETS for pair in replayed[name, model][0]],
        }

        for name, pairs in judged.items():
            shown = [v for _, v in pairs if answered(v)]
            rows.append((name, described, len(pairs), len(shown), micro(plain[name]), micro(pairs)))

            for (item, verdict), (_, before) in zip(pairs, plain[name], strict=True):
                answer = answered(verdict)

                if answer not in (None, "none") and (
                    answer == "financial" or "financial" in taxonomy.ancestors(answer)
                ):
                    financial += 1
                    against += item.entity is None or answer not in (
                        item.entity,
                        *taxonomy.ancestors(item.entity),
                    )

                if unchanging(answered(verdict)):
                    named += 1
                    changed += (verdict.entity, verdict.score) != (before.entity, before.score)

    pools = {
        f"adjudicated:{model}": [
            (v.entity, v.score, v.entity == item.entity)
            for name in ("disputed-fields", *FIELD_SETS)
            for item, v in replayed[name, model][1]
            if v.entity
        ]
        for model in MODELS
    }

    return rows, pools, (named, changed, financial, against)


def micro(pairs: Sequence[tuple[Any, Any]]) -> Counts:
    """Correct, predicted and labelled counts over labelled fields and their verdicts."""

    from shtum.eval import score_fields

    report = score_fields([p[0] for p in pairs], [p[1] for p in pairs])

    return {
        key: sum(getattr(m, key) for m in report.entities.values())
        for key in ("correct", "predicted", "support")
    }


def tab_with_ner(labelled: Sequence[Any], found: Sequence[Sequence[Any]]) -> dict[str, int]:
    """Return TAB's person-name counts from each document's findings with the NER extra."""

    from shtum.eval import score_strings

    report = score_strings(labelled, found)
    exact, overlap = report.exact["person_name"], report.overlap["person_name"]

    return {
        "support": exact.support,
        "predicted": exact.predicted,
        "exact": exact.correct,
        "overlap": overlap.correct,
    }


def _named_columns(labelled: Sequence[Any]) -> tuple[int, int, int, int]:
    sensitive = [item for item in labelled if item.entity]

    return (
        len(labelled),
        len({item.field.path[1] for item in labelled}),
        len(sensitive),
        len({item.field.path[1] for item in sensitive}),
    )


def _scored(name: str, keep: bool) -> tuple[Any, tuple[Any, ...] | None, float]:
    from tests.eval._harness import DATASETS, field_verdicts

    started = time.monotonic()
    measured = DATASETS[name]()

    return measured, field_verdicts(name) if keep else None, time.monotonic() - started


def _replayed(replay: tuple[str, str]) -> tuple[tuple[Any, ...], tuple[Any, ...], float]:
    from tests.eval._harness import fused_again, judged_verdicts

    started = time.monotonic()
    name, model = replay

    return judged_verdicts(name, model), fused_again(name, model), time.monotonic() - started


def _replay_step(replay: tuple[str, str]) -> str:
    name, model = replay

    return f"adjudication: {name}, {model}"


def _ner_findings(text: str) -> list[Any]:
    return _ner_scanner().scan_values([text])[0]


@cache
def _ner_scanner() -> Any:
    from shtum import Scanner
    from shtum.extras.ner import NER

    # One window per batch, so a window's findings never depend on the windows batched with it
    return Scanner([*Scanner().detectors, NER(batch_size=1)])


@contextmanager
def _pool(*, text: bool) -> Generator[ProcessPoolExecutor, None, None]:
    pool = ProcessPoolExecutor(_workers(text=text), mp_context=multiprocessing.get_context("spawn"))

    try:
        yield pool
    finally:
        pool.shutdown(cancel_futures=True)


def _workers(*, text: bool) -> int:
    if explicit := os.environ.get("SHTUM_ACCURACY_WORKERS"):
        return int(explicit)

    workers = max(1, (os.cpu_count() or 1) // int(os.environ["OMP_NUM_THREADS"]))

    return max(1, workers // 2) if text else workers


def _runtime(lock: Path) -> set[str]:
    entries: dict[str, list[dict[str, Any]]] = {}

    for entry in tomllib.loads(lock.read_text(encoding="utf-8"))["package"]:
        entries.setdefault(entry["name"], []).append(entry)

    seen: set[tuple[str, str]] = set()
    todo = [("shtum", ""), ("shtum", "all")]

    while todo:
        name, extra = todo.pop()

        if (name, extra) in seen:
            continue

        seen.add((name, extra))

        for entry in entries[name]:
            needs = (
                entry.get("optional-dependencies", {}).get(extra, [])
                if extra
                else entry.get("dependencies", [])
            )
            todo += [(need["name"], "") for need in needs]
            todo += [(need["name"], wanted) for need in needs for wanted in need.get("extra", [])]

    return {name for name, _ in seen}


def _normalized(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()
