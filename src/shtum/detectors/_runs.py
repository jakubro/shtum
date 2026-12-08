"""Runs of ASCII characters in text, found on a byte copy a scan skips through quickly."""

from __future__ import annotations

import re
from collections.abc import Iterator
from functools import cache


__all__ = ["runs"]

_MEMBER = 1


def runs(text: str, members: str, length: int) -> Iterator[int]:
    """Yield where each run of `length` or more of the ASCII `members` begins, the runs maximal."""

    marked = text.encode("latin-1", "replace").translate(_table(members))

    for run in _run_pattern(length).finditer(marked):
        yield run.start()


@cache
def _table(members: str) -> bytes:
    return bytes(_MEMBER if chr(code) in members else 0 for code in range(256))


@cache
def _run_pattern(length: int) -> re.Pattern[bytes]:
    member = re.escape(bytes([_MEMBER]))

    return re.compile(member * length + member + b"*")
