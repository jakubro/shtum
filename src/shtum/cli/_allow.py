"""The allow file: which items a run accepts, read from `.shtum-allow` or the file named."""

from __future__ import annotations

import fnmatch
import stat
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from ._item import Item
from ._paths import decoded, path_mode


ALLOW_FILE = ".shtum-allow"


def allow_entries(path: Path | None, beside: Path | None = None) -> list[tuple[str, str | None]]:
    """Read the allow file at `path`, or any `.shtum-allow` in `beside` or here, as entries."""

    if path is None:
        path = Path(ALLOW_FILE) if beside is None else beside / ALLOW_FILE

        if not stat.S_ISREG(path_mode(path)):
            return []

    entries = []

    for line in path.read_text(encoding="utf-8-sig").splitlines():
        entry = line.strip()

        if entry and not entry.startswith("#"):
            glob, separator, field = entry.rpartition(":") if ":" in entry else (entry, "", "")
            entries.append((glob, field if separator else None))

    return entries


def accepted(item: Item, allowed: Sequence[tuple[str, str | None]]) -> Item:
    """Return `item`, marked accepted when an allow entry matches it."""

    for glob, field in allowed:
        if fnmatch.fnmatchcase(decoded(item.path), glob) and (
            field is None or (item.field is not None and fnmatch.fnmatchcase(item.field, field))
        ):
            return replace(item, accepted=True)

    return item
