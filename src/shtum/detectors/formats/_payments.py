"""Payment card numbers and IBANs, each proven by its checksum and its issuer's lengths."""

from __future__ import annotations

import re
from collections.abc import Iterator

from ._name import NAME
from ._text import alnum_at, char_classes, digit_at, gate_lines, gated, split_numbers
from .._identifiers import luhn
from .._tiers import VALIDATED
from ...types import Finding


__all__ = ["FINDERS"]

_DIGIT_RUN_RE = re.compile(r"\d(?:[ -]?\d)*")
_IBAN_RE = re.compile(r"(?=([A-Z]{2}\d{2}(?: ?[A-Z0-9]){11,30}))")
_CARD_GATE = re.compile(rb"0(?:[ -]?0){12}")
_IBAN_GATE = re.compile(rb"AA00")
_CARD_RUN_MIN = 13
_CARD_GROUP_MIN = 3
_CARD_GROUP_MAX = 6


_CARD_NETWORKS: dict[str, tuple[tuple[str, str, frozenset[int]], ...]] = {
    "visa": (("4", "4", frozenset({13, 16, 19})),),
    "mastercard": (("51", "55", frozenset({16})), ("2221", "2720", frozenset({16}))),
    "american_express": (("34", "34", frozenset({15})), ("37", "37", frozenset({15}))),
    "diners_club": (
        ("300", "305", frozenset({14, 16, 17, 18, 19})),
        ("36", "36", frozenset({14, 16, 17, 18, 19})),
        ("38", "39", frozenset({16, 17, 18, 19})),
    ),
    "jcb": (("3528", "3589", frozenset({16, 17, 18, 19})),),
    "discover": (
        ("6011", "6011", frozenset({16, 17, 18, 19})),
        ("644", "649", frozenset({16, 17, 18, 19})),
        ("65", "65", frozenset({16, 17, 18, 19})),
    ),
    "unionpay": (("62", "62", frozenset({16, 17, 18, 19})),),
    "mir": (("2200", "2204", frozenset({16, 17, 18, 19})),),
    "maestro": (
        ("50", "50", frozenset({16, 17, 18, 19})),
        ("56", "69", frozenset({16, 17, 18, 19})),
    ),
}


_IBAN_LENGTHS = {
    "AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22,
    "BI": 27, "BR": 29, "BY": 28, "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DJ": 27,
    "DK": 18, "DO": 28, "EE": 20, "EG": 29, "ES": 24, "FI": 18, "FK": 18, "FO": 18, "FR": 27,
    "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GR": 27, "GT": 28, "HN": 28, "HR": 21, "HU": 28,
    "IE": 22, "IL": 23, "IQ": 23, "IS": 26, "IT": 27, "JO": 30, "KW": 30, "KZ": 20, "LB": 28,
    "LC": 32, "LI": 21, "LT": 20, "LU": 20, "LV": 21, "LY": 25, "MC": 27, "MD": 24, "ME": 22,
    "MK": 19, "MN": 20, "MR": 27, "MT": 31, "MU": 30, "NI": 28, "NL": 18, "NO": 15, "OM": 23,
    "PK": 24, "PL": 28, "PS": 29, "PT": 25, "QA": 29, "RO": 24, "RS": 22, "RU": 33, "SA": 24,
    "SC": 31, "SE": 24, "SI": 19, "SK": 24, "SM": 27, "ST": 25, "SV": 28, "TL": 23, "TN": 24,
    "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20,
}  # fmt: skip


def _cards(text: str) -> Iterator[Finding]:
    for run in gated(_DIGIT_RUN_RE, text, gate_lines(text, char_classes(text), _CARD_GATE)):
        if (
            len(run.group()) < _CARD_RUN_MIN
            or _decimal_at(text, run.start() - 1)
            or _decimal_at(text, run.end())
        ):
            continue

        segments = list(split_numbers(run, 0))

        for index, (start, number) in enumerate(segments):
            glued = index == len(segments) - 1 and alnum_at(text, run.end())

            yield from _cards_in(text, start, number, glued)


def _cards_in(text: str, start: int, number: str, glued: bool) -> Iterator[Finding]:
    separator = " " if " " in number else "-" if "-" in number else ""
    groups = number.split(separator) if separator else [number]

    if separator != " ":
        if (
            not glued
            and (
                not separator
                or all(_CARD_GROUP_MIN <= len(group) <= _CARD_GROUP_MAX for group in groups)
            )
            and not alnum_at(text, start - 1)
            and _is_card("".join(groups))
        ):
            yield Finding("payment_card_number", start, start + len(number), VALIDATED, NAME)

        return

    # Only a space may part a card from digits after it, so trailing spaced groups are dropped.
    complete = len(groups) - glued
    next_first = 0

    if alnum_at(text, start - 1):
        return

    for first in range(complete):
        begin = start + sum(len(group) + 1 for group in groups[:first])

        # A group as long as the unclaimed one before it continues that number.
        if first != next_first and len(groups[first - 1]) == len(groups[first]):
            continue

        for count in range(complete - first, 0, -1):
            kept = groups[first : first + count]

            grouped = count == 1 or all(
                _CARD_GROUP_MIN <= len(group) <= _CARD_GROUP_MAX for group in kept
            )

            if grouped and _is_card("".join(kept)):
                next_first = first + count

                yield Finding(
                    "payment_card_number",
                    begin,
                    begin + len(" ".join(kept)),
                    VALIDATED,
                    NAME,
                )

                break


def _ibans(text: str) -> Iterator[Finding]:
    reached = 0

    for match in gated(_IBAN_RE, text, gate_lines(text, char_classes(text), _IBAN_GATE)):
        start, candidate = match.start(), match.group(1)
        length = _IBAN_LENGTHS.get(candidate[:2])

        if length is None or start < reached or alnum_at(text, start - 1):
            continue

        characters = [index for index, char in enumerate(candidate) if char != " "]

        if len(characters) < length:
            continue

        end = start + characters[length - 1] + 1
        compact = text[start:end].replace(" ", "")

        if not alnum_at(text, end) and _mod97(compact):
            reached = end

            yield Finding("iban", start, end, VALIDATED, NAME)


def _is_card(digits: str) -> bool:
    known = any(
        low <= digits[: len(low)] <= high and len(digits) in lengths
        for ranges in _CARD_NETWORKS.values()
        for low, high, lengths in ranges
    )

    return known and luhn(digits)


def _mod97(iban: str) -> bool:
    return int("".join(str(int(char, 36)) for char in iban[4:] + iban[:4])) % 97 == 1


def _decimal_at(text: str, index: int) -> bool:
    return (
        text[index : index + 1] == "." and digit_at(text, index - 1) and digit_at(text, index + 1)
    )


FINDERS = (
    (_cards, r"\p{Nd}(?:[ -]?\p{Nd}){12}"),
    (_ibans, r"[A-Z]{2}\p{Nd}{2}(?: ?[A-Z0-9]){11}"),
)
