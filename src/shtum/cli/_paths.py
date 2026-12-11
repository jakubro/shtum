"""How a path is named and examined: its display form, its mode, whether it is a regular file."""

from __future__ import annotations

import errno
import os
import stat
from pathlib import Path


# Errors that mean a path is absent; any other is reported, which Path.is_file on 3.14 stops doing.
_ABSENT = frozenset({errno.ENOENT, errno.ENOTDIR, errno.EBADF, errno.ELOOP})
_ABSENT_ON_WINDOWS = frozenset({21, 123, 1921})


def shown(path: Path) -> str:
    """Return `path` as the report names it."""

    return decoded(relative(path))


def relative(path: Path) -> str:
    """Return `path` relative to the working folder where it lies under it, else as given."""

    here = Path.cwd()

    try:
        return Path(os.path.normpath(path.absolute())).relative_to(here).as_posix()
    except ValueError:
        try:
            return (Path(os.path.realpath(path.parent)) / path.name).relative_to(here).as_posix()
        except ValueError:
            return path.as_posix()


def nearby(path: Path) -> str:
    """Return `path` relative to the working folder, `../` included, else as given."""

    try:
        return decoded(Path(os.path.relpath(path)).as_posix())
    except ValueError:
        return decoded(path.as_posix())


def decoded(name: str) -> str:
    """Return a file name as text, a byte that is not UTF-8 replaced."""

    return os.fsencode(name).decode("utf-8", "replace")


def path_mode(path: Path) -> int:
    """Return the mode of `path`, 0 where it is absent; any other error raises."""

    try:
        return path.stat().st_mode
    except OSError as error:
        if error.errno in _ABSENT or getattr(error, "winerror", None) in _ABSENT_ON_WINDOWS:
            return 0

        raise
    except ValueError:
        return 0


def regular_file(path: Path) -> bool:
    """Return whether `path` is a regular file; one that cannot be examined counts as one."""

    try:
        return stat.S_ISREG(path_mode(path))
    except OSError:
        return True
