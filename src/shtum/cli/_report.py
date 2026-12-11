"""The text report: its table and summary line, plain text piped and a Rich table on a terminal."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import TextIO

from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from ._item import Item, in_values, status
from ._paths import decoded


_STYLES = {"counted": "bold red", "accepted": "green", "reported": "dim"}


def write(stream: TextIO, text: str) -> None:
    """Write `text` to `stream`, escaping each character its encoding cannot hold."""

    encoding = stream.encoding or "utf-8"
    stream.write(text.encode(encoding, "backslashreplace").decode(encoding))


def report(
    items: Sequence[Item],
    scanned: int,
    skipped: int,
    threshold: float,
    footnotes: Sequence[str] = (),
) -> str:
    """Return the text report: a Rich table where stdout is a terminal, else fixed-width columns.

    Each of `footnotes` is added to the one summary line, after a semicolon.
    """

    told = _summary(items, scanned, skipped, threshold, footnotes)
    console = Console()

    if console.is_terminal:
        return _rendered(items, told, console)

    return _table(items) + told


def _table(items: Sequence[Item]) -> str:
    header = ("LOCATION", "ENTITY", "SCORE", "EXCERPT", "STATUS")
    rows = [
        (
            _location(item),
            item.entity,
            f"{item.score:.2f}",
            _excerpt(item),
            status(item),
        )
        for item in items
    ]

    if not rows:
        return ""

    widths = [max(len(row[index]) for row in (header, *rows)) for index in range(len(header))]

    return "".join(
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        + "\n"
        for row in (header, *rows)
    )


def _summary(
    items: Sequence[Item],
    scanned: int,
    skipped: int,
    threshold: float,
    footnotes: Sequence[str],
) -> str:
    counts = Counter(status(item) for item in items)
    counted, accepted = counts["counted"], counts["accepted"]
    told = f"{counted} counted and {accepted} accepted"

    if reported := counts["reported"]:
        told = f"{counted} counted, {accepted} accepted and {reported} reported"

    told += f" at or above {threshold}; {scanned} files scanned, {skipped} skipped as binary"

    return "".join([told, *(f"; {note}" for note in footnotes), "\n"])


def _rendered(items: Sequence[Item], told: str, console: Console) -> str:
    grid = Table(box=box.SIMPLE_HEAD, show_edge=False, header_style="bold")
    grid.add_column("LOCATION", overflow="fold")
    grid.add_column("ENTITY")
    grid.add_column("SCORE", justify="right")
    grid.add_column("EXCERPT", overflow="fold")
    grid.add_column("STATUS")

    for item in items:
        state = status(item)
        grid.add_row(
            Text(_location(item)),
            Text(item.entity),
            Text(f"{item.score:.2f}"),
            Text(_excerpt(item)),
            Text(state, style=_STYLES[state]),
        )

    with console.capture() as captured:
        if items:
            console.print(grid)

        console.print(Text(told.rstrip("\n")))

    return captured.get()


def _excerpt(item: Item) -> str:
    return item.excerpt or (in_values(item.values) if item.values else "-")


def _location(item: Item) -> str:
    if item.field is not None:
        return f"{decoded(item.path)}:{item.field}"

    return f"{decoded(item.path)}:{item.line}:{item.column}"
