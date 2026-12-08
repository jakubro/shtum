"""Formats with a checksum or a grammar are found, and a lookalike failing its check is not."""

from __future__ import annotations

import string

import pytest
from hypothesis import given
from hypothesis import strategies as st

from shtum import Field, Scanner
from shtum.detectors import Formats


VISA = "4111 1111 1111 1111"
COMPACT = VISA.replace(" ", "")
SECOND = "5500 0000 0000 0004"
AMEX = "3782 822463 10005"
IBAN_DE = "DE89 3704 0044 0532 0130 00"
IBAN_GB = "GB82WEST12345698765432"
OPENSSH_TYPES = (
    "ssh-rsa-cert-v01@openssh.com",
    "ssh-dss-cert-v01@openssh.com",
    "ecdsa-sha2-nistp256-cert-v01@openssh.com",
    "ecdsa-sha2-nistp384-cert-v01@openssh.com",
    "ecdsa-sha2-nistp521-cert-v01@openssh.com",
    "ssh-ed25519-cert-v01@openssh.com",
    "rsa-sha2-256-cert-v01@openssh.com",
    "rsa-sha2-512-cert-v01@openssh.com",
    "sk-ecdsa-sha2-nistp256@openssh.com",
    "sk-ecdsa-sha2-nistp256-cert-v01@openssh.com",
    "sk-ssh-ed25519@openssh.com",
    "sk-ssh-ed25519-cert-v01@openssh.com",
)


def found(text: str) -> list[tuple[str, str]]:
    """Each finding as its entity and the text it spans, through a scanner holding formats alone."""

    return [(f.entity, text[f.start : f.end]) for f in Scanner([Formats()]).scan(text)]


def scored(text: str) -> list[tuple[str, float]]:
    """Each finding as its entity and its score."""

    return [(f.entity, f.score) for f in Scanner([Formats()]).scan(text)]


def luhn_completed(body: str) -> str:
    """`body` followed by the digit that makes it pass the Luhn check, computed independently."""

    for check in string.digits:
        digits = [int(char) for char in reversed(body + check)]
        doubled = [d * 2 - 9 if d * 2 > 9 else d * 2 for d in digits[1::2]]

        if (sum(digits[0::2]) + sum(doubled)) % 10 == 0:
            return body + check

    raise AssertionError(body)


def row(text: str, *spans: str) -> tuple[str, tuple[str, ...]]:
    """A text and the spans of one entity it is expected to hold."""

    return text, spans


def labels(table: list[tuple[str, tuple[str, ...]]]) -> list[str]:
    """The texts of a table of rows, as the ids of its cases."""

    return [text for text, _ in table]


