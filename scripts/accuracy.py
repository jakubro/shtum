"""Write `docs/ACCURACY.md`: field verdicts on every hold-out set, and how scores track precision.

One measurement per state of the code, data, model and interpreter is saved under `~/.cache/shtum`
and every command reads it, measuring first when none matches. `write` rewrites the document;
`check` regenerates it under the date it is stamped with and fails when that changes it; `baseline`
rewrites `tests/eval/baseline.json`. The charts leading its tables are written beside it under
`docs/accuracy/`, and `check` fails on one that differs from what the measurement draws.

`SHTUM_ACCURACY_THREADS` (default 4) caps the threads the libraries it loads start.
`SHTUM_ACCURACY_WORKERS` sets how many processes a measurement scores its datasets and replays the
adjudication in, and how many run the NER extra over TAB beside them; by default the CPUs over
those threads, and half as many for the NER extra.

Usage: python scripts/accuracy.py [write | check | baseline]
"""

from __future__ import annotations

import difflib
import json
import os
import re
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path


# Run by path, sys.path[0] is scripts/, so scripts.accuracy_report needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.accuracy_report.adjudication import unchanging_curves
from scripts.accuracy_report.document import KEPT_SECTIONS, kept_section, render, with_kept_section
from scripts.accuracy_report.financial import schemapile_section
from scripts.accuracy_report.languages import PUBLISHED_PACKS
from scripts.accuracy_report.measurement import saved_measurement
from scripts.accuracy_report.text_section import text_section


REPO_ROOT = Path(__file__).resolve().parents[1]
THREADS = int(os.environ.get("SHTUM_ACCURACY_THREADS", "4"))
TARGET = REPO_ROOT / "docs" / "ACCURACY.md"


def generate(generated_on: str) -> tuple[str, dict[str, str]]:
    """The saved measurement's document, keeping `compare.py`'s sections, and its charts by path."""

    import tomllib

    from shtum.detectors.packs import shipped
    from tests.eval._harness import (
        FIELD_SETS,
        LANGUAGE_HOLDOUT_SETS,
        LLM_FIELD_SETS,
        fetch_script,
        measured_languages,
        recorded,
    )

    saved = saved_measurement()
    charts: dict[str, str] = {}
    everything, pools = saved["measured"], saved["pools"]
    measured = recorded({name: result for name, result in everything.items() if name in FIELD_SETS})
    llm = recorded({name: result for name, result in everything.items() if name in LLM_FIELD_SETS})
    languages = recorded({name: everything[name] for name in LANGUAGE_HOLDOUT_SETS})
    texts = recorded(
        {
            name: result
            for name, result in everything.items()
            if name in ("creddata", "secrets-bench", "nemotron-pii", "tab", "tab:person-names")
        },
    )
    provenance = {
        name: json.loads(
            (fetch_script().cache_root() / name / "provenance.json").read_text(encoding="utf-8"),
        )
        for name in ("creddata", "nemotron-pii", "tab")
    }

    licences = {
        name: json.loads(
            (fetch_script().cache_root() / name / "provenance.json").read_text(encoding="utf-8"),
        )["license"]
        for name in ("nemotron-pii", "sotab", "sotab-markup", "uci", "trl-gittables", "schemapile")
    }

    calibration = tomllib.loads(
        (REPO_ROOT / "src" / "shtum" / "classify" / "calibration.toml").read_text(encoding="utf-8"),
    )
    document = render(
        measured,
        {**saved["sizes"], "schemapile": saved["llm_sizes"]["schemapile"]},
        pools,
        licences,
        calibration["version"],
        generated_on,
        saved["rows"],
        (*unchanging_curves(calibration), *saved["unchanged"]),
        text_section(texts, saved["ner"], provenance, charts),
        shipped(),
        frozenset(shipped()) - PUBLISHED_PACKS - measured_languages(),
        schemapile_section(
            llm["schemapile"],
            saved["llm_sizes"]["schemapile"],
            {"license": licences["schemapile"]},
            charts,
        ),
        (languages, saved["language_sizes"], saved["language_names"]),
        charts=charts,
    )

    committed = TARGET.read_text(encoding="utf-8")

    for heading in KEPT_SECTIONS:
        if kept := kept_section(committed, heading):
            document = with_kept_section(document, heading, kept)

    return document, charts


def write() -> int:
    """Rewrite the document from the saved measurement."""

    document, charts = generate(datetime.now(UTC).date().isoformat())
    TARGET.write_text(document, encoding="utf-8")

    for path, svg in charts.items():
        (TARGET.parent / path).parent.mkdir(parents=True, exist_ok=True)
        (TARGET.parent / path).write_text(svg, encoding="utf-8")

    print(f"wrote {TARGET} and {len(charts)} charts")

    return 0


def baseline() -> int:
    """Rewrite the evaluation baseline from the saved measurement."""

    from tests.eval._harness import BASELINE, record_baseline

    record_baseline(saved_measurement()["measured"])
    print(f"wrote {BASELINE}")

    return 0


def check() -> int:
    """Fail, printing what differs, when regenerating the document under its own date changes it."""

    committed = TARGET.read_text(encoding="utf-8")
    stamped = re.search(r" on (\d{4}-\d{2}-\d{2}) with calibration version", committed)

    if stamped is None:
        print(f"{TARGET} carries no generation date", file=sys.stderr)

        return 1

    fresh, charts = generate(stamped.group(1))
    stale = [
        path
        for path, svg in charts.items()
        if not (TARGET.parent / path).is_file()
        or (TARGET.parent / path).read_text(encoding="utf-8") != svg
    ]

    if fresh == committed and not stale:
        print(f"{TARGET} and its {len(charts)} charts are what the measurement writes")

        return 0

    differences = difflib.unified_diff(
        committed.splitlines(),
        fresh.splitlines(),
        "committed",
        "regenerated",
        n=0,
        lineterm="",
    )
    print("\n".join(list(differences)[:60]), file=sys.stderr)

    for path in stale:
        print(
            f"chart {path} is missing or differs from what the measurement draws",
            file=sys.stderr,
        )

    print(
        f"regenerating {TARGET} changes it or its charts; run `just accuracy` and commit the result",
        file=sys.stderr,
    )

    return 1


COMMANDS: dict[str, Callable[[], int]] = {"write": write, "check": check, "baseline": baseline}


if __name__ == "__main__":
    args = sys.argv[1:] or ["write"]

    if len(args) != 1 or args[0] not in COMMANDS:
        sys.exit(__doc__)

    command = args[0]

    os.environ["OMP_NUM_THREADS"] = str(THREADS)
    sys.exit(COMMANDS[command]())
