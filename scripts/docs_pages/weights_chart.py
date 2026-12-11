"""The fitted evidence weights as a dot plot: one panel per kind of evidence, one row per fit."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import NamedTuple

from .chart import Axis, Series
from .figure import Figure, Key
from .plot import Plot


LEFT = 150
RIGHT = 12
GAP = 14
TOP = 52
ROW = 16
TITLE_Y = 42
FOOTER = 42
LEVELS = {
    "pooled": Series("pooled", 1, "circle", "solid"),
    "group": Series("group", 2, "square", "solid"),
    "entity": Series("entity", 3, "diamond", "solid"),
}
RADIUS = 4
STEP = 0.5
PAD = 0.1


class Row(NamedTuple):
    """One fit: its level (`pooled`, `group` or `entity`), its row label and its weight per kind."""

    level: str
    label: str
    weights: Mapping[str, float]


def chart(rows: Sequence[Row], kinds: Sequence[str], title: str) -> str:
    """Return the dot plot of `rows`: a panel per kind, a rule at 1, fixed kinds drawn hollow."""

    fixed = [kind for kind in kinds if len({row.weights[kind] for row in rows}) == 1]
    fitted = [kind for kind in kinds if kind not in fixed]
    values = [row.weights[kind] for row in rows for kind in fitted]
    shared = _axis(min(values), max(values))
    width = (720 - LEFT - RIGHT - GAP * (len(kinds) - 1)) / len(kinds)
    height = TOP + ROW * len(rows) + FOOTER
    description = (
        f"A dot for each of {len(rows)} fits and each of {len(fitted)} fitted kinds of evidence, "
        f"from {min(values):.2f} to {max(values):.2f} around a weight of 1. "
        f"The kinds the fit leaves at their fixed start, {', '.join(fixed)}, are drawn hollow."
    )
    figure = Figure(title, description, height)
    centres = tuple(len(rows) - index - 0.5 for index in range(len(rows)))
    rows_axis = Axis("", 0, len(rows), tuple(centres))

    keys = [
        *(Key(level, "dot", series) for level, series in LEVELS.items()),
        Key("weight 1", "rule"),
    ]

    if fixed:
        keys.append(Key("fixed, not fitted", "dot", LEVELS["pooled"], hollow=True))

    figure.legend(keys, LEFT)

    for index, kind in enumerate(kinds):
        left = LEFT + index * (width + GAP)
        own = _axis(rows[0].weights[kind], rows[0].weights[kind]) if kind in fixed else shared
        panel = figure.plot(
            Plot(left, TOP, width, ROW * len(rows), own, rows_axis, y_labels=False),
        )
        figure.text(
            left + width / 2,
            TITLE_Y,
            f"{kind} (fixed)" if kind in fixed else kind,
            "tick panel small",
            "middle",
        )

        if kind not in fixed:
            panel.rule(x=1)

        for position, row in enumerate(rows):
            if index == 0:
                panel.row_label(centres[position], row.label)

            weight = row.weights[kind]
            panel.dot(
                LEVELS[row.level],
                weight,
                centres[position],
                f"{row.level} {row.label}: {kind} weight {weight:g}",
                {"panel": kind, "row": row.label, "x": f"{weight:.4f}"},
                radius=RADIUS,
                hollow=kind in fixed,
            )

    figure.text(
        LEFT + (720 - LEFT - RIGHT) / 2,
        height - 10,
        "Weight of the kind of evidence",
        "axis-name",
        "middle",
    )

    return figure.svg()


def _axis(low: float, high: float) -> Axis:
    first = math.floor((low - 0.01) / STEP) * STEP
    last = math.ceil((high + 0.01) / STEP) * STEP
    steps = round((last - first) / STEP)

    ticks = tuple(first + STEP * k for k in range(steps + 1))

    return Axis("Weight", first - PAD, last + PAD, ticks, places=1)
