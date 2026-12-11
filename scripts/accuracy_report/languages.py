"""The section on language packs and the hold-out sets that measure them."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from scripts.docs_pages import accuracy_charts
from scripts.docs_pages.folded import fold
from .precision import ratio


PUBLISHED_PACKS = frozenset({"en"})
LANGUAGE_DESCRIPTIONS = {
    "de": (
        "{fields} columns of German-valued web tables of SOTAB V2's training split that no other set holds, "
        'the hold-out half by table name, read by `Scanner(language=("en", "de"))`. Column names are removed '
        "and the labels are the sites' schema.org markup. Licence CC-BY-4.0."
    ),
    "nl": (
        "{fields} columns of Dutch-valued web tables of SOTAB V2's training split that no other set holds, "
        'the hold-out half by table name, read by `Scanner(language=("en", "nl"))`. Column names are removed '
        "and the labels are the sites' schema.org markup. Licence CC-BY-4.0."
    ),
    "pl": (
        "{fields} columns of Polish-valued web tables of SOTAB V2's training split that no other set holds, "
        'the hold-out half by table name, read by `Scanner(language=("en", "pl"))`. Column names are removed '
        "and the labels are the sites' schema.org markup. Licence CC-BY-4.0."
    ),
}


def language_section(
    packs: Sequence[str],
    unmeasured: frozenset[str] = frozenset(),
    held_out: Mapping[str, Mapping[str, Mapping[str, int]]] = {},
    sizes: Mapping[str, int] = {},
    named: Mapping[str, tuple[int, int, int, int]] = {},
    *,
    charts: dict[str, str],
) -> list[str]:
    """Each pack and what measures it: published sets, a language hold-out, dev data or nothing.

    `unmeasured` holds the packs no labelled column of their language measures, `held_out` the
    per-entity counts of each language's hold-out set by name and `sizes` its fields. `named` holds,
    per dev set whose columns carry their names, its columns, the files they come from, its
    sensitive columns and the files those come from. Each chart is added to `charts`.
    """

    published = {name.rsplit("-", 1)[1]: name for name in held_out}
    dev = {name.split(":")[0].rsplit("-", 1)[1]: counts for name, counts in named.items()}
    note = (
        "`Scanner()` reads `en` alone; the sets above measure it. A pack with a hold-out set labelled by "
        "the data's own markup is measured on it below, on values alone, and on dev data for its column "
        "names, whose counts are not published; a pack with dev data only publishes no counts; one no "
        "labelled column of its language reaches is not measured at all. Where a pack's column names have "
        "dev data, the row gives its size: the labelled columns, the files they come from, and how many "
        "of those files hold the sensitive ones."
    )
    table = [
        "| Pack | Measured on |",
        "|---|---|",
    ]

    for pack in packs:
        if pack in PUBLISHED_PACKS:
            measured = "the sets above"
        elif pack in published:
            measured = (
                f"`{published[pack]}` below; column names on dev data only, no counts published"
            )
        elif pack in unmeasured:
            measured = "none: no labelled columns of its language"
        else:
            measured = "dev data only, no counts published"

        if pack in dev:
            measured += f": {_named(*dev[pack])}"

        table.append(f"| `{pack}` | {measured} |")

    sized = [(pack, dev[pack][0], dev[pack][2]) for pack in packs if pack in dev]
    lines = ["", "## Language packs", ""]
    lines += (
        fold(charts, "packs", accuracy_charts.packs(sized), table, [note])
        if sized
        else [note, "", *table]
    )

    for name, counts in held_out.items():
        description = LANGUAGE_DESCRIPTIONS[name.rsplit("-", 1)[1]].format(fields=sizes[name])
        table = [
            "| Entity | Labelled | Predicted | Correct | Precision | Recall |",
            "|---|---|---|---|---|---|",
        ]
        items = sorted(counts.items(), key=lambda kv: (-kv[1]["support"], kv[0]))

        for entity, held in items:
            support, predicted, correct = held["support"], held["predicted"], held["correct"]
            table.append(
                f"| {entity} | {support} | {predicted} | {correct} | "
                f"{ratio(correct, predicted)} | {ratio(correct, support)} |",
            )

        lines += [
            "",
            f"### {name}",
            "",
            *fold(
                charts,
                f"per-entity-{accuracy_charts.slug(name)}",
                accuracy_charts.entities(name, items),
                table,
                [description],
            ),
        ]

    return lines


def _named(columns: int, files: int, sensitive: int, holding: int) -> str:
    held = f"{sensitive} sensitive from {holding} of them" if sensitive else "none sensitive"

    return f"{columns} columns from {files} file{'s' * (files != 1)}, {held}"
