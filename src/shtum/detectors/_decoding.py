"""Encoded runs in text - base64, percent-encoding and hex - and the text each decodes to."""

from __future__ import annotations

import base64
import binascii
import re
import string
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import unquote_to_bytes

from ._runs import runs


__all__ = ["DEPTH", "Encoded", "encoded"]

DEPTH = 5

_BASE64_RE = re.compile(r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{12,}={0,2}(?![A-Za-z0-9+/=_-])")
_BASE64_CHARS = string.ascii_letters + string.digits + "+/_-"
_BASE64_RUN = 12
_RUN_ENDS = frozenset("\"'<>`")
_HEX_RE = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}){8,}(?![0-9A-Fa-f])")
_HEX_RUN = 16
_PERCENT_ESCAPE_RE = re.compile(r"%[0-9A-Fa-f]{2}")
_PRINTABLE = 0.95
_MIN_DECODED = 6
_REMEMBERED = 1 << 14


@dataclass(frozen=True)
class Encoded:
    """A run of `text[start:end]` in `encoding` and the text it decodes to.

    `offsets` maps each position of `decoded` to the position in the run it came from, for an
    encoding that keeps the order of what it encodes; empty when only the whole run can be named.
    """

    encoding: str
    start: int
    end: int
    decoded: str
    offsets: tuple[int, ...] = ()


def encoded(text: str) -> Iterator[Encoded]:
    """Each run of `text` decoding to readable text: base64 (standard or URL-safe), percent, hex."""

    for start in runs(text, _BASE64_CHARS, _BASE64_RUN):
        match = _BASE64_RE.match(text, start)

        if match and (decoded := _base64(match.group())) is not None:
            yield Encoded("base64", match.start(), match.end(), decoded)

    for start, end in _percent_runs(text):
        if (found := _percent(text[start:end])) is not None:
            decoded, offsets = found
            yield Encoded("percent", start, end, decoded, offsets)

    for start in runs(text, string.hexdigits, _HEX_RUN):
        match = _HEX_RE.match(text, start)

        if match and (decoded := _readable(bytes.fromhex(match.group()))) is not None:
            yield Encoded("hex", match.start(), match.end(), decoded)


def _percent_runs(text: str) -> Iterator[tuple[int, int]]:
    reached = 0

    for escape in _PERCENT_ESCAPE_RE.finditer(text):
        if escape.start() < reached:
            continue

        start, end = escape.start(), escape.end()

        while start > reached and not _ends_run(text[start - 1]):
            start -= 1

        while end < len(text) and not _ends_run(text[end]):
            end += 1

        reached = end

        yield start, end


def _ends_run(char: str) -> bool:
    return char.isspace() or char in _RUN_ENDS


@lru_cache(maxsize=_REMEMBERED)
def _base64(run: str) -> str | None:
    body = run.rstrip("=")
    standard, urlsafe = set("+/") & set(body), set("-_") & set(body)

    if standard and urlsafe:
        return None

    padded = body + "=" * (-len(body) % 4)

    try:
        data = (
            base64.urlsafe_b64decode(padded) if urlsafe else base64.b64decode(padded, validate=True)
        )
    except (binascii.Error, ValueError):
        return None

    return _readable(data)


def _percent(run: str) -> tuple[str, tuple[int, ...]] | None:
    data = bytearray()
    sources: list[int] = []
    position = 0

    for escape in (*_PERCENT_ESCAPE_RE.finditer(run), None):
        stop = len(run) if escape is None else escape.start()

        for index in range(position, stop):
            encoded = run[index].encode()
            data += encoded
            sources += [index] * len(encoded)

        if escape is not None:
            data += unquote_to_bytes(escape.group())
            sources.append(escape.start())
            position = escape.end()

    try:
        decoded = bytes(data).decode("utf-8")
    except UnicodeDecodeError:
        return None

    if decoded == run:
        return None

    offsets, byte = [], 0

    for char in decoded:
        offsets.append(sources[byte])
        byte += len(char.encode())

    return decoded, (*offsets, len(run))


def _readable(data: bytes) -> str | None:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None

    printable = sum(char.isprintable() or char in "\n\r\t" for char in text)

    return text if len(text) >= _MIN_DECODED and printable >= _PRINTABLE * len(text) else None
