"""The section on credentials and person names found in text."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .financial import nemotron_text
from .precision import ratio


COUNTED = 0.5


def text_section(
    measured: Mapping[str, Mapping[str, Mapping[str, int]]],
    tab_ner: Mapping[str, int],
    provenance: Mapping[str, Mapping[str, Any]],
) -> list[str]:
    """The section on text: CredData by category, the secrets bench, and TAB's person names.

    `measured` holds the counts the baseline records for `creddata`, `secrets-bench`,
    `nemotron-pii`, `tab` and `tab:person-names`; `tab_ner` TAB's person-name counts with the NER
    extra; `provenance` the conversion record of each fetched dataset.
    """

    creddata, tab = provenance["creddata"], provenance["tab"]
    bench = measured["secrets-bench"]
    lines = [
        "",
        "## Secrets and names in text",
        "",
        (
            f"How well `Scanner.scan` finds credentials and person names in text. A credential counts as `shtum "
            f"scan` counts it: a finding under `credential` scoring at least {COUNTED} whose value is not special-use. "
            "The gate's baseline records "
            "these counts, TAB's with the NER extra aside, which are measured here only."
        ),
        "",
        "### creddata",
        "",
        (
            "Lines of code from public repositories, each candidate reviewed by people at CredData's maintainers "
            "(Samsung): true rows hold a credential, false and undecided rows do not. A row is found by a counted "
            "finding overlapping its marked value, or anywhere in its lines when it marks none; a row naming several "
            "CredSweeper rules counts under each, and categories with fewer than 50 true rows count together. "
            f"{sum(creddata['outputs'].values())} rows"
            + (
                f", {len(creddata['missing_repositories'])} repositories' rows left out because they no longer download"
                if creddata["missing_repositories"]
                else ""
            )
            + f". Licence: {creddata['license']}."
        ),
        "",
        "| Category | True rows | Flagged | Correct | Precision | Recall |",
        "|---|---|---|---|---|---|",
    ]

    for category, counts in sorted(
        measured["creddata"].items(),
        key=lambda kv: (-kv[1]["support"], kv[0]),
    ):
        support, predicted, correct = counts["support"], counts["predicted"], counts["correct"]
        lines.append(
            f"| {category} | {support} | {predicted} | {correct} | {ratio(correct, predicted)} | {ratio(correct, support)} |",
        )

    lines += [
        "",
        "### secrets-bench",
        "",
        (
            "Lines generated here from a fixed seed and labelled by their generator: 30 kinds of credential and 16 "
            "kinds of value that only look like one, each six times in each of five contexts \u2014 a `.env` file, YAML, "
            "JSON, Python and a log line. A line is found when a counted finding starts on it."
        ),
        "",
        "| Credential | Lines | Found | Recall |",
        "|---|---|---|---|",
        *(
            f"| {key.split('/', 1)[1]} | {c['support']} | {c['correct']} | {ratio(c['correct'], c['support'])} |"
            for key, c in sorted(bench.items())
            if key.startswith("positive/")
        ),
        "",
        "| Look-alike | Lines | Flagged | Share flagged |",
        "|---|---|---|---|",
        *(
            f"| {key.split('/', 1)[1]} | {c['support']} | {c['predicted']} | {ratio(c['predicted'], c['support'])} |"
            for key, c in sorted(bench.items())
            if key.startswith("negative/")
        ),
        "",
        "| Context | Credential lines | Found | Recall | Look-alike lines | Flagged |",
        "|---|---|---|---|---|---|",
    ]

    for context in sorted({key.split("/")[1] for key in bench if key.startswith("context/")}):
        found, alike = bench[f"context/{context}/positive"], bench[f"context/{context}/negative"]
        lines.append(
            f"| {context} | {found['support']} | {found['correct']} | {ratio(found['correct'], found['support'])} | "
            f"{alike['support']} | {alike['predicted']} |",
        )

    lines += nemotron_text(measured["nemotron-pii"], provenance["nemotron-pii"])
    lines += [
        "",
        "### tab",
        "",
        (
            "The test documents of the Text Anonymization Benchmark, court judgments of the European Court of Human "
            f"Rights, person names as annotated by people ({tab['annotator']}). Licence {tab['license']}. Exact "
            "counts a predicted span equal to a labelled one; overlap one sharing a character with it."
        ),
        "",
        "| Scanner | Labelled | Predicted | Exact | Precision | Recall | Overlap precision | Overlap recall |",
        "|---|---|---|---|---|---|---|---|",
    ]

    for label, counts in (
        ("default", measured["tab"].get("person_name", {})),
        ("`PersonNames`", measured["tab:person-names"].get("person_name", {})),
        ("NER extra", tab_ner),
    ):
        support, predicted = counts.get("support", 0), counts.get("predicted", 0)
        exact, overlap = counts.get("exact", 0), counts.get("overlap", 0)
        lines.append(
            f"| {label} | {support} | {predicted} | {exact} | {ratio(exact, predicted)} | {ratio(exact, support)} | "
            f"{ratio(overlap, predicted)} | {ratio(overlap, support)} |",
        )

    return lines