EMAILS = [
    row("write to ada.abara7@example.org today", "ada.abara7@example.org"),
    row("ada.abara7@example.org", "ada.abara7@example.org"),
    row("write to m\u00fcller@example.org today", "m\u00fcller@example.org"),
    row("mail ada@m\u00fcller.example now", "ada@m\u00fcller.example"),
    row("https://example.com/?a=1&email=ada.abara@example.org", "ada.abara@example.org"),
    row('{"site":"https://acme.example","email":"ada@acme.example"}', "ada@acme.example"),
    row("Acme,https://acme.example,ada@acme.example", "ada@acme.example"),
    row('<a href="https://acme.example">ada@acme.example</a>', "ada@acme.example"),
    row("(https://acme.example) ada@acme.example", "ada@acme.example"),
    row("x" * 65 + "@example.org and ada@example.org", "ada@example.org"),
    row("see...ada@example.org", "ada@example.org"),
    *(row(f"{name} AAAAB3NzaC1 ada@example.org", "ada@example.org") for name in OPENSSH_TYPES),
    row("mail ops-ssh-rsa-cert-v01x@openssh.com", "ops-ssh-rsa-cert-v01x@openssh.com"),
    row("write to ada@openssh.com", "ada@openssh.com"),
    row(
        "INSERT INTO users (email) VALUES ('ada@example.org', 'bo@example.net');",
        "ada@example.org",
        "bo@example.net",
    ),
    row("`ada@example.org`", "ada@example.org"),
    row("**ada@example.org**", "ada@example.org"),
    row("_ada@example.org_", "ada@example.org"),
    row("|ada@example.org|", "ada@example.org"),
    row("'tis@example.org", "tis@example.org"),
    row("+tag@example.org", "tag@example.org"),
    row("o'brien@example.org", "o'brien@example.org"),
    row(
        '"ada@example.org" <bo@example.net> (cy@example.com)',
        "ada@example.org",
        "bo@example.net",
        "cy@example.com",
    ),
    row(
        "write to \u0915\u093f\u0930\u0923@example.org today",
        "\u0915\u093f\u0930\u0923@example.org",
    ),
    row("mail \u0e2a\u0e38\u0e14\u0e32@example.net now", "\u0e2a\u0e38\u0e14\u0e32@example.net"),
    row(
        "mail \U0001e924\U0001e922\U0001e944\U0001e923\U0001e92d@example.org now",
        "\U0001e924\U0001e922\U0001e944\U0001e923\U0001e92d@example.org",
    ),
    row("mail ada@\u0921\u093e\u0915.example.org now", "ada@\u0921\u093e\u0915.example.org"),
    row(
        "mail ada@example.\u092a\u0930\u0940\u0915\u094d\u0937\u093e now",
        "ada@example.\u092a\u0930\u0940\u0915\u094d\u0937\u093e",
    ),
]
NOT_EMAILS = [
    "postgres://admin:<pw>@db.example.org/app".replace("<pw>", "s3cret"),
    "see ftp://ada@files.example.org/pub",
    "x" * 70 + "@example.org",
    "x" * 65 + "@example.org",
    "a!" + "x" * 64 + "@example.org",
    *(
        f"PubkeyAcceptedAlgorithms {prefix}ssh-ed25519-cert-v01@openssh.com,ssh-ed25519"
        for prefix in ("+", "-", "^", "'", "b'")
    ),
    "mail to ada@example",
    "user ada@example.org2 is not an address",
    "where email not like '%@example.org'",
    "\u0915\u093f" * 33 + "@example.org",
]
CARDS = [
    row(f"card {VISA} on file", VISA),
    row(VISA, VISA),
    row("card 4222222222222 on file", "4222222222222"),
    row(f"amex {AMEX} on file", AMEX),
    row("amex 3782 8224 6310 005 on file", "3782 8224 6310 005"),
    row("amex 3782-822463-10005 on file", "3782-822463-10005"),
    row(f"cards {VISA} {SECOND}", VISA, SECOND),
    row(f"cards {VISA} {SECOND}x", VISA),
    row(f"Visa {VISA}", VISA),
    row(f"paid 20 {VISA}", VISA),
    row(f"card {VISA} 2031 expires", VISA),
    row(f"card {VISA} 20 euros", VISA),
    row(f"card {COMPACT} 12/27", COMPACT),
    row(f"card {COMPACT} 123", COMPACT),
    row(f"card {COMPACT} exp 12/27", COMPACT),
    row(f"cards {COMPACT} 5500005555555559", COMPACT, "5500005555555559"),
]
NOT_CARDS = [
    "card 4111 1111 1111 1112 on file",
    "card 4111111111111112 on file",
    f"order {luhn_completed('123456781234567')} shipped",
    f"IMEI {luhn_completed('49015420323751')} registered",
    "x4111 1111 1111 1111",
    "card x4111 1111 1111 1111",
    f"FR76 {VISA}",
    f"F7 {VISA}",
    f"code F7-{VISA.replace(' ', '-')}",
    f"card {VISA}abc",
    f"card {VISA.replace(' ', '-')}x",
    "card 4111 1111111 11111 on file",
    "card 4111-1111111-11111 on file",
    f"rate 0.{COMPACT}",
    f"{COMPACT}.25",
    f"1.{COMPACT}",
    "card 4111-1111 1111-1111 mixes separators",
    "card 4 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 is not grouped",
]
IBANS = [
    row(f"wire to {IBAN_DE} before noon", IBAN_DE),
    row(IBAN_GB, IBAN_GB),
    row(f"DE89 3704 0044 0532 01 then {IBAN_GB}", IBAN_GB),
    row(f"ZZ12 3456 7890 1234 56 then {IBAN_DE}", IBAN_DE),
    row(f"{IBAN_DE} EUR", IBAN_DE),
    row(f"{IBAN_GB} {IBAN_DE.replace(' ', '')}", IBAN_GB, IBAN_DE.replace(" ", "")),
    row(f"{IBAN_GB}, {IBAN_DE.replace(' ', '')}", IBAN_GB, IBAN_DE.replace(" ", "")),
    row(f"{IBAN_DE} GB82 WEST 1234 5698 7654 32", IBAN_DE, "GB82 WEST 1234 5698 7654 32"),
]
NOT_IBANS = [
    "wire to DE89 3704 0044 0532 0130 01 before noon",
    "wire to GB82WEST12345698765433 before noon",
    "code" + IBAN_DE,
    f"wire to ZZ{IBAN_DE.replace(' ', '')[2:]} today",
]
ADDRESSES = [
    row(
        "ship to 17 Larkspur Ave, Millbrook, NY 12545, USA",
        "17 Larkspur Ave, Millbrook, NY 12545, USA",
    ),
    row("4 Quarry Lane, Leeds LS6 2AB", "4 Quarry Lane, Leeds LS6 2AB"),
    row("meet at 230 Harbor Rd #4", "230 Harbor Rd #4"),
    row(
        "deliver to 88 Wattle Crescent, Ballarat VIC 3350 by noon",
        "88 Wattle Crescent, Ballarat VIC 3350",
    ),
    row(
        "office: 5 Birch Grove, Galway H91 E2K7, Ireland",
        "5 Birch Grove, Galway H91 E2K7, Ireland",
    ),
    row(
        "1450 Cedar Avenue Suite 210, Halifax, NS B3H 2Y9",
        "1450 Cedar Avenue Suite 210, Halifax, NS B3H 2Y9",
    ),
    row("230 Harbor Rd, McLean, VA 22101", "230 Harbor Rd, McLean, VA 22101"),
    row("123 Main St, Flagstaff, AZ 86001", "123 Main St, Flagstaff, AZ 86001"),
    row("4 Quarry Lane, LEEDS LS6 2AB", "4 Quarry Lane, LEEDS LS6 2AB"),
    row("4 Quarry Lane LS6 2AB", "4 Quarry Lane LS6 2AB"),
    row("12 O'Hara Street, Galway H91 E2K7, Ireland", "12 O'Hara Street, Galway H91 E2K7, Ireland"),
    row(
        "12 O\u2019Hara Street, Galway H91 E2K7, Ireland",
        "12 O\u2019Hara Street, Galway H91 E2K7, Ireland",
    ),
    row("12 McAllister Ave", "12 McAllister Ave"),
    row("9 Oak Ave, St. Louis, MO 63101", "9 Oak Ave, St. Louis, MO 63101"),
]
POSTCODES = [row("LS6 2AB", "LS6 2AB"), row("M5V 3L9", "M5V 3L9")]
NOT_ADDRESSES = [
    "30009",
    "2000",
    "see section 4 Road map",
    "the 3 musketeers",
    "PS5 4GB console",
    "17 Larkspur Avenues",
    "D02 X285",
]
NETWORK = [
    ("login from 192.0.2.17 at noon", "ip_address", ("192.0.2.17",)),
    ("192.0.2.17", "ip_address", ("192.0.2.17",)),
    (
        "login from 2001:db8:85a3::8a2e:370:7334 at noon",
        "ip_address",
        ("2001:db8:85a3::8a2e:370:7334",),
    ),
    ("2001:db8::1", "ip_address", ("2001:db8::1",)),
    ("host fe80::1 up", "ip_address", ("fe80::1",)),
    ("addr:fe80::1 on eth0", "ip_address", ("fe80::1",)),
    ("route fe80:: via eth0", "ip_address", ("fe80::",)),
    ("route 2001:db8:: via eth0", "ip_address", ("2001:db8::",)),
    ("device 02:1a:2b:3c:4d:5e joined", "mac_address", ("02:1a:2b:3c:4d:5e",)),
    ("02-1a-2b-3c-4d-5e", "mac_address", ("02-1a-2b-3c-4d-5e",)),
    ("0212.3456.789a", "mac_address", ("0212.3456.789a",)),
]
NOT_NETWORK = [
    "key :: value",
    "host2001:db8::1 up",
    "id=0xdead:beef::1",
    "build 1.2.3.4.5 shipped",
    "IPv6 2a02:4d60:1031:4c3f::85e1:7341:9203:4c56 is too long",
    "MAC 00-00-00-00-00-00 and ff:ff:ff:ff:ff:ff",
]
SSNS = [row("SSN 536-90-4417 on file", "536-90-4417"), row("536-90-4417", "536-90-4417")]
NOT_SSNS = [
    "SSN 666-12-3456 on file",
    "SSN 000-12-3456 on file",
    "SSN 912-34-5678 on file",
    "SSN 536-00-4417 on file",
    "SSN 536-90-0000 on file",
    "SSN 078-05-1120 on file",
    "SSN 123-45-6789 on file",
    "SSN 111-11-1111 on file",
    "x536-90-4417",
    "SSN 536-90 4417 mixes delimiters",
    "ssn " + "".join(chr(0xFF10 + int(c)) if c.isdigit() else c for c in "666-12-3456"),
]
COORDINATES = [
    row("site 51.50735, -0.12776 tonight", "51.50735, -0.12776"),
    row("51.50735, -0.12776", "51.50735, -0.12776"),
    row("pier at 52.4891 N, 3.1496 W", "52.4891 N, 3.1496 W"),
    row("at 90.00000, 180.00000 now", "90.00000, 180.00000"),
    row("at -90.00000, -180.00000 now", "-90.00000, -180.00000"),
]
NOT_COORDINATES = [
    "at 90.00100, 10.00000 now",
    "at 10.00000, 180.00100 now",
    "1, 51.50735, -0.12776",
    "values 1 , 51.50735, -0.12776",
    "51.50735, -0.12776 , 3",
    "prices 12.500, 13.750, 14.250",
]
PHONES = [
    row("call +1 202 555 0142 now", "+1 202 555 0142"),
    row("+1 202 555 0142", "+1 202 555 0142"),
    row("Office (312) 555-0177 or 646-555-0123.", "(312) 555-0177", "646-555-0123"),
    row("codes 12-34 646-555-0123 56-78", "646-555-0123"),
    row("Office (312) 555-0177 646-555-0123", "(312) 555-0177", "646-555-0123"),
    row("call 0044 20 7946 0958 now", "0044 20 7946 0958"),
    row("call (312) 5550177 now", "(312) 5550177"),
    row("call (312)555-0177 now", "(312)555-0177"),
    row("call (312)5550177 now", "(312)5550177"),
    row("C++ developer, phone \uff0b44 20 7946 0958", "\uff0b44 20 7946 0958"),
    row("phone \uff0b44 20 7946 0958", "\uff0b44 20 7946 0958"),
    row("phone 44 20 7946 0958", "44 20 7946 0958"),
]
NOT_PHONES = [
    "call +999 202 555 0142",
    "+0 202 555 0142",
    "call +0 202 555 0142",
]
NOT_FORMATS = [
    "time 12:30:45 on 2026-10-23",
    "case CS-2025-0901-001 opened",
]
NOT_AN_ENTITY = [
    ("account FR76 3000 6000 0123 4567 9123 1234 7 closed", "payment_card_number"),
    ("account FR76-3000-6000-0000-0000-001 closed", "payment_card_number"),
    ("FR76 3000 6000 0123 4567 9123 1234 7", "payment_card_number"),
    ("SSN-shaped 536-90-4417", "phone_number"),
    ("dated 2026-10-23", "phone_number"),
    ("MAC 02-1a-2b-3c-4d-5e", "phone_number"),
]
MIXED = [
    (
        "Office (312) 555-0177 4111 1111 1111 1111",
        [("phone_number", "(312) 555-0177"), ("payment_card_number", VISA)],
    ),
    (
        "at 51.50735, -0.12776+44 7700 900123",
        [("geo_coordinates", "51.50735, -0.12776"), ("phone_number", "+44 7700 900123")],
    ),
    (
        "Reach Ada Abara at ada.abara7@example.org or +1 202 555 0142.",
        [("email_address", "ada.abara7@example.org"), ("phone_number", "+1 202 555 0142")],
    ),
]
MARKED = [
    (
        "amex 3782-822463-10005 on file",
        [("payment_card_number", "3782-822463-10005", "test card")],
    ),
    (
        "Reach Ada Abara at ada.abara7@example.org or +1 202 555 0142.",
        [
            ("email_address", "ada.abara7@example.org", "reserved domain"),
            ("phone_number", "+1 202 555 0142", None),
        ],
    ),
]


