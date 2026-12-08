"""Text helpers the formats finders share: character-class gates, line spans, clean edges."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from functools import lru_cache


__all__ = [
    "MAC_RE",
    "alnum_at",
    "char_classes",
    "digit_at",
    "ends_cleanly",
    "gate_lines",
    "gated",
    "hex_classes",
    "isolated",
    "split_numbers",
]

MAC_RE = re.compile(
    r"[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}|[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}\.[0-9A-Fa-f]{4}",
)
_SEPARATORS = " -"

# Gate classes: digit `0`, A-Z `A`, hex `h`; past ASCII, `?` is any character past U+00FF, a digit.
# A gate matches every line holding what its finder reports, and no finder's pattern spans lines.
_CLASSES = bytes.maketrans(b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ", b"0" * 10 + b"A" * 26)
_WIDE_CLASSES = bytes.maketrans(b"0123456789?ABCDEFGHIJKLMNOPQRSTUVWXYZ", b"0" * 11 + b"A" * 26)
_HEX_CLASSES = bytes.maketrans(b"0123456789ABCDEFabcdef-", b"h" * 22 + b":")
_LINES_APART = 256


def split_numbers(run: re.Match[str], body: int) -> Iterator[tuple[int, str]]:
    """Yield each number a run of digits and separators holds, with where it starts."""

    # A number keeps the first separator after `body`, where a bracketed area code ends.
    # Any other separator starts a new number.
    text, offset = run.group(), run.start()
    start, separator = 0, ""

    for index in range(body, len(text)):
        if text[index] not in _SEPARATORS:
            continue

        if not separator:
            separator = text[index]
        elif text[index] != separator:
            yield offset + start, text[start:index]

            start, separator = index + 1, ""

    yield offset + start, text[start:]


def isolated(text: str, start: int, end: int, joiners: str) -> bool:
    """Whether no letter or digit touches `text[start:end]`, nor one across a joiner."""

    return _starts_cleanly(text, start, joiners) and ends_cleanly(text, end, joiners)


def ends_cleanly(text: str, end: int, joiners: str) -> bool:
    """Whether no letter or digit follows `end`, nor one across a joiner."""

    joined = alnum_at(text, end + 1) and text[end] in joiners

    return not (alnum_at(text, end) or joined)


def alnum_at(text: str, index: int) -> bool:
    """Whether `index` is in `text` and holds a letter or digit."""

    return 0 <= index < len(text) and text[index].isalnum()


def digit_at(text: str, index: int) -> bool:
    """Whether `index` is in `text` and holds a digit."""

    return 0 <= index < len(text) and text[index].isdigit()


def gated(
    pattern: re.Pattern[str],
    text: str,
    lines: Sequence[tuple[int, int]],
) -> Iterator[re.Match[str]]:
    """Yield the matches of `pattern` inside each of the `lines` spans of `text`."""

    for start, end in lines:
        yield from pattern.finditer(text, start, end)


def gate_lines(text: str, classes: bytes, *gates: re.Pattern[bytes]) -> list[tuple[int, int]]:
    """Return the line spans of `text` whose `classes` hold a gate, near ones merged."""

    lines: list[tuple[int, int]] = []

    for gate in gates:
        position = 0

        while hit := gate.search(classes, position):
            start = text.rfind("\n", 0, hit.start()) + 1
            end = text.find("\n", hit.end())
            end = len(text) if end < 0 else end
            lines.append((start, end))
            position = end + 1

    merged: list[tuple[int, int]] = []

    for start, end in sorted(lines) if len(gates) > 1 else lines:
        if merged and start - merged[-1][1] <= _LINES_APART:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))

    return merged


@lru_cache(maxsize=1)
def char_classes(text: str) -> bytes:
    """Return `text` as bytes in which every digit reads `0` and every capital `A`."""

    if text.isascii():
        return text.encode("ascii").translate(_CLASSES)

    return text.encode("latin-1", "replace").translate(_WIDE_CLASSES)


@lru_cache(maxsize=1)
def hex_classes(text: str) -> bytes:
    """Return `text` as bytes in which every hex digit reads `h` and a hyphen `:`."""

    return text.encode("latin-1", "replace").translate(_HEX_CLASSES)


def _starts_cleanly(text: str, start: int, joiners: str) -> bool:
    joined = alnum_at(text, start - 2) and text[start - 1] in joiners

    return not (alnum_at(text, start - 1) or joined)
