"""The sections on the entities under `financial`, which a column's name decides."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from scripts.docs_pages import accuracy_charts
from scripts.docs_pages.folded import fold
from .precision import ratio


def financial(counts: Mapping[str, Mapping[str, int]]) -> list[tuple[str, Mapping[str, int]]]:
    """Return the `financial` entities of `counts` labelled or predicted, most labelled first."""

    from shtum import Taxonomy

    taxonomy = Taxonomy()

    return sorted(
        (
            (entity, held)
            for entity, held in counts.items()
            if (entity == "financial" or "financial" in taxonomy.ancestors(entity))
            and (held["support"] or held["predicted"])
        ),
        key=lambda kv: (-kv[1]["support"], kv[0]),
    )


def nemotron_text(
    counts: Mapping[str, Mapping[str, int]],
    provenance: Mapping[str, Any],
    charts: dict[str, str],
) -> list[str]:
    """The financial entities' span counts on Nemotron-PII, their chart added to `charts`."""

    held = financial(counts)
    note = (
        "Nemotron-PII's synthetic documents, labelled by the dataset's span labels, scanned as text; only "
        "the entities under `financial` are listed, since they are the ones a column name decides. "
        f"Licence {provenance['license']}. Exact counts a predicted span equal to a labelled one; overlap "
        "one sharing a character with it."
    )
    table = [
        "| Entity | Labelled | Predicted | Exact | Precision | Recall | Overlap precision | Overlap recall |",
        "|---|---|---|---|---|---|---|---|",
        *(
            f"| {entity} | {c['support']} | {c['predicted']} | {c['exact']} | {ratio(c['exact'], c['predicted'])} | "
            f"{ratio(c['exact'], c['support'])} | {ratio(c['overlap'], c['predicted'])} | "
            f"{ratio(c['overlap'], c['support'])} |"
            for entity, c in held
        ),
    ]
    drawn = accuracy_charts.spans(
        "Exact and overlap precision and recall of financial entities on Nemotron-PII",
        held,
    )

    return ["", "### nemotron-pii", "", *fold(charts, "nemotron-pii", drawn, table, [note])]


def schemapile_section(
    counts: Mapping[str, Mapping[str, int]],
    size: int,
    provenance: Mapping[str, Any],
    charts: dict[str, str],
) -> tuple[str, list[str]]:
    """The datasets-table row and per-entity section of SchemaPile's hold-out, `financial` only."""

    row = (
        f"| `schemapile` | real | {size} | Columns of SchemaPile-Perm, names, types and siblings only, no values, "
        "the hold-out part by table name | an LLM (Claude) from each column's name, type and siblings | "
        f"{provenance['license']} |"
    )
    note = (
        "Only the entities under `financial` are published from this set. Its labels are an LLM's reading "
        "of each column's name, type and siblings, and the values were replaced by placeholders, so a "
        "precision here is agreement with a labeller that read the same names as the verdict did, which "
        "overstates what a name alone achieves on columns nobody read."
    )
    items = financial(counts)
    table = [
        "| Entity | Labelled | Predicted | Correct | Precision | Recall |",
        "|---|---|---|---|---|---|",
        *(
            f"| {entity} | {c['support']} | {c['predicted']} | {c['correct']} | "
            f"{ratio(c['correct'], c['predicted'])} | {ratio(c['correct'], c['support'])} |"
            for entity, c in items
        ),
    ]
    drawn = accuracy_charts.entities("schemapile", items)

    return row, [
        "",
        "### schemapile",
        "",
        *fold(charts, "per-entity-schemapile", drawn, table, [note]),
    ]
