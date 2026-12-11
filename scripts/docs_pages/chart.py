"""A chart drawn as a standalone SVG: scales, axes, bands, lines, marked points and labels.

The file carries its own light and dark colours, so it reads the same as an image or inline.
Each mark holds its plotted values as `data-*` attributes and a `<title>` tooltip.
Coordinates print with two decimals, so the same data gives the same bytes.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from html import escape
from typing import Literal


Marker = Literal["circle", "square", "diamond"]
Dash = Literal["solid", "dashed"]
Point = tuple[float, float]

WIDTH = 720
HEIGHT = 400
MARGIN_LEFT = 64
MARGIN_RIGHT = 128
MARGIN_TOP = 60
MARGIN_BOTTOM = 56
MARKER_RADIUS = 5
CAP = 4
LEGEND_CHARACTER = 7
LEGEND_SWATCH = 28
LEGEND_GAP = 28
LEGEND_Y = 20

# Tuned to these surfaces: recheck contrast and colour-vision distinctness after a hex edit.
LIGHT = {
    "surface": "#faf8f8",
    "ink": "#46393a",
    "ink-2": "#5a5050",
    "grid": "#e1dddd",
    "s1": "#257de0",
    "s2": "#d9601f",
    "s3": "#00977a",
}
DARK = {
    "surface": "#121111",
    "ink": "#c9b9b9",
    "ink-2": "#978c8c",
    "grid": "#2e2a2a",
    "s1": "#338ced",
    "s2": "#e76624",
    "s3": "#00a888",
}


@dataclass(frozen=True)
class Series:
    """One plotted entity: name, colour slot (1-3; 0 is neutral ink), marker shape and line dash."""

    name: str
    slot: int
    marker: Marker
    dash: Dash


@dataclass(frozen=True)
class Axis:
    """A linear or log axis over `low` to `high`, labelled at `ticks` with `places` decimals."""

    name: str
    low: float
    high: float
    ticks: tuple[float, ...]
    log: bool = False
    places: int = 0


class Chart:
    """The marks of one chart over its two axes, written out by `svg`."""

    def __init__(
        self,
        title: str,
        description: str,
        x: Axis,
        y: Axis,
        series: Sequence[Series],
        interval_name: str,
    ) -> None:
        self.title = title
        self.description = description
        self.x = x
        self.y = y
        self.series = series
        self.interval_name = interval_name
        self._bands: list[str] = []
        self._lines: list[str] = []
        self._marks: list[str] = []
        self._labels: list[str] = []

    def band(self, series: Series, points: Sequence[tuple[float, float, float]]) -> None:
        """Shade the region between the lower and upper bounds at each `(x, low, high)`."""

        upper = [(self._px(x), self._py(high)) for x, _, high in points]
        lower = [(self._px(x), self._py(low)) for x, low, _ in points]
        outline = path_data(upper) + " " + path_data(lower[::-1], "L")
        self._bands.append(f'<path class="band s{series.slot}" d="{outline}Z"/>')
        self._bands.append(f'<path class="edge s{series.slot}" d="{path_data(upper)}"/>')
        self._bands.append(f'<path class="edge s{series.slot}" d="{path_data(lower)}"/>')

    def line(self, series: Series, points: Sequence[Point]) -> None:
        """Draw the series through `points`, dashed where the series is."""

        drawn = [(self._px(x), self._py(y)) for x, y in points]
        dash = " dashed" if series.dash == "dashed" else ""
        self._lines.append(f'<path class="line s{series.slot}{dash}" d="{path_data(drawn)}"/>')

    def marker(
        self,
        series: Series,
        x: float,
        y: float,
        low: float,
        high: float,
        tip: str,
        dodge: float = 0.0,
    ) -> None:
        """Mark `(x, y)` with a whisker from `low` to `high`, shifted `dodge` pixels sideways."""

        px, py = self._px(x) + dodge, self._py(y)
        top, bottom = self._py(high), self._py(low)
        values = (
            f'data-series="{escape(series.name)}" data-x="{x:g}" data-y="{y:.4f}" '
            f'data-low="{low:.4f}" data-high="{high:.4f}"'
        )
        whisker = (
            f"M{coord(px)} {coord(top)}V{coord(bottom)}"
            f"M{coord(px - CAP)} {coord(top)}H{coord(px + CAP)}"
            f"M{coord(px - CAP)} {coord(bottom)}H{coord(px + CAP)}"
        )
        self._marks.append(
            "\n".join(
                [
                    f'<g class="mark s{series.slot}" {values}>',
                    f"<title>{escape(tip)}</title>",
                    f'<path class="whisker" d="{whisker}"/>',
                    shape(series.marker, "dot", px, py),
                    "</g>",
                ],
            ),
        )

    def label(self, y: float, text: str) -> None:
        """Write `text` to the right of the plot at height `y`."""

        x = WIDTH - MARGIN_RIGHT + MARKER_RADIUS + 10
        self._labels.append(text_element("direct", x, self._py(y) + 4, text))

    def svg(self) -> str:
        """Return the chart as the text of an SVG file."""

        parts = [
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" '
                f'width="{WIDTH}" height="{HEIGHT}" class="plot" role="img">'
            ),
            f"<title>{escape(self.title)}</title>",
            f"<desc>{escape(self.description)}</desc>",
            f"<style>{stylesheet()}</style>",
            '<g class="chart">',
            f'<rect class="surface" width="{WIDTH}" height="{HEIGHT}"/>',
            *self._axes(),
            *self._bands,
            *self._lines,
            *self._marks,
            *self._labels,
            *self._legend(),
            "</g>",
            "</svg>",
        ]

        return "\n".join(parts) + "\n"

    def _axes(self) -> list[str]:
        left, right = MARGIN_LEFT, WIDTH - MARGIN_RIGHT
        top, bottom = MARGIN_TOP, HEIGHT - MARGIN_BOTTOM
        parts = []

        for tick in self.y.ticks:
            y = self._py(tick)
            parts.extend(
                [
                    f'<path class="grid" d="M{left} {coord(y)}H{right}"/>',
                    text_element("tick", left - 8, y + 4, f"{tick:.{self.y.places}f}", "end"),
                ],
            )

        for tick in self.x.ticks:
            x = self._px(tick)
            parts.extend(
                [
                    f'<path class="grid" d="M{coord(x)} {top}V{bottom}"/>',
                    text_element("tick", x, bottom + 18, f"{tick:,.{self.x.places}f}", "middle"),
                ],
            )

        if self.x.log:
            ticks = "".join(
                f"M{coord(self._px(value))} {bottom}v4" for value in self._minor_ticks()
            )
            parts.append(f'<path class="axis" d="{ticks}"/>')

        parts.extend(
            [
                f'<path class="axis" d="M{left} {bottom}H{right}"/>',
                text_element("axis-name", (left + right) / 2, HEIGHT - 12, self.x.name, "middle"),
                (
                    f'<text class="axis-name" transform="translate(16 {coord((top + bottom) / 2)}) '
                    f'rotate(-90)" text-anchor="middle">{escape(self.y.name)}</text>'
                ),
            ],
        )

        return parts

    def _minor_ticks(self) -> list[float]:
        decades = range(math.floor(math.log10(self.x.low)), math.ceil(math.log10(self.x.high)))

        return [
            m * 10**k
            for k in decades
            for m in range(2, 10)
            if self.x.low <= m * 10**k <= self.x.high
        ]

    def _legend(self) -> list[str]:
        parts = []
        x = MARGIN_LEFT
        mid = LEGEND_Y - 4

        for item in self.series:
            dash = " dashed" if item.dash == "dashed" else ""
            parts.extend(
                [
                    f'<path class="line s{item.slot}{dash}" d="M{x} {mid}H{x + LEGEND_SWATCH}"/>',
                    shape(item.marker, f"dot s{item.slot}", x + LEGEND_SWATCH / 2, mid),
                    text_element("legend", x + LEGEND_SWATCH + 8, LEGEND_Y, item.name),
                ],
            )
            x += _legend_width(item.name)

        parts.extend(
            [
                f'<rect class="key" x="{x}" y="{mid - 6}" width="{LEGEND_SWATCH}" height="12"/>',
                text_element("legend", x + LEGEND_SWATCH + 8, LEGEND_Y, self.interval_name),
            ],
        )

        return parts

    def _px(self, value: float) -> float:
        return MARGIN_LEFT + unit(self.x, value) * (WIDTH - MARGIN_LEFT - MARGIN_RIGHT)

    def _py(self, value: float) -> float:
        return HEIGHT - MARGIN_BOTTOM - unit(self.y, value) * (HEIGHT - MARGIN_TOP - MARGIN_BOTTOM)


def unit(axis: Axis, value: float) -> float:
    """Return where `value` sits along `axis`, from 0 at its low end to 1 at its high end."""

    if axis.log:
        low, high, value = math.log10(axis.low), math.log10(axis.high), math.log10(value)
    else:
        low, high = axis.low, axis.high

    return (value - low) / (high - low)


def coord(value: float) -> str:
    """Return a coordinate written to two decimals."""

    return f"{value:.2f}"


def path_data(points: Sequence[Point], first: str = "M") -> str:
    """Return SVG path data through `points`, opened with the command `first`."""

    return first + "L".join(f"{coord(x)} {coord(y)}" for x, y in points)


def shape(
    marker: Marker,
    classes: str,
    x: float,
    y: float,
    radius: float = MARKER_RADIUS,
    data: str = "",
    tip: str = "",
) -> str:
    """Return a marker of the given shape centred on `(x, y)`, with its data attributes and tooltip."""

    if marker == "circle":
        tag, geometry = "circle", f'cx="{coord(x)}" cy="{coord(y)}" r="{radius:g}"'
    elif marker == "square":
        tag = "rect"
        geometry = (
            f'x="{coord(x - radius)}" y="{coord(y - radius)}" '
            f'width="{2 * radius:g}" height="{2 * radius:g}"'
        )
    else:
        tag = "polygon"
        corners = [(x, y - radius), (x + radius, y), (x, y + radius), (x - radius, y)]
        geometry = f'points="{" ".join(f"{coord(cx)},{coord(cy)}" for cx, cy in corners)}"'

    opening = f'<{tag} class="{classes}" {geometry}' + (f" {data}" if data else "")

    if tip:
        return f"{opening}><title>{escape(tip)}</title></{tag}>"

    return f"{opening}/>"


def text_element(classes: str, x: float, y: float, text: str, anchor: str = "start") -> str:
    """Return an SVG text element at `(x, y)`, its text escaped."""

    return f'<text class="{classes}" x="{coord(x)}" y="{coord(y)}" text-anchor="{anchor}">{escape(text)}</text>'


def _legend_width(name: str) -> int:
    return LEGEND_SWATCH + 8 + LEGEND_CHARACTER * len(name) + LEGEND_GAP


def stylesheet() -> str:
    """Return the charts' CSS: light and dark colours as custom properties, and the shared styles."""

    def block(colours: dict[str, str]) -> str:
        return "".join(f"--{name}:{value};" for name, value in colours.items())

    return "\n".join(
        [
            f".chart{{{block(LIGHT)}}}",
            (
                "@media (prefers-color-scheme:dark){"
                f':root:where(:not([data-theme="light"])) .chart{{{block(DARK)}}}}}'
            ),
            f':root[data-theme="dark"] .chart{{{block(DARK)}}}',
            ".surface{fill:var(--surface)}",
            ".chart text{font:12px system-ui,sans-serif;fill:var(--ink)}",
            ".tick,.legend{fill:var(--ink-2)}",
            ".direct{font-weight:600}",
            ".grid{stroke:var(--grid);stroke-width:1;fill:none}",
            ".axis{stroke:var(--ink-2);stroke-width:1;fill:none}",
            ".s1{--c:var(--s1)}.s2{--c:var(--s2)}.s3{--c:var(--s3)}",
            ".band{fill:var(--c);fill-opacity:.16;stroke:none}",
            ".key{fill:var(--ink-2);fill-opacity:.25}",
            ".edge{fill:none;stroke:var(--c);stroke-opacity:.55;stroke-width:1}",
            ".line{fill:none;stroke:var(--c);stroke-width:2}",
            ".dashed{stroke-dasharray:6 4}",
            ".whisker{fill:none;stroke:var(--c);stroke-width:1.5}",
            ".dot{fill:var(--c);stroke:var(--surface);stroke-width:2}",
            ".plot{max-width:100%;height:auto}",
        ],
    )
