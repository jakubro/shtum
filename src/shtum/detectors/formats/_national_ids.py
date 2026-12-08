"""US Social Security numbers and the national identity and tax numbers of other countries."""

from __future__ import annotations

import re
from collections.abc import Iterator
from itertools import product

from ._name import NAME
from ._text import char_classes, digit_at, gate_lines, gated, isolated
from .._identifiers import DE_CARD, IDENTIFIERS, IT_TAX_CODE
from .._tiers import STRUCTURAL, VALIDATED
from ...types import Finding


__all__ = ["FINDERS"]

_SSN_RE = re.compile(r"\d{3}[- .]\d{2}[- .]\d{4}")
_CONTEXT_REACH = 32
_ID_DIGITS_GATE = re.compile(rb"0(?:[ ./-]?0){5}")
_ID_LETTERS_GATE = re.compile(rb"A[0A]{5}")
_SSN_GATE = re.compile(rb"000[- .]00[- .]0000")
_SSN_SAMPLES = frozenset({"078051120", "123456789", "987654320"})


def _ssns(text: str) -> Iterator[Finding]:
    for match in gated(_SSN_RE, text, gate_lines(text, char_classes(text), _SSN_GATE)):
        start, end = match.span()
        digits = "".join(str(int(char)) for char in match.group() if char.isdecimal())
        area, group, serial = digits[:3], digits[3:5], digits[5:]

        if (
            match.group()[3] == match.group()[6]
            and isolated(text, start, end, "-.")
            and area not in {"000", "666"}
            and not area.startswith("9")
            and group != "00"
            and serial != "0000"
            and len(set(digits)) > 1
            and digits not in _SSN_SAMPLES
        ):
            yield Finding("us_ssn", start, end, STRUCTURAL, NAME)


def _national_ids(text: str) -> Iterator[Finding]:
    if not (lines := gate_lines(text, char_classes(text), _ID_DIGITS_GATE, _ID_LETTERS_GATE)):
        return

    reported: list[tuple[int, int]] = []

    for identifier, (first, last) in product(IDENTIFIERS, lines):
        for match in identifier.pattern.finditer(text, first, last):
            start, end = match.span()

            if (
                isolated(text, start, end, "-./")
                and not (digit_at(text, start - 2) and text[start - 1] == " ")
                and not (text[end : end + 1] == " " and digit_at(text, end + 1))
                and not any(start < e and s < end for s, e in reported)
                and identifier.valid(match.group())
                and (
                    identifier.context is None
                    or (identifier.alone is not None and identifier.alone.fullmatch(match.group()))
                    or identifier.context.search(text, max(0, start - _CONTEXT_REACH), start)
                )
            ):
                reported.append((start, end))
                score = VALIDATED if identifier.checked else STRUCTURAL

                yield Finding(identifier.entity, start, end, score, NAME)


FINDERS = (
    (_ssns, r"\p{Nd}{3}[- .]\p{Nd}{2}[- .]\p{Nd}{4}"),
    (_national_ids, rf"\p{{Nd}}{{2}}|{DE_CARD}|{IT_TAX_CODE}"),
)
