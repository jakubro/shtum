"""Count bars: a count per row on a log axis, one bar per series, `none` where a count is 0."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import NamedTuple

from .chart import WIDTH, Axis, Series
from .figure import Figure, Key
from .plot import Plot


LEFT_MAX = 300
CHARACTER = 5.6
RIGHT = 70
TOP = 56
FOOTER = 44
BAR = 9
ROW_PAD = 8


class Row(NamedTuple):
    """One row: its label and one count per series; None draws nothing, 0 writes `none`."""

    label: str
    counts: Sequence[int | None]


def bars(title: str, rows: Sequence[Row], series: Sequence[Series], axis_name: str) -> str:
    """Return a bar per row and series on a log axis from 1, each ending in its count."""

    top = max((count for row in rows for count in row.counts if count), default=1)
    decades = math.ceil(math.log10(top + 1))
    axis = Axis(axis_name, 1, 10**decades, tuple(10**k for k in range(decades + 1)), log=True)
    left = min(LEFT_MAX, 12 + CHARACTER * max(len(row.label) for row in rows))
    most = max(sum(count is not None for count in row.counts) for row in rows)
    pitch = ROW_PAD + (BAR + 2) * most
    height = TOP + pitch * len(rows) + FOOTER
    shown = len(rows)
    description = (
        f"A bar for the count of each of {shown} rows on a logarithmic axis, "
        f"{', '.join(item.name for item in series)}; the largest is {top:,}, and a count of 0 is written none."
    )
    figure = Figure(title, description, height)
    figure.legend([Key(item.name, "bar", item) for item in series], left)
    centres = tuple(shown - index - 0.5 for index in range(shown))
    plot = figure.plot(
        Plot(
            left,
            TOP,
            WIDTH - left - RIGHT,
            pitch * shown,
            axis,
            Axis("", 0, shown, centres),
            y_labels=False,
        ),
    )
    figure.text(left + (WIDTH - left - RIGHT) / 2, height - 10, axis_name, "axis-name", "middle")

    for position, row in enumerate(rows):
        centre = centres[position]
        plot.row_label(centre, row.label)
        drawn = [(k, count) for k, count in enumerate(row.counts) if count is not None]

        for order, (k, count) in enumerate(drawn):
            offset = (order - (len(drawn) - 1) / 2) * (BAR + 2) / pitch
            y = centre - offset

            if not count:
                plot.label(1, y, "none", dx=4, dy=3)

                continue

            tip = f"{row.label}: {count:,} {series[k].name}"
            plot.bar(
                series[k],
                1,
                count,
                y,
                BAR,
                tip,
                {"row": row.label, "x": str(count)},
            )
            plot.label(count, y, f"{count:,}", dx=5, dy=3)

    return figure.svg()
