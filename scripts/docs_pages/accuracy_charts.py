"""The charts leading the sections `accuracy.py` writes in `docs/ACCURACY.md`, from their tables."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from scripts.accuracy_report.precision import Cut, Reliability
from .chart import Marker, Series
from .count_chart import Row as CountRow
from .count_chart import bars
from .folded import Drawn
from .forest_chart import Cell, Pair, PairPanel, PairRow, Panel, Row, dumbbell, forest
from .plane_chart import counted, plane
from .reliability_chart import Bucket, reliability
from .threshold_chart import threshold


Counts = Mapping[str, int]
Items = Sequence[tuple[str, Counts]]
PRECISION = Series("Precision", 1, "circle", "solid")
RECALL = Series("Recall", 2, "square", "solid")
CATEGORY = Series("category", 1, "circle", "solid")
REAL = Series("real", 1, "square", "solid")
SYNTHETIC = Series("synthetic", 2, "circle", "solid")
LABELLED = Series("labelled real columns", 1, "square", "solid")
COLUMNS = Series("columns", 1, "square", "solid")
SENSITIVE = Series("sensitive columns", 2, "circle", "solid")
LABELLED_POINTS = 8
NOTHING_PREDICTED = "none predicted"
NOTHING_LABELLED = "none labelled"


def slug(name: str) -> str:
    """Return `name` as a file-name part: lowercase letters and digits joined by hyphens."""

    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def datasets(sizes: Sequence[tuple[str, str, int]]) -> Drawn:
    """Return each dataset's `(name, kind, fields)` on a log axis, real and synthetic apart."""

    title = "Fields in each dataset, real and synthetic"
    rows = [
        CountRow(name, (fields if kind == "real" else None, fields if kind != "real" else None))
        for name, kind, fields in sizes
    ]

    return Drawn(title, bars(title, rows, (REAL, SYNTHETIC), "Fields (log scale)"))


def entities(name: str, items: Items) -> Drawn:
    """Return each entity's precision and recall with 95% Wilson intervals, in table order."""

    title = f"Precision and recall of each entity on {name}"
    rows = [
        Row(
            f"{entity} ({counts['support']})",
            (
                Cell(counts["correct"], counts["predicted"]),
                Cell(counts["correct"], counts["support"]),
            ),
        )
        for entity, counts in items
    ]
    panels = (
        Panel("Precision", PRECISION, NOTHING_PREDICTED),
        Panel("Recall", RECALL, NOTHING_LABELLED),
    )

    return Drawn(title, forest(title, rows, panels, unit="entities, each with its labelled count"))


def real_columns(items: Sequence[tuple[str, int]]) -> Drawn:
    """Return each entity's labelled real columns on a log axis, `none` where none is labelled."""

    title = "Labelled real columns behind each entity"
    rows = [CountRow(entity, (count,)) for entity, count in items]

    return Drawn(title, bars(title, rows, (LABELLED,), "Labelled real columns (log scale)"))


def reliable(
    heading: str,
    rows: Sequence[Reliability],
    error: float | None,
) -> Drawn:
    """Return a pool's reliability diagram from its `rows` and expected calibration error."""

    title = f"{heading}: precision against mean score, by score bucket"
    buckets = [Bucket(r.low, r.high, r.count, r.precision, *r.interval, r.mean) for r in rows]

    return Drawn(title, reliability(title, buckets, error))


def thresholds(heading: str, cuts: Sequence[Cut]) -> Drawn:
    """Return precision and recall with 95% Wilson intervals as the threshold rises, from `cuts`."""

    title = f"{heading}: precision and recall as the verdict threshold rises"

    return Drawn(title, threshold(title, cuts))


def adjudication(rows: Sequence[tuple[str, str, int, int, Counts, Counts]]) -> Drawn:
    """Return precision and recall without and with a model for each set and model of `rows`."""

    title = "Precision and recall without and with a model"
    pairs = [
        PairRow(
            f"{name}, {model}",
            (
                Pair(
                    Cell(without["correct"], without["predicted"]),
                    Cell(with_model["correct"], with_model["predicted"]),
                ),
                Pair(
                    Cell(without["correct"], without["support"]),
                    Cell(with_model["correct"], with_model["support"]),
                ),
            ),
        )
        for name, model, _, _, without, with_model in rows
    ]
    panels = (PairPanel("Precision", NOTHING_PREDICTED), PairPanel("Recall", NOTHING_LABELLED))

    return Drawn(
        title,
        dumbbell(
            title,
            pairs,
            panels,
            (_stage("without a model", 1, "circle"), _stage("with a model", 2, "square")),
        ),
    )


