"""The head-to-head section of `docs/ACCURACY.md`: its recorded figures, stamp, check and text."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from scripts.accuracy_report.document import HEAD_TO_HEAD, kept_section, with_kept_section
from scripts.accuracy_report.precision import ratio
from scripts.docs_pages import compare_charts
from scripts.docs_pages.compare_charts import p_value
from scripts.docs_pages.folded import CHART_FOLDER, fold
from .pins import PINS
from .recorded import HEAD_TO_HEAD as RECORDED
from .recorded import load
from .rows import COMPARED, FIELD_SETS, Rows


def _file(name: str) -> str:
    return f"head-to-head-{name.replace(':', '-')}"


HERE = Path(__file__).resolve().parent
EXTRAS = Path(__file__).resolve().parents[2] / "src" / "shtum" / "extras"
NER_EXTRA = (*sorted((EXTRAS / "ner").glob("*.py")), EXTRAS / "ner.toml")
ROOT = Path(__file__).resolve().parents[2]
COMPUTING = (
    *(
        HERE / f"{name}.py"
        for name in ("rows", "tools", "paired", "bootstrap", "sentences", "piimb_figures")
    ),
    *(
        ROOT / "tests" / "eval" / f"{name}.py"
        for name in ("_harness", "_masking", "_bench", "_synthetic")
    ),
    ROOT / "src" / "shtum" / "eval" / "scoring.py",
)
BASELINE = ROOT / "tests" / "eval" / "baseline.json"
TARGET = ROOT / "docs" / "ACCURACY.md"
REGION = "head-to-head"
CHARTS = tuple(f"{CHART_FOLDER}/{_file(name)}.svg" for name in COMPARED)
PAIRED_PROSE = (
    "Beneath each dataset's counts, a paired test sets shtum against every other tool except its own NER extra, on "
    "the items both ran on: a field is right when its verdict names the entity it is labelled with, or names none "
    "where none is labelled; a labelled person-name span on TAB is right when a finding has its offsets (exact) or "
    "shares a character with it (overlap), where the overlap columns above pair each finding with at most one span; a CredData row is right when it is flagged exactly when it is true; a "
    "secrets-bench line is right when it is flagged exactly when it holds a secret. McNemar's exact test counts the "
    "items only shtum got right and the items only the other tool got right and asks whether either is likelier "
    "than a fair coin; its p-value is two-sided. Holm's step-down correction adjusts the p-values of every test "
    "here together, and a difference is supported when its adjusted p-value is under 0.05. A chart marks the name "
    "of a tool with an asterisk where the difference from shtum is supported."
)


def stamp() -> str:
    """The sha256 of the shtum counts the section compares, the NER extra, the code measuring and the tools' pins."""

    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    digest = hashlib.sha256(
        json.dumps({name: baseline[name] for name in COMPARED}, sort_keys=True).encode(),
    )
    digest.update(PINS.read_bytes())

    for path in (*NER_EXTRA, *COMPUTING):
        digest.update(path.read_bytes())

    return digest.hexdigest()


def check() -> int:
    """0 when the section was measured against the committed counts, NER extra, measuring code and pins, else 1."""

    text = TARGET.read_text(encoding="utf-8")
    recorded = re.search(r"<!-- head-to-head: ([0-9a-f]{64}) -->", text)

    if recorded is None or not kept_section(text, HEAD_TO_HEAD):
        print(f"{TARGET.name} has no head-to-head section; run `python scripts/compare.py run`")

        return 1

    if recorded.group(1) != stamp():
        print(
            f"{TARGET.name}'s head-to-head section was measured against other shtum counts, another "
            "NER extra, other measuring code or other pinned tools; run `python scripts/compare.py run` again",
        )

        return 1

    return 0


