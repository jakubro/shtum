"""Markdown tables and numbers for the generated regions of the pages."""

from __future__ import annotations

from collections.abc import Iterable, Sequence


def table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> str:
    """Return a GFM table: the header, its rule and one line per row."""

    lines = [header, ["---"] * len(header), *rows]

    return "\n".join(
        "|" + "|".join(f" {cell} " if cell != "---" else "---" for cell in cells) + "|"
        for cells in lines
    )


def number(value: float) -> str:
    """Return `value` as the page shows it: ints whole, floats in at most six significant digits."""

    return str(value) if isinstance(value, int) else f"{value:g}"


def exact(value: float) -> str:
    """Return a number the page lists as the shortest text that reads back as the same value."""

    shown = number(value)

    return shown if isinstance(value, int) or repr(float(shown)) == repr(value) else repr(value)


def span(held: range) -> str:
    """Return a range as its first and last value, with its step when the step is not 1."""

    if not held:
        return repr(held)

    step = "" if held.step == 1 else f", step {held.step}"

    return f"{held[0]} to {held[-1]}{step}"


def code(names: Iterable[str]) -> str:
    """Return `names` as code spans separated by commas."""

    return ", ".join(f"`{name}`" for name in names)


def figure(title: str, chart: str, summary: str, body: str) -> str:
    """Return the chart's image, then `body` folded under `summary`."""

    return "\n".join(
        [
            f"![{title}]({chart})",
            "",
            "<details>",
            f"<summary>{summary}</summary>",
            "",
            body,
            "",
            "</details>",
        ],
    )