def credentials(items: Items) -> Drawn:
    """Return CredData categories by precision and recall, sized by true rows, largest labelled."""

    title = "CredData categories by precision and recall"
    ranked = sorted(items, key=lambda item: -item[1]["support"])
    labelled = {category for category, _ in ranked[:LABELLED_POINTS]}
    marks = [
        counted(
            category,
            Cell(counts["correct"], counts["predicted"]),
            Cell(counts["correct"], counts["support"]),
            CATEGORY,
            size=counts["support"],
            labelled=category in labelled,
        )
        for category, counts in items
    ]

    return Drawn(title, plane(title, marks, 1, size_name="area: true rows"))


def kinds(items: Sequence[tuple[str, Counts]]) -> Drawn:
    """Return the recall of each secrets-bench credential kind, from its lines and those found."""

    title = "Recall of each kind of credential in the secrets bench"
    rows = [Row(kind, (Cell(counts["correct"], counts["support"]),)) for kind, counts in items]

    return Drawn(
        title,
        forest(
            title,
            rows,
            (Panel("Recall", RECALL, NOTHING_LABELLED),),
            unit="kinds of credential",
        ),
    )


def look_alikes(items: Sequence[tuple[str, Counts]]) -> Drawn:
    """Return the share of each kind of look-alike line flagged in the secrets bench."""

    title = "Share of each kind of look-alike line flagged in the secrets bench"
    rows = [Row(kind, (Cell(counts["predicted"], counts["support"]),)) for kind, counts in items]

    return Drawn(
        title,
        forest(
            title,
            rows,
            (Panel("Share flagged", PRECISION, "none"),),
            unit="kinds of look-alike",
        ),
    )


def contexts(items: Sequence[tuple[str, Counts, Counts]]) -> Drawn:
    """Return, per context, the recall of credential lines and the share of look-alikes flagged."""

    title = "Recall and false flags of the secrets bench in each context"
    rows = [
        Row(
            context,
            (
                Cell(found["correct"], found["support"]),
                Cell(alike["predicted"], alike["support"]),
            ),
        )
        for context, found, alike in items
    ]
    panels = (
        Panel("Credential lines found", RECALL, NOTHING_LABELLED),
        Panel("Look-alike lines flagged", PRECISION, "none"),
    )

    return Drawn(title, forest(title, rows, panels, unit="contexts"))


def spans(title: str, items: Sequence[tuple[str, Counts]]) -> Drawn:
    """Return exact and overlap precision and recall per text-table row, as the section counts."""

    pairs = [
        PairRow(
            label,
            (
                Pair(
                    Cell(counts["exact"], counts["predicted"]),
                    Cell(counts["overlap"], counts["predicted"]),
                ),
                Pair(
                    Cell(counts["exact"], counts["support"]),
                    Cell(counts["overlap"], counts["support"]),
                ),
            ),
        )
        for label, counts in items
    ]
    panels = (PairPanel("Precision", NOTHING_PREDICTED), PairPanel("Recall", NOTHING_LABELLED))

    return Drawn(
        title,
        dumbbell(
            title,
            pairs,
            panels,
            (_stage("exact", 1, "circle"), _stage("overlap", 2, "square")),
        ),
    )


def packs(sizes: Sequence[tuple[str, int, int]]) -> Drawn:
    """Return each dev-data pack's dev and sensitive columns as `(pack, columns, sensitive)`."""

    title = "Dev columns behind each language pack"
    rows = [CountRow(pack, (columns, sensitive)) for pack, columns, sensitive in sizes]

    return Drawn(title, bars(title, rows, (COLUMNS, SENSITIVE), "Columns (log scale)"))


def _stage(name: str, slot: int, marker: Marker) -> Series:
    return Series(name, slot, marker, "solid")