def record(
    tables: Mapping[str, Rows],
    pins: Mapping[str, str],
    paired: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return what the section is written from: the date, the tools' pins, each dataset's rows and its paired tests."""

    return {
        "measured_on": datetime.now(UTC).date().isoformat(),
        "pins": dict(pins),
        "tables": {
            name: [{"scanner": label, "counts": dict(counts)} for label, counts in rows]
            for name, rows in tables.items()
        },
        "paired": [dict(test) for test in paired],
    }


def section(data: Mapping[str, Any]) -> list[str]:
    """Return the lines of the head-to-head section, its generated region holding the text drawn from `data`."""

    return [
        HEAD_TO_HEAD,
        "",
        f"<!-- head-to-head: {stamp()} -->",
        "",
        f"<!-- generated:{REGION} -->",
        body(data),
        f"<!-- /generated:{REGION} -->",
    ]


def body(data: Mapping[str, Any]) -> str:
    """Return the text of the section's generated region: its prose, then each dataset's chart and table."""

    return _drawn(data)[0]


def charts(data: Mapping[str, Any]) -> dict[str, str]:
    """Return the SVG of each dataset's chart by its path beside `docs/ACCURACY.md`."""

    return _drawn(data)[1]


def region() -> str:
    """Return the region's text as `docs/head-to-head.json` gives it."""

    return body(load(RECORDED))


def write(lines: Sequence[str]) -> None:
    """Write `lines` into `docs/ACCURACY.md` in place of its head-to-head section."""

    text = TARGET.read_text(encoding="utf-8")
    TARGET.write_text(
        with_kept_section(text, HEAD_TO_HEAD, "\n".join(lines) + "\n\n"),
        encoding="utf-8",
    )


def _drawn(data: Mapping[str, Any]) -> tuple[str, dict[str, str]]:
    pins = data["pins"]
    named = ", ".join(f"{name} {version}" for name, version in pins.items())
    tables = {
        name: [(row["scanner"], row["counts"]) for row in rows]
        for name, rows in data["tables"].items()
    }
    tests = data.get("paired", [])
    drawn: dict[str, str] = {}
    lines = [
        (
            f"The datasets above, run through the other tools on the same data by `scripts/compare.py` on "
            f"{data['measured_on']}, pinned to {named}. "
            "The shtum row repeats the counts above, summed over entities, except that a CredData "
            "row counts once here where the table above counts it under every rule it names; the "
            "NER extra's row adds `shtum.extras.ner.NER` to the default detectors. "
            "presidio-structured names a field by the most common type among its values' "
            "findings; the majority row names it by the type Presidio scores highest in more than "
            "half its values, with the field's name as context. Presidio's types count as the "
            "shtum entities `shtum.extras.presidio` maps them to. On TAB, Presidio runs as a "
            "detector inside shtum's `Scanner`, so its overlapping findings are merged by the "
            "same rule as shtum's own before they are counted. Live validation is off for every "
            "secret scanner, so nothing was sent to a provider, and a secret scanner's finding "
            "counts wherever it lands, at any score. Every row is published, shtum's losses "
            "included."
        ),
    ]

    if tests:
        lines += ["", PAIRED_PROSE]

    for name in FIELD_SETS:
        own = [test for test in tests if test["dataset"] == name]
        lines += [
            "",
            f"#### {name}",
            "",
            *fold(
                drawn,
                _file(name),
                compare_charts.field_set(name, tables[name], own),
                [*_table(name, tables[name]), *_paired(own)],
            ),
        ]

    for name, chart in (
        ("tab", compare_charts.tab),
        ("creddata", compare_charts.credentials),
        ("secrets-bench", compare_charts.bench),
    ):
        own = [test for test in tests if test["dataset"] == name]
        lines += [
            "",
            f"#### {name}",
            "",
            *fold(
                drawn,
                _file(name),
                chart(tables[name], own),
                [*_table(name, tables[name]), *_paired(own)],
            ),
        ]

    return "\n".join(lines), drawn


def _table(name: str, rows: Rows) -> list[str]:
    if name == "tab":
        return [
            "| Scanner | Labelled | Predicted | Exact | Precision | Recall | Overlap precision | Overlap recall |",
            "|---|---|---|---|---|---|---|---|",
            *(
                f"| {label} | {c['support']} | {c['predicted']} | {c['exact']} | {ratio(c['exact'], c['predicted'])} | "
                f"{ratio(c['exact'], c['support'])} | {ratio(c['overlap'], c['predicted'])} | "
                f"{ratio(c['overlap'], c['support'])} |"
                for label, c in rows
            ),
        ]

    if name == "creddata":
        header = "| Scanner | True rows | Flagged | Correct | Precision | Recall |"
    elif name == "secrets-bench":
        return [
            "| Scanner | Secret lines | Found | Recall | Look-alike lines | Flagged |",
            "|---|---|---|---|---|---|",
            *(
                f"| {label} | {c['support']} | {c['found']} | {ratio(c['found'], c['support'])} | {c['alike']} | "
                f"{c['flagged']} |"
                for label, c in rows
            ),
        ]
    else:
        header = "| Scanner | Labelled | Predicted | Correct | Precision | Recall |"

    return [
        header,
        "|---|---|---|---|---|---|",
        *(
            f"| {label} | {c['support']} | {c['predicted']} | {c['correct']} | "
            f"{ratio(c['correct'], c['predicted'])} | {ratio(c['correct'], c['support'])} |"
            for label, c in rows
        ),
    ]


def _paired(tests: Sequence[Mapping[str, Any]]) -> list[str]:
    if not tests:
        return []

    return [
        "",
        "| Scanner | Items | Only shtum right | Only the scanner right | p | Holm-adjusted p | Favours | Supported |",
        "|---|---|---|---|---|---|---|---|",
        *(
            f"| {_scanner(test)} | {test['items']} | {test['shtum_only']} | {test['other_only']} | "
            f"{p_value(test['p'])} | {p_value(test['adjusted_p'])} | {test['favours']} | "
            f"{'yes' if test['supported'] else 'no'} |"
            for test in tests
        ),
    ]


def _scanner(test: Mapping[str, Any]) -> str:
    return f"{test['scanner']}, {test['measure']}" if test["dataset"] == "tab" else test["scanner"]
