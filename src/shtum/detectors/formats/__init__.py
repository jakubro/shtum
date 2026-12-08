"""Formats with a checksum or a grammar: email, phone, card, IBAN, IP, MAC, national ids, places."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator, Sequence
from functools import partial

from . import _emails, _national_ids, _networks, _payments, _phones, _places
from ._name import NAME
from ._places import addresses, pattern_gate, postcodes
from .._engines import Column, candidates
from .._tiers import PATTERN
from ..packs import languages, load
from ...types import Finding


__all__ = ["Formats"]

_ENTITIES = frozenset(
    {
        "email_address",
        "geo_coordinates",
        "iban",
        "ip_address",
        "mac_address",
        "national_id_number",
        "payment_card_number",
        "phone_number",
        "postal_address",
        "postal_code",
        "tax_id",
        "us_ssn",
    },
)


class Formats:
    """Finds the formats a checksum, a grammar or a numbering plan can prove.

    A card, IBAN or SSN failing its check is not reported. A national identity or tax number is
    reported where its issuer's check proves it: alone where its written form makes a chance match
    rare - a check letter beside its digits, a birth number with its slash, a Norwegian number's
    two check digits - and otherwise, in a form other numbers share and with a check a random
    number passes one time in ten to a hundred, only within a few characters after a word naming
    it, as in `BSN: 123456782`; a UK National Insurance number, which carries no check, by its
    issued prefix letters; an identity card number of Germany, Italy or Portugal only after a word
    naming the card, checked where its issuer publishes a check. Scores: 0.95 where a checksum or
    a numbering plan validates the match (a card, an IBAN, a national id, a valid international
    phone number), 0.8 where only its structure does (a National Insurance number, an identity
    card number with no check, a `+` number its plan rejects but could still hold), 0.5 for
    a pattern alone - a phone number written without its country code, a coordinate pair. A
    pattern-only match overlapping a stronger one is dropped. An SSH key or certificate type name
    such as `ssh-ed25519-cert-v01@openssh.com` is not an email address. An email address starts at
    its first letter or digit; a quote, back-tick, `*`, `_`, `|` or `+` before it is no part of it.

    Street addresses and postcodes are found in the formats of the packs `language` names, shipped
    language codes or pack paths: a street a pack describes, then the locality it allows after it -
    for `en`, a house number, a street name and a street type such as `Ave` or `Lane` of the US, the
    UK, Canada, Australia or Ireland, then any unit, town, state or postcode and country. An address
    scores 0.8, as does a postcode a pack finds standing alone, for `en` a UK or Canadian one; a US
    ZIP code, an Australian postcode or an Eircode is part of an address only. Raises `ValueError`
    for an unknown language or a malformed pack.
    """

    def __init__(
        self,
        language: str | os.PathLike[str] | Sequence[str | os.PathLike[str]] = "en",
    ) -> None:
        self._addresses = tuple(
            held for pack in languages(language) if (held := load(pack).addresses) is not None
        )
        self._postcode_gates = tuple(
            None if held.postcode is None else pattern_gate(held.postcode)
            for held in self._addresses
        )

    @property
    def name(self) -> str:
        """`formats`."""

        return NAME

    @property
    def entities(self) -> frozenset[str]:
        """Every entity the detector reports."""

        return _ENTITIES

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Return the formats found in each text, one list per text, in order."""

        finders = self._finders()

        return [_findings(text, [find for find, _ in finders]) for text in texts]

    def _detect_in(self, column: Column) -> list[list[Finding]]:
        finders = self._finders()
        found: list[list[Finding]] = [[] for _ in column.texts]

        for row, held in candidates(column, [precheck for _, precheck in finders]).items():
            found[row] = _findings(column.texts[row], [finders[index][0] for index in held])

        return found

    def _finders(self) -> tuple[tuple[Callable[[str], Iterator[Finding]], str], ...]:
        return (
            *_FINDERS,
            *((partial(addresses, held), held.precheck) for held in self._addresses),
            *(
                (partial(postcodes, postcode, gate), held.postcode_precheck)
                for held, gate in zip(self._addresses, self._postcode_gates, strict=True)
                if (postcode := held.postcode) is not None
            ),
        )


def _findings(text: str, finders: Sequence[Callable[[str], Iterator[Finding]]]) -> list[Finding]:
    found = [finding for find in finders for finding in find(text)]
    stronger = [f for f in found if f.score > PATTERN]

    return [
        f
        for f in found
        if f.score > PATTERN or not any(f.start < s.end and s.start < f.end for s in stronger)
    ]


# A pre-check matches every text its finder reports in; `\p{Nd}` is Python's `\d`, RE2's is ASCII.
_FINDERS: tuple[tuple[Callable[[str], Iterator[Finding]], str], ...] = (
    *_emails.FINDERS,
    *_phones.FINDERS,
    *_payments.FINDERS,
    *_networks.FINDERS,
    *_national_ids.FINDERS,
    *_places.FINDERS,
)