@pytest.mark.parametrize(("text", "spans"), EMAILS, ids=labels(EMAILS))
def test_an_email_is_found_whole(text: str, spans: tuple[str, ...]) -> None:
    assert found(text) == [("email_address", span) for span in spans]


@pytest.mark.parametrize("text", NOT_EMAILS)
def test_text_that_is_no_email_gives_no_finding(text: str) -> None:
    assert found(text) == []


@pytest.mark.parametrize(("text", "spans"), CARDS, ids=labels(CARDS))
def test_a_card_is_found_whole(text: str, spans: tuple[str, ...]) -> None:
    assert found(text) == [("payment_card_number", span) for span in spans]


@pytest.mark.parametrize("text", NOT_CARDS)
def test_text_that_is_no_card_gives_no_finding(text: str) -> None:
    assert found(text) == []


@pytest.mark.parametrize(
    "text",
    ["card {} on file.", "card {}.", "cards {},5500005555555559", "no.{}"],
)
def test_a_card_before_punctuation_is_found(text: str) -> None:
    assert found(text.format(COMPACT))[0] == ("payment_card_number", COMPACT)


@given(st.text(string.digits, min_size=15, max_size=15), st.integers(0, 15), st.integers(1, 9))
def test_one_changed_digit_of_a_card_is_always_caught(body: str, position: int, shift: int) -> None:
    card = luhn_completed("4" + body[:14])
    changed = card[:position] + str((int(card[position]) + shift) % 10) + card[position + 1 :]

    assert found(f"card {card} on file") == [("payment_card_number", card)]
    assert ("payment_card_number", changed) not in found(f"card {changed} on file")


