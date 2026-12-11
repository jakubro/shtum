"""A figure: a canvas holding plots, free text and a legend, written out as one SVG file.

It draws with the palette, axes and shapes of `chart.py` and carries its plotted values the same
way: each mark holds them as `data-*` attributes and a `<title>` tooltip, and the same data gives
the same bytes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from html import escape
from typing import Literal

from .chart import (
    HEIGHT,
    LEGEND_CHARACTER,
    LEGEND_GAP,
    LEGEND_SWATCH,
    LEGEND_Y,
    WIDTH,
    Series,
    coord,
    shape,
    stylesheet,
    text_element,
)
from .plot import STYLE, Plot


Form = Literal["line", "dot", "bar", "rule", "guide"]


@dataclass(frozen=True)
class Key:
    """One legend entry: a label beside a line-with-marker, marker, bar, rule or guide swatch."""

    label: str
    form: Form
    series: Series | None = None
    hollow: bool = False


class Figure:
    """A canvas holding plots, free text and a legend, written out by `svg`."""

    def __init__(
        self,
        title: str,
        description: str,
        height: int = HEIGHT,
        width: int = WIDTH,
        style: str = "",
    ) -> None:
        self.title = title
        self.description = description
        self.height = height
        self.width = width
        self._style = style
        self._plots: list[Plot] = []
        self._texts: list[str] = []
        self._keys: list[str] = []

    def plot(self, plot: Plot) -> Plot:
        """Add `plot` to the figure and return it."""

        self._plots.append(plot)

        return plot

    def text(
        self,
        x: float,
        y: float,
        text: str,
        classes: str = "tick",
        anchor: str = "start",
        tip: str = "",
    ) -> None:
        """Write `text` at a pixel position, with a tooltip where `tip` is given."""

        element = text_element(classes, x, y, text, anchor)

        if tip:
            element = element.replace("</text>", f"<title>{escape(tip)}</title></text>")

        self._texts.append(element)

    def leader(self, start: tuple[float, float], end: tuple[float, float]) -> None:
        """Draw a thin line from `start` to `end`, in pixels, joining a label to its mark."""

        self._texts.append(
            f'<path class="leader" d="M{coord(start[0])} {coord(start[1])}L{coord(end[0])} {coord(end[1])}"/>',
        )

    def y_name(self, x: float, y: float, text: str) -> None:
        """Write a rotated axis name centred on `(x, y)`."""

        self._texts.append(
            f'<text class="axis-name" transform="translate({coord(x)} {coord(y)}) rotate(-90)" '
            f'text-anchor="middle">{escape(text)}</text>',
        )

    def legend(self, keys: Sequence[Key], left: float, y: float = LEGEND_Y) -> None:
        """Lay the legend out in a row from `left`, one swatch and label per key."""

        x = left
        mid = y - 4

        for key in keys:
            series = key.series
            slot = series.slot if series else 0
            dash = " dashed" if series and series.dash == "dashed" else ""
            marker = series.marker if series else "circle"

            swatch = f"M{coord(x)} {coord(mid)}H{coord(x + LEGEND_SWATCH)}"

            if key.form == "line":
                self._keys.append(f'<path class="line s{slot}{dash}" d="{swatch}"/>')

            if key.form in ("line", "dot"):
                classes = f"dot s{slot}" + (" hollow" if key.hollow else "")
                self._keys.append(shape(marker, classes, x + LEGEND_SWATCH / 2, mid))
            elif key.form == "bar":
                self._keys.append(
                    f'<rect class="bar s{slot}" x="{coord(x)}" y="{coord(mid - 6)}" '
                    f'width="{LEGEND_SWATCH}" height="12"/>',
                )
            elif key.form == "rule":
                self._keys.append(f'<path class="rule" d="{swatch}"/>')
            elif key.form == "guide":
                self._keys.append(f'<path class="guide" d="{swatch}"/>')

            self._keys.append(text_element("legend", x + LEGEND_SWATCH + 8, y, key.label))
            x += LEGEND_SWATCH + 8 + LEGEND_CHARACTER * len(key.label) + LEGEND_GAP

    def svg(self) -> str:
        """Return the figure as the text of an SVG file."""

        parts = [
            (
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" '
                f'width="{self.width}" height="{self.height}" class="plot" role="img">'
            ),
            f"<title>{escape(self.title)}</title>",
            f"<desc>{escape(self.description)}</desc>",
            f"<style>{stylesheet()}\n{STYLE}{self._style}</style>",
            '<g class="chart">',
            f'<rect class="surface" width="{self.width}" height="{self.height}"/>',
            *(part for plot in self._plots for part in plot.parts()),
            *self._texts,
            *self._keys,
            "</g>",
            "</svg>",
        ]

        return "\n".join(parts) + "\n"
