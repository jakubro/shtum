r"""The one way package code reads the data files shipped inside the package.

A path is a POSIX path relative to the package, and each `{}` in it takes the next field, which
names part of one entry: an empty field, a field holding `/` or `\`, a field that is `.` or `..`,
and a count of fields other than the count of `{}` raise `ValueError`.
"""

from __future__ import annotations

from importlib import resources
from importlib.resources.abc import Traversable


__all__ = ["names", "read_bytes", "read_text"]


def read_text(path: str, *fields: str) -> str:
    """Return the text of the file at `path` with `fields` in its `{}` places."""

    return _entry(path, fields).read_text(encoding="utf-8")


def read_bytes(path: str, *fields: str) -> bytes:
    """Return the bytes of the file at `path` with `fields` in its `{}` places."""

    return _entry(path, fields).read_bytes()


def names(folder: str, *fields: str) -> list[str]:
    """Return the names of the entries directly in `folder`, sorted."""

    return sorted(entry.name for entry in _entry(folder, fields).iterdir())


def _entry(path: str, fields: tuple[str, ...]) -> Traversable:
    pieces = path.split("{}")

    if len(pieces) != len(fields) + 1:
        raise ValueError(f"{path} takes {len(pieces) - 1} fields, not {len(fields)}")

    for field in fields:
        if not field or "/" in field or "\\" in field or field in {".", ".."}:
            raise ValueError(f"field {field!r} of {path} names more than part of one entry")

    filled = pieces[0] + "".join(
        field + piece for field, piece in zip(fields, pieces[1:], strict=True)
    )

    return resources.files("shtum").joinpath(*filled.split("/"))
