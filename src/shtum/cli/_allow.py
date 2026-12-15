"""The allow file: which items a run accepts, and the folder its globs are relative to."""

from __future__ import annotations

import fnmatch
import os
import stat
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import NamedTuple

from ._files import Target
from ._item import Item
from ._paths import decoded, path_mode, relative
from ._search import only
from ..scanner._config import Config


ALLOW_FILE = ".shtum-allow"

_WAYS = "pass --allow FILE, or run shtum once for each allow file"

Rebase = tuple[str, str] | None


class Located(NamedTuple):
    """The allow file a run reads, None for none, and the folder its globs are relative to.

    The folder is None for the working folder.
    """

    file: Path | None
    base: Path | None


def locate(
    allow: Path | None,
    config: Config | None,
    no_config: bool,
    targets: Sequence[Target],
) -> Located:
    """Return the allow file of a run: the one named, else the config's, else `.shtum-allow`.

    `.shtum-allow` is looked for beside the config, in the working folder with `no_config`, and
    else above the targets. Raises `ValueError` when the targets reach different ones.
    """

    if allow is not None:
        return Located(allow, None)

    if config is not None:
        folder = config.source.parent

        return Located(config.allow or _present(folder / ALLOW_FILE), folder)

    if no_config:
        return Located(_present(Path(ALLOW_FILE)), None)

    found = only(ALLOW_FILE, targets, "allow file", _WAYS)

    return Located(found, None if found is None else Path(os.path.realpath(found)).parent)


def allow_entries(path: Path | None) -> list[tuple[str, str | None]]:
    """Read the allow file at `path` as entries, none for None."""

    if path is None:
        return []

    entries = []

    for line in path.read_text(encoding="utf-8-sig").splitlines():
        entry = line.strip()

        if entry and not entry.startswith("#"):
            glob, separator, field = entry.rpartition(":") if ":" in entry else (entry, "", "")
            entries.append((glob, field if separator else None))

    return entries


def rebase(file: Path, base: Path | None) -> Rebase:
    """Return how to rewrite the report path of an item of `file` so it is relative to `base`.

    None where the report path already is: `base` is None or the working folder.
    """

    if base is None or base == Path(os.path.realpath(Path.cwd())):
        return None

    where = os.path.join(os.path.realpath(file.parent), file.name)

    try:
        return relative(file), Path(os.path.relpath(where, base)).as_posix()
    except ValueError:
        return relative(file), Path(where).as_posix()


def accepted(
    item: Item,
    allowed: Sequence[tuple[str, str | None]],
    rebased: Rebase = None,
) -> Item:
    """Return `item`, marked accepted when an allow entry matches its path, `rebased` applied."""

    path = item.path if rebased is None else rebased[1] + item.path[len(rebased[0]) :]

    for glob, field in allowed:
        if fnmatch.fnmatchcase(decoded(path), glob) and (
            field is None or (item.field is not None and fnmatch.fnmatchcase(item.field, field))
        ):
            return replace(item, accepted=True)

    return item


def _present(path: Path) -> Path | None:
    return path if stat.S_ISREG(path_mode(path)) else None
