"""The progress of a run on stderr: files scanned of all, drawn only on a terminal."""

from __future__ import annotations

import time
from collections.abc import Callable, Generator
from contextlib import contextmanager

from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeElapsedColumn


_REDRAW_SECONDS = 0.1


@contextmanager
def progress(total: int, quiet: bool) -> Generator[Callable[[], None]]:
    """Draw files scanned of `total` on a terminal's stderr unless `quiet`; yield the counter."""

    console = Console(stderr=True)

    if quiet or not console.is_terminal:
        yield _ignore

        return

    # auto_refresh starts a thread, and forking the file readers beside it warns on Python 3.14.
    bar = Progress(
        TextColumn("scanning"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        console=console,
        auto_refresh=False,
        transient=True,
        redirect_stdout=False,
        redirect_stderr=False,
    )
    task = bar.add_task("", total=total)
    drawn = 0.0

    def advance() -> None:
        nonlocal drawn

        bar.advance(task)

        if (now := time.monotonic()) - drawn >= _REDRAW_SECONDS:
            bar.refresh()
            drawn = now

    with bar:
        yield advance


def _ignore() -> None:
    return None
