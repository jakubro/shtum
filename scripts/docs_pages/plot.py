"""A plot: one figure rectangle over two axes, with grid, reference lines, lines, dots and bars."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from html import escape

from .chart import (
    MARKER_RADIUS,
    Axis,
    Point,
    Series,
    coord,
    path_data,
    shape,
    text_element,
    unit,
)


TICK_DROP = 14
STYLE = """.s0{--c:var(--ink-2)}
.chart text.small{font-size:10px}
.chart text.panel{font-weight:600}
.rule{fill:none;stroke:var(--ink-2);stroke-width:1;stroke-dasharray:2 3}
.guide{fill:none;stroke:var(--ink-2);stroke-width:1;stroke-dasharray:5 3}
.bar{fill:var(--c);stroke:var(--surface);stroke-width:1}
.hollow{fill:var(--surface);stroke:var(--c);stroke-width:1.5}"""


class Plot:
    """One rectangle of a figure over its two axes; its marks are written out by the figure."""

    def __init__(
        self,
        left: float,
        top: float,
        width: float,
        height: float,
        x: Axis,
        y: Axis,
        *,
        x_labels: bool = True,
        y_labels: bool = True,
        small: bool = True,
    ) -> None:
        self.left = left
        self.top = top
        self.width = width
        self.height = height
        self.x = x
        self.y = y
        self._x_labels = x_labels
        self._y_labels = y_labels
        self._tick = "tick small" if small else "tick"
        self._small = " small" if small else ""
        self._rules: list[str] = []
        self._bars: list[str] = []
        self._lines: list[str] = []
        self._marks: list[str] = []
        self._labels: list[str] = []

    def px(self, value: float) -> float:
        """Return the pixel column of an x value."""

        return self.left + unit(self.x, value) * self.width

    def py(self, value: float) -> float:
        """Return the pixel row of a y value."""

        return self.top + self.height - unit(self.y, value) * self.height

    def rule(self, *, x: float | None = None, y: float | None = None) -> None:
        """Draw a dotted reference line across the plot at an x value or a y value."""

        if y is not None:
            d = f"M{coord(self.left)} {coord(self.py(y))}H{coord(self.left + self.width)}"
        elif x is not None:
            d = f"M{coord(self.px(x))} {coord(self.top)}V{coord(self.top + self.height)}"
        else:
            raise ValueError("a rule needs an x or a y")

        self._rules.append(f'<path class="rule" d="{d}"/>')

    def line(self, series: Series, points: Sequence[Point]) -> None:
        """Draw the series through `points`, dashed where the series is."""

        drawn = [(self.px(x), self.py(y)) for x, y in points]
        dash = " dashed" if series.dash == "dashed" else ""
        self._lines.append(f'<path class="line s{series.slot}{dash}" d="{path_data(drawn)}"/>')

    def guide(self, points: Sequence[Point]) -> None:
        """Draw a dashed guide through `points`, such as the path from a mark to an axis."""

        drawn = [(self.px(x), self.py(y)) for x, y in points]
        self._lines.append(f'<path class="guide" d="{path_data(drawn)}"/>')

    def dot(
        self,
        series: Series,
        x: float,
        y: float,
        tip: str,
        data: Mapping[str, str],
        *,
        radius: float = MARKER_RADIUS,
        hollow: bool = False,
    ) -> None:
        """Mark `(x, y)` with the series' marker, holding `data` as attributes."""

        classes = f"mark dot s{series.slot}" + (" hollow" if hollow else "")
        self._marks.append(
            shape(series.marker, classes, self.px(x), self.py(y), radius, _data(series, data), tip),
        )

    def bar(
        self,
        series: Series,
        low: float,
        high: float,
        y: float,
        thickness: float,
        tip: str,
        data: Mapping[str, str],
    ) -> None:
        """Draw a horizontal bar from `low` to `high` centred on `y`, with `data` as attributes."""

        left, right = sorted((self.px(low), self.px(high)))
        top = self.py(y) - thickness / 2
        self._bars.append(
            f'<rect class="mark bar s{series.slot}" x="{coord(left)}" y="{coord(top)}" '
            f'width="{coord(right - left)}" height="{coord(thickness)}" {_data(series, data)}>'
            f"<title>{escape(tip)}</title></rect>",
        )

    def vbar(
        self,
        series: Series,
        x: float,
        low: float,
        high: float,
        thickness: float,
        tip: str,
        data: Mapping[str, str],
    ) -> None:
        """Draw a vertical bar from `low` to `high` centred on `x`, holding `data` as attributes."""

        top, bottom = sorted((self.py(low), self.py(high)))
        left = self.px(x) - thickness / 2
        self._bars.append(
            f'<rect class="mark bar s{series.slot}" x="{coord(left)}" y="{coord(top)}" '
            f'width="{coord(thickness)}" height="{coord(bottom - top)}" {_data(series, data)}>'
            f"<title>{escape(tip)}</title></rect>",
        )

    def label(
        self,
        x: float,
        y: float,
        text: str,
        *,
        dx: float = 0.0,
        dy: float = 4.0,
        anchor: str = "start",
    ) -> None:
        """Write `text` at `(x, y)`, shifted by `dx` and `dy` pixels."""

        self._labels.append(
            text_element(
                f"direct{self._small}",
                self.px(x) + dx,
                self.py(y) + dy,
                text,
                anchor,
            ),
        )

    def row_label(self, y: float, text: str) -> None:
        """Write `text` left of the plot, level with a y value."""

        self._labels.append(
            text_element(f"tick{self._small}", self.left - 8, self.py(y) + 4, text, "end"),
        )

    def parts(self) -> list[str]:
        """Return the grid, axis, reference lines, bars, lines, marks and labels, in order drawn."""

        return [
            *self._frame(),
            *self._rules,
            *self._bars,
            *self._lines,
            *self._marks,
            *self._labels,
        ]

    def _frame(self) -> list[str]:
        right, bottom = self.left + self.width, self.top + self.height
        parts = []

        for tick in self.y.ticks:
            y = self.py(tick)
            parts.append(f'<path class="grid" d="M{coord(self.left)} {coord(y)}H{coord(right)}"/>')

            if self._y_labels:
                label = f"{tick:.{self.y.places}f}"
                parts.append(text_element(self._tick, self.left - 6, y + 3.5, label, "end"))

        for tick in self.x.ticks:
            x = self.px(tick)
            parts.append(f'<path class="grid" d="M{coord(x)} {coord(self.top)}V{coord(bottom)}"/>')

            if self._x_labels:
                label = f"{tick:,.{self.x.places}f}"
                parts.append(text_element(self._tick, x, bottom + TICK_DROP, label, "middle"))

        parts.append(
            f'<path class="axis" d="M{coord(self.left)} {coord(bottom)}H{coord(right)}"/>',
        )

        return parts


def _data(series: Series, data: Mapping[str, str]) -> str:
    attributes = {"series": series.name, **data}

    return " ".join(f'data-{key}="{escape(value)}"' for key, value in attributes.items())