@pytest.mark.parametrize(("text", "spans"), IBANS, ids=labels(IBANS))
def test_an_iban_is_found_whole(text: str, spans: tuple[str, ...]) -> None:
    assert found(text) == [("iban", span) for span in spans]


@pytest.mark.parametrize("text", NOT_IBANS)
def test_text_that_is_no_iban_gives_no_finding(text: str) -> None:
    assert found(text) == []


@pytest.mark.parametrize(("text", "entity", "spans"), NETWORK, ids=[n[0] for n in NETWORK])
def test_an_ip_or_mac_address_is_found_whole(
    text: str,
    entity: str,
    spans: tuple[str, ...],
) -> None:
    assert found(text) == [(entity, span) for span in spans]


@pytest.mark.parametrize("text", NOT_NETWORK)
def test_text_that_is_no_ip_or_mac_address_gives_no_finding(text: str) -> None:
    assert found(text) == []


@pytest.mark.parametrize(("text", "spans"), SSNS, ids=labels(SSNS))
def test_a_social_security_number_is_found_whole(text: str, spans: tuple[str, ...]) -> None:
    assert found(text) == [("us_ssn", span) for span in spans]


@pytest.mark.parametrize("text", NOT_SSNS)
def test_text_that_is_no_social_security_number_gives_no_finding(text: str) -> None:
    assert found(text) == []


