"""Email addresses: a local part, an at sign and a domain, found around each at sign."""

from __future__ import annotations

import re
import sys
import unicodedata
from collections.abc import Iterator
from functools import cache

from ._name import NAME
from ._text import alnum_at
from .._ssh import KEY_TYPES
from .._tiers import STRUCTURAL
from ...types import Finding


__all__ = ["FINDERS"]

_LOCAL_PART_WIDTH = 64
_LOCAL_START_RE = re.compile(r"[^\W_]")
_AT_RE = re.compile("@")
_USERINFO_RE = re.compile(r"://[^\s/?#@\"'<>,;()\[\]{}\\]*$")
_USERINFO_WIDTH = 256
_BMP = 0x10000


def _emails(text: str) -> Iterator[Finding]:
    if "@" not in text:
        return

    local_char, local_part, email = _email_patterns(
        not text.isascii() and max(text) > "\uffff",
    )

    for at in _AT_RE.finditer(text):
        local = local_part.search(text, max(0, at.start() - _LOCAL_PART_WIDTH), at.start())

        if local is None:
            continue

        before = text[local.start() - 1 : local.start()]
        userinfo = _USERINFO_RE.search(text, max(0, local.start() - _USERINFO_WIDTH), local.start())

        if local_char.fullmatch(before) or userinfo:
            continue

        start = _LOCAL_START_RE.search(text, local.start(), at.start())

        if start is None:
            continue

        match = email.match(text, start.start())

        if match and not alnum_at(text, match.end()) and not _names_key_type(match.group()):
            yield Finding("email_address", start.start(), match.end(), STRUCTURAL, NAME)


@cache
def _email_patterns(astral: bool) -> tuple[re.Pattern[str], re.Pattern[str], re.Pattern[str]]:
    # `re` lacks \p{M}; astral marks slow every failed class test, so only astral text has them.
    spans: list[list[int]] = []

    for code in range(sys.maxunicode + 1 if astral else _BMP):
        if unicodedata.category(chr(code))[0] != "M":
            continue

        if spans and spans[-1][1] == code - 1:
            spans[-1][1] = code
        else:
            spans.append([code, code])

    marks = "".join(f"{re.escape(chr(low))}-{re.escape(chr(high))}" for low, high in spans)
    char = rf"[\w{marks}!#$%'*+^`{{|}}~-]"
    label = rf"[^\W_](?:[\w{marks}-]*(?:[^\W_]|[{marks}]))?"
    top = rf"[^\W\d_](?:[^\W\d_]|[{marks}])+|xn--[A-Za-z0-9-]+"

    return (
        re.compile(char),
        re.compile(rf"{char}+(?:\.{char}+)*$"),
        re.compile(rf"{char}+(?:\.{char}+)*@(?:{label}\.)+(?:{top})"),
    )


def _names_key_type(address: str) -> bool:
    return any(
        address.endswith(name) and not address[: -len(name)][-1:].isalnum() for name in KEY_TYPES
    )


FINDERS = ((_emails, "@"),)
