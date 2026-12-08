"""Street addresses and postcodes a language pack describes, and decimal coordinate pairs."""

from __future__ import annotations

import re
from collections.abc import Iterator

from ._name import NAME
from ._text import alnum_at, char_classes, gate_lines, gated, isolated
from .._syntax import line_local, required_pair
from .._tiers import PATTERN, STRUCTURAL
from ..packs._pack import Addresses
from ...types import Finding


__all__ = ["FINDERS", "addresses", "pattern_gate", "postcodes"]

_DECIMAL_PAIR_RE = re.compile(r"(-?\d{1,2}\.\d{3,}) ?, ?(-?\d{1,3}\.\d{3,})")
_HEMISPHERE_PAIR_RE = re.compile(
    r"(\d{1,2}\.\d{3,}) ?\xb0? ?[NS],? ?(\d{1,3}\.\d{3,}) ?\xb0? ?[EW]",
)
_LIST_AFTER_RE = re.compile(r" ?, ?-?\d")
_LIST_BEFORE_RE = re.compile(r"\d ?, ?$")
_LIST_BEFORE_WIDTH = len("9 , ")
_COORDINATE_GATE = re.compile(rb"0\.000")


def addresses(held: Addresses, text: str) -> Iterator[Finding]:
    """Yield the street addresses `held`'s streets match in `text`, with any locality after one."""

    for street in held.streets:
        typed = "type" in street.groupindex

        for match in street.finditer(text):
            start, end = match.span()

            if alnum_at(text, start - 1) or (typed and alnum_at(text, match.end("type"))):
                continue

            if (
                held.locality is not None
                and (locality := held.locality.match(text, end))
                and not alnum_at(text, locality.end())
            ):
                end = locality.end()

            if not alnum_at(text, end):
                yield Finding("postal_address", start, end, STRUCTURAL, NAME)


def postcodes(
    postcode: re.Pattern[str],
    gate: re.Pattern[bytes] | None,
    text: str,
) -> Iterator[Finding]:
    """Yield the postcodes `postcode` matches standing alone in `text` on the lines `gate` names."""

    lines = [(0, len(text))] if gate is None else gate_lines(text, char_classes(text), gate)

    for match in gated(postcode, text, lines):
        if isolated(text, match.start(), match.end(), ""):
            yield Finding("postal_code", match.start(), match.end(), STRUCTURAL, NAME)


def pattern_gate(pattern: re.Pattern[str]) -> re.Pattern[bytes] | None:
    """Return the gate over `char_classes` that every match of `pattern` passes, or None."""

    pair = required_pair(pattern) if line_local(pattern) else None

    return None if pair is None else re.compile(re.escape(pair.encode()))


def _coordinates(text: str) -> Iterator[Finding]:
    lines = gate_lines(text, char_classes(text), _COORDINATE_GATE)

    for match in (
        *gated(_DECIMAL_PAIR_RE, text, lines),
        *gated(_HEMISPHERE_PAIR_RE, text, lines),
    ):
        start, end = match.span()
        latitude, longitude = match.group(1, 2)

        if (
            isolated(text, start, end, ".-")
            and abs(float(latitude)) <= 90
            and abs(float(longitude)) <= 180
            and not _LIST_AFTER_RE.match(text, end)
            and not _LIST_BEFORE_RE.search(text, max(0, start - _LIST_BEFORE_WIDTH), start)
        ):
            yield Finding("geo_coordinates", start, end, PATTERN, NAME)


FINDERS = ((_coordinates, r"\p{Nd}\.\p{Nd}{3}"),)
