"""Phone numbers: international numbers a numbering plan reads, national ones by shape."""

from __future__ import annotations

import re
from collections.abc import Iterator

import phonenumbers
from phonenumbers.phonenumbermatcher import _PATTERN as _PHONE_CANDIDATE_RE
from phonenumbers.phonenumberutil import _PLUS_CHARS

from ._name import NAME
from ._text import MAC_RE, char_classes, gate_lines, gated, isolated, split_numbers
from .._syntax import line_local
from .._tiers import PATTERN, STRUCTURAL, VALIDATED
from ...types import Finding


__all__ = ["FINDERS"]

_PHONE_RUN_RE = re.compile(r"(?P<area>(?:\(\d{2,4}\) ?)?)\d(?:[ -]?\d)*")
_NATIONAL_PHONE_RE = re.compile(r"(?:\(\d{2,4}\) ?\d{2,8}|\d{2,4}[ -]\d{2,4})(?:[ -]\d{2,4}){0,4}")
_PLUS_DIGIT_RE = re.compile(f"[{re.escape(_PLUS_CHARS)}]" + r"\D{0,10}\d")
_PHONE_CANDIDATES_LOCAL = line_local(_PHONE_CANDIDATE_RE)
_PHONE_GATES = (re.compile(rb"0(?:[ -]?0){9}"), re.compile(rb"\(00"))
_RUN_MIN = 12
_DIGITS_MIN = 10
_DIGITS_MAX = 15


def _international_phones(text: str) -> Iterator[Finding]:
    if not any(plus in text for plus in _PLUS_CHARS) or not _PLUS_DIGIT_RE.search(text):
        return

    # A number holds a plus and no candidate spans lines, so none here means none in the text; the
    # matcher's budget of failed tries counts over the whole text, so any other text is read whole.
    if _PHONE_CANDIDATES_LOCAL and not any(
        next(iter(_PlusMatcher(line, None, phonenumbers.Leniency.POSSIBLE)), None) is not None
        for line in _plus_lines(text)
    ):
        return

    for match in _PlusMatcher(text, None, phonenumbers.Leniency.POSSIBLE):
        score = VALIDATED if phonenumbers.is_valid_number(match.number) else STRUCTURAL

        yield Finding("phone_number", match.start, match.end, score, NAME)


class _PlusMatcher(phonenumbers.PhoneNumberMatcher):
    def _parse_and_verify(
        self,
        candidate: str,
        offset: int,
    ) -> phonenumbers.PhoneNumberMatch | None:
        # With no region, parsing refuses a candidate without a plus: the same None, sooner.
        if not any(plus in candidate for plus in _PLUS_CHARS):
            return None

        return super()._parse_and_verify(candidate, offset)


def _plus_lines(text: str) -> Iterator[str]:
    for plus in _PLUS_CHARS:
        at = text.find(plus)

        while at >= 0:
            start = text.rfind("\n", 0, at) + 1
            end = text.find("\n", at)
            end = len(text) if end < 0 else end

            yield text[start:end]

            at = text.find(plus, end)


def _national_phones(text: str) -> Iterator[Finding]:
    for run in gated(_PHONE_RUN_RE, text, gate_lines(text, char_classes(text), *_PHONE_GATES)):
        if len(run.group()) < _RUN_MIN:
            continue

        for start, number in split_numbers(run, len(run.group("area"))):
            end = start + len(number)

            # Ten digits at least: a separated SSN has nine, an ISO date eight.
            if (
                _DIGITS_MIN <= sum(char.isdigit() for char in number) <= _DIGITS_MAX
                and _NATIONAL_PHONE_RE.fullmatch(number)
                and not MAC_RE.fullmatch(number)
                and text[start - 1 : start] != "+"
                and isolated(text, start, end, "-.:")
            ):
                yield Finding("phone_number", start, end, PATTERN, NAME)


FINDERS = (
    (_international_phones, f"[{re.escape(_PLUS_CHARS)}]"),
    (_national_phones, r"\p{Nd}(?:[ -]?\p{Nd}){9}|\(\p{Nd}{2,4}\) ?\p{Nd}"),
)
