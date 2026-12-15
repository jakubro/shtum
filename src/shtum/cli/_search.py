"""Find the nearest file of a name above the paths a run scans; refuse when they reach several."""

from __future__ import annotations

import os
import stat
from collections.abc import Sequence
from pathlib import Path

from ._files import Target
from ._paths import nearby, path_mode, shown


__all__ = ["nearest", "only"]


def nearest(name: str, start: Path) -> Path | None:
    """Return the file `name` in `start` or the nearest folder above it, else None."""

    for folder in (start, *start.parents):
        if stat.S_ISREG(path_mode(folder / name)):
            return folder / name

    return None


def only(name: str, targets: Sequence[Target], what: str, ways: str) -> Path | None:
    """Return the one file `name` that every target reaches, None when none reaches one.

    A target reaches the nearest `name` found walking up from where it points, links followed: a
    folder from itself, a file from its folder. Raises `ValueError` naming each file and the targets
    reaching it when they do not all reach the same one, `what` being how the message calls it and
    `ways` the ways out.
    """

    reached: dict[Path | None, tuple[Path | None, list[Target]]] = {}

    for target in targets:
        start = Path(os.path.realpath(target.path))
        found = nearest(name, start if target.folder else start.parent)
        key = None if found is None else Path(os.path.realpath(found))
        reached.setdefault(key, (found, []))[1].append(target)

    if len(reached) > 1:
        lines = [f"the paths reach different {what}s; {ways}"]
        lines += [
            f"  {'no ' + what if found is None else nearby(found)}: "
            + ", ".join(shown(target.path) for target in group)
            for found, group in reached.values()
        ]

        raise ValueError("\n".join(lines))

    return next(iter(reached.values()), (None, []))[0]
