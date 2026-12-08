"""The checks a pack file's tables pass, each refusing with a message naming the file and key."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import TypeVar


__all__ = ["UNSUPPORTED_RE", "as_type", "need", "require", "word_lists"]

UNSUPPORTED_RE = re.compile(r"\(\?(?:=|!|<=|<!|P=|\()|\\[1-9]")
_T = TypeVar("_T")


def require(
    where: str,
    data: Mapping[str, object],
    allowed: frozenset[str],
    required: frozenset[str],
) -> None:
    """Raise `ValueError` for a key of `data` outside `allowed` or a `required` one it lacks."""

    if unknown := sorted(set(data) - allowed):
        message = f"{where}: unknown key {unknown[0]!r}; expected some of {sorted(allowed)}"

        raise ValueError(message)

    if missing := sorted(required - set(data)):
        message = f"{where}: missing key {missing[0]!r}"

        raise ValueError(message)


def as_type(where: str, value: object, kind: type[_T], requirement: str) -> _T:
    """Return `value` when it is a `kind`, else raise `ValueError` stating `requirement`."""

    if isinstance(value, kind):
        return value

    message = f"{where}: {requirement}"

    raise ValueError(message)


def need(where: str, key: str, condition: object, requirement: str) -> None:
    """Raise `ValueError` naming `key` and what it must be unless `condition` holds."""

    if not condition:
        message = f"{where}: `{key}` must be {requirement}"

        raise ValueError(message)


def word_lists(source: str, key: str, item: object) -> dict[str, list[str]]:
    """Return the table `item` of lists of non-empty strings, refusing any other shape."""

    value = as_type(source, item, dict, f"`{key}` must be a table")

    for name, words in value.items():
        valid = isinstance(words, list) and all(isinstance(w, str) and w for w in words)
        need(f"{source}: {key}", name, valid, "a list of non-empty strings")

    return value
