"""Forest plots: shares with 95% Wilson intervals, and the same shares before and after a change."""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from scripts.accuracy_report.precision import ratio, wilson
from .chart import LEGEND_CHARACTER, LEGEND_GAP, LEGEND_SWATCH, WIDTH, Axis, Series
from .figure import Figure, Key
from .plot import Plot


LEFT_MAX = 300
CHARACTER = 5.6
RIGHT = 12
GAP = 32
TOP = 56
FOOTER = 44
TITLE_Y = 46
RADIUS = 4
THICKNESS = 3
PAIR_THICKNESS = 2
PAIR_OFFSET = 0.1
INTERVAL = "95% Wilson interval"
SHARES = Axis("Share", 0, 1, (0, 0.25, 0.5, 0.75, 1), places=2)
NEUTRAL = Series("change", 0, "circle", "solid")


class Cell(NamedTuple):
    """A share: `correct` out of `total`; a total of 0 leaves no share to draw."""

    correct: int
    total: int


class Panel(NamedTuple):
    """One panel: its title, the series it draws and the note written where a row's total is 0."""

    name: str
    series: Series
    none: str


class Row(NamedTuple):
    """One row: its label and one cell per panel."""

    label: str
    cells: Sequence[Cell]


class PairPanel(NamedTuple):
    """A panel of a before-and-after chart: its title and the note written where a total is 0."""

    name: str
    none: str


class Pair(NamedTuple):
    """A share before a change and the same share after it."""

    before: Cell
    after: Cell


class PairRow(NamedTuple):
    """One row of a before-and-after chart: its label and one pair per panel."""

    label: str
    pairs: Sequence[Pair]


def forest(
    title: str,
    rows: Sequence[Row],
    panels: Sequence[Panel],
    *,
    unit: str = "rows",
) -> str:
    """Return a dot and interval per row in each panel, `none` where a panel has no share."""

    layout = _Layout(title, [row.label for row in rows], len(panels), row_height=16)
    figure = layout.figure(
        _description(unit, rows, [panel.name for panel in panels], [row.cells for row in rows]),
    )
    keys = [
        *(Key(panel.name, "dot", panel.series) for panel in panels),
        Key(INTERVAL, "line", NEUTRAL),
    ]
    figure.legend(keys, layout.legend_left(keys))

    for index, panel in enumerate(panels):
        plot = layout.plot(figure, index, panel.name)

        for position, row in enumerate(rows):
            if index == 0:
                plot.row_label(layout.centres[position], row.label)

            cell = row.cells[index]
            centre = layout.centres[position]

            if not cell.total:
                plot.label(0, centre, panel.none, dx=4, dy=3)

                continue

            low, high = wilson(cell.correct, cell.total)
            share = cell.correct / cell.total
            where = {"panel": panel.name, "row": row.label}
            tip = f"{row.label}: {panel.name.lower()} {ratio(cell.correct, cell.total)}, {cell.correct} of {cell.total}"
            plot.bar(
                panel.series,
                low,
                high,
                centre,
                THICKNESS,
                tip,
                {**where, "x": f"{share:.4f}", "low": f"{low:.4f}", "high": f"{high:.4f}"},
            )
            plot.dot(
                panel.series,
                share,
                centre,
                tip,
                {
                    **where,
                    "x": f"{share:.4f}",
                    "correct": str(cell.correct),
                    "total": str(cell.total),
                },
                radius=RADIUS,
            )

    return figure.svg()