@pytest.mark.parametrize(("text", "spans"), COORDINATES, ids=labels(COORDINATES))
def test_a_coordinate_pair_is_found_whole(text: str, spans: tuple[str, ...]) -> None:
    assert found(text) == [("geo_coordinates", span) for span in spans]


@pytest.mark.parametrize("text", NOT_COORDINATES)
def test_text_that_is_no_coordinate_pair_gives_no_finding(text: str) -> None:
    assert found(text) == []


@pytest.mark.parametrize(("text", "spans"), PHONES, ids=labels(PHONES))
def test_a_phone_number_is_found_whole(text: str, spans: tuple[str, ...]) -> None:
    assert found(text) == [("phone_number", span) for span in spans]


@pytest.mark.parametrize("text", NOT_PHONES)
def test_digits_after_a_rejected_country_code_are_no_phone_number(text: str) -> None:
    assert found(text) == []


def test_a_valid_international_number_outranks_a_merely_possible_one() -> None:
    valid, possible = (score for _, score in scored("call +1 202 555 0142 or +44 7700 900123"))

    assert valid > possible


@pytest.mark.parametrize(("text", "spans"), ADDRESSES, ids=labels(ADDRESSES))
def test_an_address_is_found_whole(text: str, spans: tuple[str, ...]) -> None:
    assert found(text) == [("postal_address", span) for span in spans]


