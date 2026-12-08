"""IP and MAC addresses: the shapes the standard library and a separator rule accept."""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Iterator

from ._name import NAME
from ._text import (
    MAC_RE,
    alnum_at,
    char_classes,
    ends_cleanly,
    gate_lines,
    gated,
    hex_classes,
    isolated,
)
from .._tiers import STRUCTURAL
from ...types import Finding


__all__ = ["FINDERS"]

_IPV4_RE = re.compile(r"\d{1,3}(?:\.\d{1,3}){3}")
_IPV6_RE = re.compile(r"(?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f.]*")
_IPV4_GATE = re.compile(rb"0\.0{1,3}\.0{1,3}\.0")
_IPV6_GATE = re.compile(rb":h{0,4}:")
_MAC_GATE = re.compile(rb"hh(?::hh:hh:hh:hh:hh|hh\.hhhh\.hhhh)")


def _ipv4s(text: str) -> Iterator[Finding]:
    for match in gated(_IPV4_RE, text, gate_lines(text, char_classes(text), _IPV4_GATE)):
        start, end = match.span()

        if isolated(text, start, end, ".") and _parses(ipaddress.IPv4Address, match.group()):
            yield Finding("ip_address", start, end, STRUCTURAL, NAME)


def _ipv6s(text: str) -> Iterator[Finding]:
    if text.count(":") < 2:
        return

    for match in gated(_IPV6_RE, text, gate_lines(text, hex_classes(text), _IPV6_GATE)):
        start, candidate = match.start(), match.group()

        # A run after a label, as in `addr:fe80::1`, holds the address after the label's colon.
        if alnum_at(text, start - 1):
            if not candidate.startswith(":"):
                continue

            candidate = candidate[1:]
            start += 1

        stripped = candidate.rstrip(".")
        stripped = (
            stripped[:-1] if stripped.endswith(":") and not stripped.endswith("::") else stripped
        )
        end = start + len(stripped)

        if (
            stripped.count(":") >= 2
            and stripped.strip(":")
            and ends_cleanly(text, end, ":")
            and _parses(ipaddress.IPv6Address, stripped)
        ):
            yield Finding("ip_address", start, end, STRUCTURAL, NAME)


def _macs(text: str) -> Iterator[Finding]:
    for match in gated(MAC_RE, text, gate_lines(text, hex_classes(text), _MAC_GATE)):
        start, end = match.span()
        hexdigits = re.sub(r"[:.-]", "", match.group()).upper()
        separators = set(re.findall(r"[:.-]", match.group()))

        if (
            len(separators) == 1
            and isolated(text, start, end, ":-.")
            and hexdigits not in {"0" * 12, "F" * 12}
        ):
            yield Finding("mac_address", start, end, STRUCTURAL, NAME)


def _parses(kind: type[ipaddress.IPv4Address | ipaddress.IPv6Address], text: str) -> bool:
    try:
        kind(text)
    except ValueError:
        return False

    return True


FINDERS = (
    (_ipv4s, r"\p{Nd}{1,3}(?:\.\p{Nd}{1,3}){3}"),
    (_ipv6s, r":[0-9A-Fa-f]{0,4}:"),
    (_macs, MAC_RE.pattern),
)