def dumbbell(
    title: str,
    rows: Sequence[PairRow],
    panels: Sequence[PairPanel],
    names: tuple[Series, Series],
) -> str:
    """Return, per row and panel, the share before and after a change, joined, with intervals."""

    before, after = names
    layout = _Layout(title, [row.label for row in rows], len(panels), row_height=30)
    cells = [
        [pair.before for pair in row.pairs] + [pair.after for pair in row.pairs] for row in rows
    ]
    figure = layout.figure(
        _description(
            "rows",
            rows,
            [panel.name for panel in panels],
            cells,
            f"{before.name} and {after.name}",
        ),
    )
    keys = [
        Key(before.name, "dot", before, hollow=True),
        Key(after.name, "dot", after),
        Key(INTERVAL, "line", NEUTRAL),
    ]
    figure.legend(keys, layout.legend_left(keys))

    for index, panel in enumerate(panels):
        plot = layout.plot(figure, index, panel.name)

        for position, row in enumerate(rows):
            if index == 0:
                plot.row_label(layout.centres[position], row.label)

            pair = row.pairs[index]
            centre = layout.centres[position]
            placed = []

            for series, cell, side, hollow in (
                (before, pair.before, 1, True),
                (after, pair.after, -1, False),
            ):
                if not cell.total:
                    plot.label(
                        0,
                        centre + side * PAIR_OFFSET * 2,
                        f"{series.name}: {panel.none}",
                        dx=4,
                        dy=3,
                    )

                    continue

                low, high = wilson(cell.correct, cell.total)
                share = cell.correct / cell.total
                placed.append((series, cell, share, low, high, side, hollow))

            if len(placed) == 2:
                plot.line(NEUTRAL, [(placed[0][2], centre), (placed[1][2], centre)])

            for series, cell, share, low, high, side, hollow in placed:
                where = {"panel": panel.name, "row": row.label, "stage": series.name}
                tip = (
                    f"{row.label}, {series.name}: {panel.name.lower()} "
                    f"{ratio(cell.correct, cell.total)}, {cell.correct} of {cell.total}"
                )
                plot.bar(
                    series,
                    low,
                    high,
                    centre + side * PAIR_OFFSET * 2,
                    PAIR_THICKNESS,
                    tip,
                    {**where, "x": f"{share:.4f}", "low": f"{low:.4f}", "high": f"{high:.4f}"},
                )
                plot.dot(
                    series,
                    share,
                    centre,
                    tip,
                    {
                        **where,
                        "x": f"{share:.4f}",
                        "correct": str(cell.correct),
                        "total": str(cell.total),
                    },
                    radius=RADIUS,
                    hollow=hollow,
                )

    return figure.svg()


class _Layout:
    def __init__(self, title: str, labels: Sequence[str], panels: int, row_height: int) -> None:
        self.title = title
        self.panels = panels
        self.row_height = row_height
        self.rows = len(labels)
        self.left = min(LEFT_MAX, 12 + CHARACTER * max(map(len, labels), default=0))
        self.width = (WIDTH - self.left - RIGHT - GAP * (panels - 1)) / panels
        self.height = TOP + row_height * self.rows + FOOTER
        self.centres = tuple(self.rows - index - 0.5 for index in range(self.rows))
        self.rows_axis = Axis("", 0, self.rows, self.centres)

    def legend_left(self, keys: Sequence[Key]) -> float:
        needed = sum(
            LEGEND_SWATCH + 8 + LEGEND_CHARACTER * len(key.label) + LEGEND_GAP for key in keys
        )

        return max(8.0, min(self.left, WIDTH - RIGHT - needed))

    def figure(self, description: str) -> Figure:
        return Figure(self.title, description, int(self.height))

    def plot(self, figure: Figure, index: int, name: str) -> Plot:
        left = self.left + index * (self.width + GAP)
        plot = figure.plot(
            Plot(
                left,
                TOP,
                self.width,
                self.row_height * self.rows,
                SHARES,
                self.rows_axis,
                y_labels=False,
            ),
        )
        figure.text(left + self.width / 2, TITLE_Y, name, "tick panel small", "middle")
        figure.text(
            left + self.width / 2,
            self.height - 10,
            f"{name} (0 to 1)",
            "axis-name",
            "middle",
        )

        return plot


def _description(
    unit: str,
    rows: Sequence[object],
    names: Sequence[str],
    cells: Sequence[Sequence[Cell]],
    stages: str = "",
) -> str:
    shares = [c.correct / c.total for row in cells for c in row if c.total]
    drawn = f" {stages}," if stages else ""

    return (
        f"A dot and its {INTERVAL} for each of {len(rows)} {unit},{drawn} in a panel each for "
        f"{', '.join(name.lower() for name in names)}. {len(shares)} shares are drawn, from "
        f"{min(shares, default=0):.3f} to {max(shares, default=0):.3f}; a row with nothing to divide is marked, not drawn."
    )
