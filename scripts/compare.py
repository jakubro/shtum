"""Measure other tools, pinned, on the evaluation datasets and write them beside shtum in ACCURACY.md.

`run` measures shtum with the NER extra and every tool `tests/eval/compared.toml` pins on each
dataset ACCURACY.md publishes, and writes its "Head to head" section; it refuses to run when an
installed tool is not at its pin. It also measures shtum with the NER extra on PIIMB and writes the
"PIIMB" section, the default install's rows beside it; `piimb` writes that section alone. Each
section is drawn from the figures `run` records in `docs/head-to-head.json` and `docs/piimb.json`,
which `scripts/pages.py` draws it from again, and its charts are written under `docs/accuracy/`.
Those figures include a paired test of shtum against each other tool on every dataset, from each
scanner's per-item outcomes, and a bootstrap interval for every PIIMB score, from each sentence's
counts; `run` keeps both under the names `items-<dataset>` and `sentences-piimb`. `install [DIR]`
installs the pinned Python packages into this interpreter's environment and the pinned scanners into
DIR, by default beside the interpreter, each archive checked against its sha256. `check` reads only
this repository's files and fails when either section is missing, or was measured against other
shtum counts or other files the comparison runs than those committed, a `__version__` line aside.
`run` keeps each dataset's rows, each chunk of work and each scanner's pass under the dataset
cache's `compare` folder, or `SHTUM_COMPARE` when set, keyed by everything they were measured from,
the interpreter, the NER model and the installed packages `uv.lock` resolves shtum to included,
Presidio's results and the secret scanners' by their pins, the interpreter, those packages and their
inputs alone, so a run that stops or is killed resumes where it stopped. Every dataset and PIIMB are
measured at once, their chunks of work sharing one pool of worker processes; `SHTUM_COMPARE_WORKERS`
and `SHTUM_COMPARE_THREADS` set how many workers it keeps and how many threads each uses.

Usage: python scripts/compare.py run | piimb | install [DIR] | check
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import partial
from pathlib import Path


# Run by path, sys.path[0] is scripts/, so scripts.head_to_head needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import progress
from scripts.datasets.piimb import TASKS as PIIMB_TASKS
from scripts.head_to_head import figures, piimb, piimb_figures
from scripts.head_to_head.paired import paired_tests
from scripts.head_to_head.pins import install, required_pins
from scripts.head_to_head.recorded import HEAD_TO_HEAD, PIIMB, save, save_charts
from scripts.head_to_head.rows import (
    FIELD_SETS,
    Measured,
    Outcomes,
    Rows,
    bench_rows,
    creddata_rows,
    field_rows,
    tab_rows,
)
from scripts.head_to_head.rows import steps as dataset_steps
from scripts.head_to_head.section import TARGET, check, section, write
from scripts.head_to_head.section import charts as head_to_head_charts
from scripts.head_to_head.sentences import STEPS as PIIMB_STEPS
from scripts.head_to_head.sentences import Sentences, sentence_counts
from scripts.head_to_head.stamped import BASELINE
from scripts.head_to_head.work import saved, workers


def run() -> None:
    """Measure every dataset ACCURACY.md publishes and write the head-to-head section into it."""

    pins = required_pins()

    from tests.eval import _harness

    if tuple(_harness.FIELD_SETS) != FIELD_SETS:
        raise SystemExit(
            f"the evaluation's field sets are {tuple(_harness.FIELD_SETS)}; FIELD_SETS here lists {FIELD_SETS}",
        )

    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    measures: dict[str, Callable[[], Measured]] = {
        **{name: partial(field_rows, name, baseline[name]) for name in FIELD_SETS},
        "tab": partial(tab_rows, baseline["tab"]["person_name"]),
        "creddata": creddata_rows,
        "secrets-bench": bench_rows,
    }
    tables: dict[str, Rows] = {}
    outcomes: dict[str, Outcomes] = {}

    steps = (*(step for name in measures for step in dataset_steps(name)), *PIIMB_STEPS)

    with (
        progress.run("compare", steps, overlapping=True),
        ThreadPoolExecutor(len(measures) + 1) as threads,
        workers(),
    ):
        sentences = threads.submit(_piimb_sentences)
        measuring = {
            threads.submit(saved, f"items-{name}", baseline[name], measure): name
            for name, measure in measures.items()
        }

        for future in as_completed(measuring):
            name = measuring[future]
            tables[name], outcomes[name] = future.result()
            progress.settled(dataset_steps(name))

        data = figures.record(tables, pins, paired_tests(outcomes))
        save(HEAD_TO_HEAD, data)
        write(section(data))
        save_charts(head_to_head_charts(data))
        print(
            f"wrote the head-to-head section of {TARGET}, its figures to {HEAD_TO_HEAD} and its charts",
        )
        held = sentences.result()
        progress.settled(PIIMB_STEPS)
        _write_piimb(held)


def run_piimb() -> None:
    """Measure the NER extra on PIIMB and write the PIIMB section, default install rows included."""

    with progress.run("piimb", PIIMB_STEPS, overlapping=True), workers():
        sentences = _piimb_sentences()
        progress.settled(PIIMB_STEPS)

    _write_piimb(sentences)


def check_both() -> int:
    """0 when the head-to-head and PIIMB sections were both measured against committed inputs."""

    return max(check(), piimb.check())


COMMANDS: dict[str, Callable[[list[str]], int | None]] = {
    "run": lambda _: run(),
    "install": lambda arguments: install(
        Path(arguments[0]) if arguments else Path(sys.executable).parent,
    ),
    "piimb": lambda _: run_piimb(),
    "check": lambda _: check_both(),
}


def _piimb_sentences() -> Sentences:
    return saved("sentences-piimb", PIIMB_TASKS, sentence_counts)


def _write_piimb(sentences: Sentences) -> None:
    from tests.eval._harness import fetch_script

    provenance = json.loads(
        (fetch_script().cache_root() / "piimb" / "provenance.json").read_text(encoding="utf-8"),
    )
    data = piimb_figures.record(sentences, provenance)
    save(PIIMB, data)
    piimb.write(piimb.section(data))
    save_charts(piimb.charts(data))
    print(f"wrote the PIIMB section of {TARGET}, its figures to {PIIMB} and its charts")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)

    sys.exit(COMMANDS[sys.argv[1]](sys.argv[2:]) or 0)