@pytest.mark.parametrize(("text", "spans"), POSTCODES, ids=labels(POSTCODES))
def test_a_postcode_alone_is_found(text: str, spans: tuple[str, ...]) -> None:
    assert found(text) == [("postal_code", span) for span in spans]


@pytest.mark.parametrize("text", NOT_ADDRESSES)
def test_text_holding_no_address_gives_no_finding(text: str) -> None:
    assert found(text) == []


def test_an_unnamed_column_of_addresses_holds_postal_addresses() -> None:
    values = (
        "17 Larkspur Ave, Millbrook, NY 12545",
        "230 Harbor Rd, Fairview, OR 97024",
        "9 Heron Way, Dunmore, PA 18512",
    )
    (verdict,) = Scanner().classify([Field(("export", "c7"), values)])

    assert verdict.entity == "postal_address"


@pytest.mark.parametrize("text", NOT_FORMATS)
def test_text_that_only_looks_like_a_format_gives_no_finding(text: str) -> None:
    assert found(text) == []


@pytest.mark.parametrize(("text", "entity"), NOT_AN_ENTITY)
def test_a_format_running_into_a_longer_one_is_not_reported_as_the_shorter(
    text: str,
    entity: str,
) -> None:
    assert entity not in [found_entity for found_entity, _ in found(text)]


@pytest.mark.parametrize(("text", "expected"), MIXED, ids=[m[0] for m in MIXED])
def test_neighbouring_formats_are_each_found(text: str, expected: list[tuple[str, str]]) -> None:
    assert found(text) == expected


@pytest.mark.parametrize(("text", "expected"), MARKED, ids=[m[0] for m in MARKED])
def test_a_finding_carries_its_special_use_mark(
    text: str,
    expected: list[tuple[str, str, str | None]],
) -> None:
    findings = Scanner([Formats()]).scan(text)

    assert [(f.entity, text[f.start : f.end], f.special_use) for f in findings] == expected


def test_a_validated_card_scores_above_a_pattern_only_coordinate_pair() -> None:
    scores = dict(scored(f"card {VISA} at 51.50735, -0.12776"))

    assert scores["payment_card_number"] > scores["geo_coordinates"]
