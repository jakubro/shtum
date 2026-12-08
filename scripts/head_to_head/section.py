"""The head-to-head section of `docs/ACCURACY.md`: its stamp, its check and its text."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path

from scripts.accuracy_report.document import HEAD_TO_HEAD, kept_section, with_kept_section
from scripts.accuracy_report.precision import ratio
from .pins import PINS
from .rows import COMPARED, FIELD_SETS, Rows


EXTRAS = Path(__file__).resolve().parents[2] / "src" / "shtum" / "extras"
NER_EXTRA = (*sorted((EXTRAS / "ner").glob("*.py")), EXTRAS / "ner.toml")
BASELINE = Path(__file__).resolve().parents[2] / "tests" / "eval" / "baseline.json"
TARGET = Path(__file__).resolve().parents[2] / "docs" / "ACCURACY.md"


def stamp() -> str:
    """The sha256 of the shtum counts the section compares, the NER extra and the tools' pins."""

    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    digest = hashlib.sha256(
        json.dumps({name: baseline[name] for name in COMPARED}, sort_keys=True).encode(),
    )
    digest.update(PINS.read_bytes())

    for path in NER_EXTRA:
        digest.update(path.read_bytes())

    return digest.hexdigest()


def check() -> int:
    """0 when the section was measured against the committed counts, NER extra and pins, else 1."""

    text = TARGET.read_text(encoding="utf-8")
    recorded = re.search(r"<!-- head-to-head: ([0-9a-f]{64}) -->", text)

    if recorded is None or not kept_section(text, HEAD_TO_HEAD):
        print(f"{TARGET.name} has no head-to-head section; run `python scripts/compare.py run`")

        return 1

    if recorded.group(1) != stamp():
        print(
            f"{TARGET.name}'s head-to-head section was measured against other shtum counts, another "
            "NER extra or other pinned tools; run `python scripts/compare.py run` again",
        )

        return 1

    return 0


def section(tables: Mapping[str, Rows], pins: Mapping[str, str]) -> list[str]:
    """Return the lines of the head-to-head section from each dataset's rows and the tools' pins."""

    named = ", ".join(f"{name} {version}" for name, version in pins.items())
    lines = [
        HEAD_TO_HEAD,
        "",
        f"<!-- head-to-head: {stamp()} -->",
        "",
        (
            f"The datasets above, run through the other tools on the same data by `scripts/compare.py` on "
            f"{datetime.now(UTC).date().isoformat()}, pinned to {named}. "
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

    for name in FIELD_SETS:
        lines += [
            "",
            f"#### {name}",
            "",
            "| Scanner | Labelled | Predicted | Correct | Precision | Recall |",
            "|---|---|---|---|---|---|",
        ]
        lines += [
            f"| {label} | {c['support']} | {c['predicted']} | {c['correct']} | "
            f"{ratio(c['correct'], c['predicted'])} | {ratio(c['correct'], c['support'])} |"
            for label, c in tables[name]
        ]

    lines += [
        "",
        "#### tab",
        "",
        "| Scanner | Labelled | Predicted | Exact | Precision | Recall | Overlap precision | Overlap recall |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {label} | {c['support']} | {c['predicted']} | {c['exact']} | {ratio(c['exact'], c['predicted'])} | "
        f"{ratio(c['exact'], c['support'])} | {ratio(c['overlap'], c['predicted'])} | "
        f"{ratio(c['overlap'], c['support'])} |"
        for label, c in tables["tab"]
    ]
    lines += [
        "",
        "#### creddata",
        "",
        "| Scanner | True rows | Flagged | Correct | Precision | Recall |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {label} | {c['support']} | {c['predicted']} | {c['correct']} | "
        f"{ratio(c['correct'], c['predicted'])} | {ratio(c['correct'], c['support'])} |"
        for label, c in tables["creddata"]
    ]
    lines += [
        "",
        "#### secrets-bench",
        "",
        "| Scanner | Secret lines | Found | Recall | Look-alike lines | Flagged |",
        "|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {label} | {c['support']} | {c['found']} | {ratio(c['found'], c['support'])} | {c['alike']} | "
        f"{c['flagged']} |"
        for label, c in tables["secrets-bench"]
    ]

    return lines


def write(lines: Sequence[str]) -> None:
    """Write `lines` into `docs/ACCURACY.md` in place of its head-to-head section."""

    text = TARGET.read_text(encoding="utf-8")
    TARGET.write_text(
        with_kept_section(text, HEAD_TO_HEAD, "\n".join(lines) + "\n\n"),
        encoding="utf-8",
    )
