"""A value a standard reserves or a vendor publishes for testing is found and marked, never dropped.

Every address, domain and card here is one the cited standard or vendor list names; keys are
assembled at test time.
"""

from __future__ import annotations

import random
import string
from collections.abc import Sequence
from dataclasses import dataclass

import pytest

from shtum import Field, Finding, Leak, Scanner


@dataclass(frozen=True)
class Fixed:
    """Reports the same findings in every text, as a caller's detector might."""

    name: str
    findings: tuple[Finding, ...]

    @property
    def entities(self) -> frozenset[str]:
        """Every entity its findings carry."""

        return frozenset(f.entity for f in self.findings)

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """The fixed findings, in every text."""

        return [list(self.findings) for _ in texts]


def marks(text: str) -> list[tuple[str, str | None]]:
    """Each finding's entity and mark in `text`, from the default scanner."""

    return [(f.entity, f.special_use) for f in Scanner().scan(text)]


def luhn(body: str) -> str:
    """`body` closed by its Luhn check digit."""

    total = sum(
        sum(divmod(int(digit) * 2, 10)) if position % 2 == 0 else int(digit)
        for position, digit in enumerate(reversed(body))
    )

    return f"{body}{-total % 10}"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("listen on 127.0.0.1:8080", [("ip_address", "loopback address")]),
        ("bind 0.0.0.0 at start", [("ip_address", "unspecified address")]),
        ("gateway 10.20.30.40 inside", [("ip_address", "private address")]),
        ("v6 site fd12:3456:789a::1 here", [("ip_address", "private address")]),
        ("route 240.1.2.3 dropped", [("ip_address", "reserved address")]),
        ("broadcast to 255.255.255.255 sent", [("ip_address", "reserved address")]),
        ("metadata at 169.254.169.254 now", [("ip_address", "link-local address")]),
        ("example host 192.0.2.7 here", [("ip_address", "documentation address")]),
        ("v6 host 2001:db8::5 here", [("ip_address", "documentation address")]),
        ("resolve via 8.8.8.8", [("ip_address", None)]),
        ("mail alice@example.com", [("email_address", "reserved domain")]),
        ("mail ops@mail.example.org", [("email_address", "reserved domain")]),
        ("mail ada@host.test", [("email_address", "reserved domain")]),
        ("card 4111 1111 1111 1111", [("payment_card_number", "test card")]),
        ("card 4242424242424242 on file", [("payment_card_number", "test card")]),
    ],
)
def test_a_special_use_value_is_found_and_marked_with_why(
    text: str,
    expected: list[tuple[str, str | None]],
) -> None:
    assert marks(text) == expected


def test_a_card_no_vendor_publishes_is_not_marked() -> None:
    card = luhn("455673758400132")

    assert marks(f"card {card} on file") == [("payment_card_number", None)]


def test_a_test_mode_key_is_marked_and_a_live_one_is_not() -> None:
    body = "".join(random.Random(4).choices(string.ascii_letters + string.digits, k=24))

    assert [mark for _, mark in marks(f"KEY={'sk' + '_test_' + body}")] == ["example key"]
    assert [mark for _, mark in marks(f"KEY={'sk' + '_live_' + body}")] == [None]


@pytest.mark.parametrize(
    "line",
    [
        "KEY={pk}",
        "client = Billing({sk})",
        "{aws}",
    ],
    ids=["publishable-test-key", "test-key-in-a-call", "aws-example-secret"],
)
def test_an_example_key_is_marked_whichever_credential_finds_it(line: str) -> None:
    body = "".join(random.Random(4).choices(string.ascii_letters + string.digits, k=24))
    text = line.format(
        pk="pk" + "_test_" + body,
        sk="sk" + "_test_" + body,
        aws="wJalrXUtnFEMI" + "/K7MDENG" + "/bPxRfiCY" + "EXAMPLEKEY",
    )
    found = marks(text)

    assert found
    assert {mark for _, mark in found} == {"example key"}


def test_a_mark_a_detector_set_stays() -> None:
    found = Finding("ip_address", 0, 9, 0.8, "own", special_use="fails its checksum")

    assert Scanner([Fixed("own", (found,))]).scan("127.0.0.1") == [found]


def test_a_detector_s_finding_on_a_reserved_value_is_marked_too() -> None:
    found = Finding("ip_address", 0, 9, 0.8, "own")

    assert Scanner([Fixed("own", (found,))]).scan("127.0.0.1")[0].special_use == (
        "loopback address"
    )


class TestFields:
    def test_support_is_marked_when_every_value_it_matched_is_special_use(self) -> None:
        loopback = ("127.0.0.1", "127.0.0.2", "10.0.0.8")
        mixed = ("127.0.0.1", "8.8.8.8", "9.9.9.9")
        verdicts = Scanner().classify([Field(("t", "ip"), loopback), Field(("u", "ip"), mixed)])

        assert [[s.special_use for s in v.support if s.share is not None] for v in verdicts] == [
            [True],
            [False],
        ]

    def test_a_leak_is_marked_when_every_value_holding_it_is_special_use(self) -> None:
        notes = tuple(f"called back about order {n}" for n in range(30))
        reserved = Scanner().classify([Field(("t", "notes"), (*notes, "from 127.0.0.1"))])
        public = Scanner().classify([Field(("t", "notes"), (*notes, "from 8.8.8.8"))])

        assert reserved[0].leaks == (Leak("ip_address", 1, 0.8, special_use=True),)
        assert public[0].leaks == (Leak("ip_address", 1, 0.8, special_use=False),)
