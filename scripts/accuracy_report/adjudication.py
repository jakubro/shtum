"""The section on verdicts a model adjudicated, and the curves it leaves unchanging."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from scripts.docs_pages import accuracy_charts
from scripts.docs_pages.folded import fold
from .precision import Counts, ratio


def adjudication(
    rows: Sequence[tuple[str, str, int, int, Counts, Counts]],
    charts: dict[str, str],
) -> list[str]:
    """The adjudication section's lines from its rows, its chart added to `charts`."""

    from shtum import classify

    note = (
        "With `Scanner(adjudicator=LocalModel(...))`, a field is put to the model when its strongest name "
        f"signal, at least {classify._NAMED}, and its values' strongest evidence, at least {classify._VALUED}, "
        f"name unrelated candidates, or when two unrelated candidates score within {classify._MARGIN} of each "
        f"other and the lower at least {classify._RIVAL}. `disputed-fields` is the hold-out split of tables "
        "generated so that names and values disagree, labelled by their generator; `natural` is every "
        "hold-out set above together. Each model's answers were recorded once and are replayed here. "
        "Precision and recall are micro averages over the set; Answered counts the fields whose verdict "
        "shows an answer. An answer naming the verdict the evidence already gave leaves it as it is; any "
        "other fuses the field again, and such verdicts are scored on curves fitted, one pair per field, on "
        "the training splits' verdicts fused again with Qwen3-4B's answers, whichever model answered; the "
        'tables under "Do scores mean what they say" hold them, one per model. Where fusing again leaves a '
        "field without an entity, or leaves a group pick on an entity neither offered nor the deterministic "
        "verdict's, the deterministic verdict stands, scored as without a model."
    )
    table = [
        "| Set | Model | Fields | Answered | Precision without | Recall without | Precision with | Recall with |",
        "|---|---|---|---|---|---|---|---|",
    ]

    for name, model, fields, answered, without, with_model in rows:
        table.append(
            f"| `{name}` | {model} | {fields} | {answered} | "
            f"{ratio(without['correct'], without['predicted'])} | {ratio(without['correct'], without['support'])} | "
            f"{ratio(with_model['correct'], with_model['predicted'])} | "
            f"{ratio(with_model['correct'], with_model['support'])} |",
        )

    return [
        "",
        "## Adjudicated verdicts",
        "",
        *fold(charts, "adjudicated", accuracy_charts.adjudication(rows), table, [note]),
    ]


def unchanging_curves(calibration: Mapping[str, Any]) -> tuple[list[str], list[str]]:
    """The entities, then the groups, whose adjudicated curve reads 0 at every knot."""

    entities, groups = (
        sorted(key for key, knots in calibration[table].items() if not any(fit for _, fit in knots))
        for table in ("adjudicated_entities", "adjudicated_groups")
    )

    return entities, groups


def unchanging_note(
    entities: Sequence[str],
    groups: Sequence[str],
    named: int,
    changed: int,
    financial: int,
    against: int,
) -> list[str]:
    """Return the Limits bullet on answers whose adjudicated curve reads 0, or [] when none does."""

    if not entities and not groups:
        return []

    answers = [
        *([_listed(entities)] if entities else []),
        *(
            [f"{_listed(groups)} or an entity under it without a curve of its own"]
            if groups
            else []
        ),
    ]

    return [
        (
            f"- An answer naming {', or naming '.join(answers)}{',' * (len(answers) > 1)} never becomes the verdict: on the training "
            "splits every verdict fused again to one of them was wrong, so its adjudicated curve reads 0 at "
            "every score, and the field keeps the verdict its evidence gave unless another candidate scores "
            f"at least 0.5 when fused again. Of the {named} replayed answers naming one, {changed} changed a "
            f"verdict. Of the {financial} replayed answers naming `financial` or an entity under it, {against} "
            "named one that is neither the field's label nor a group above it."
        ),
    ]


def _listed(names: Sequence[str]) -> str:
    quoted = [f"`{name}`" for name in names]

    return quoted[0] if len(quoted) == 1 else f"{', '.join(quoted[:-1])} or {quoted[-1]}"
