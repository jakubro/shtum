"""Measure other tools, pinned, on the evaluation datasets and write them beside shtum in ACCURACY.md.

`run` measures shtum with the NER extra and every tool `tests/eval/compared.toml` pins on
each dataset ACCURACY.md publishes, and writes its "Head to head" section; it refuses to run when an
installed tool is not at its pin. It then measures shtum with the NER extra on PIIMB and writes the
"PIIMB" section, the default install's rows beside it; `piimb` writes that section alone.
`install [DIR]` installs the pinned Python packages into
this interpreter's environment and the pinned scanners into DIR, by default beside the interpreter,
each archive checked against its sha256.
`check` reads only this repository's files and fails when either section is missing, or was measured
against other shtum counts, another NER extra or other pins than those committed. `run` keeps each
dataset's rows, each chunk of work and each scanner's pass under the dataset cache's `compare`
folder, or `SHTUM_COMPARE` when set, keyed by everything they were measured from, so a run that
stops or is killed resumes where it stopped. `SHTUM_COMPARE_WORKERS` and `SHTUM_COMPARE_THREADS` set
how many processes it runs at once and how many threads each uses; `1` and `1` run it serially.

Usage: python scripts/compare.py run | piimb | install [DIR] | check   (`work` is what `run`'s workers run)
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path


# Run by path, sys.path[0] is scripts/, so scripts.head_to_head needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.datasets.piimb import TASKS as PIIMB_TASKS
from scripts.head_to_head import piimb
from scripts.head_to_head.pins import install, required_pins
from scripts.head_to_head.rows import (
    FIELD_SETS,
    Rows,
    bench_rows,
    creddata_rows,
    field_rows,
    tab_rows,
)
from scripts.head_to_head.section import BASELINE, TARGET, check, section, write
from scripts.head_to_head.tools import (
    ner_findings,
    ner_sentences,
    ner_verdicts,
    presidio_findings,
    presidio_verdicts,
)
from scripts.head_to_head.work import run_job, saved


def run() -> None:
    """Measure every dataset ACCURACY.md publishes and write the head-to-head section into it."""

    pins = required_pins()

    from tests.eval import _harness

    if tuple(_harness.FIELD_SETS) != FIELD_SETS:
        message = f"the evaluation's field sets are {tuple(_harness.FIELD_SETS)}; FIELD_SETS here lists {FIELD_SETS}"

        raise SystemExit(message)

    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    measures: dict[str, Callable[[], Rows]] = {
        **{name: partial(field_rows, name, baseline[name]) for name in FIELD_SETS},
        "tab": partial(tab_rows, baseline["tab"]["person_name"]),
        "creddata": creddata_rows,
        "secrets-bench": bench_rows,
    }
    tables: dict[str, Rows] = {}

    for name, measure in measures.items():
        tables[name] = saved(f"rows-{name}", baseline[name], measure)
        print(f"{name}: measured", flush=True)

    write(section(tables, pins))
    print(f"wrote the head-to-head section of {TARGET}")
    run_piimb()


def run_piimb() -> None:
    """Measure the NER extra on PIIMB and write the PIIMB section, default install rows included."""

    from tests.eval._harness import fetch_script

    provenance = json.loads(
        (fetch_script().cache_root() / "piimb" / "provenance.json").read_text(encoding="utf-8"),
    )
    ner = saved("rows-piimb", PIIMB_TASKS, piimb.rows)
    piimb.write(piimb.section(piimb.default_rows(), ner, provenance))
    print(f"wrote the PIIMB section of {TARGET}")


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
    "work": lambda arguments: run_job(
        {
            f.__name__: f
            for f in (
                ner_verdicts,
                ner_findings,
                ner_sentences,
                presidio_verdicts,
                presidio_findings,
            )
        },
        arguments[0],
        Path(arguments[1]),
    ),
}


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        sys.exit(__doc__)

    sys.exit(COMMANDS[sys.argv[1]](sys.argv[2:]) or 0)
