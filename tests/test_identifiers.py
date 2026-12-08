"""National identity and tax numbers are found by the checks their issuers define."""

from __future__ import annotations

import pytest

from shtum import Field, Scanner


SCANNER = Scanner()
CODICE_FISCALE = "RSSMRA85T10A562S"

# Examples the issuers or their reference pages publish; never a person's number.
FOUND_ALONE = [
    ("736028/5163", "national_id_number"),
    ("12345678Z", "national_id_number"),
    ("X1234567L", "national_id_number"),
    ("AB 12 34 56 C", "national_id_number"),
    ("AB123456C", "national_id_number"),
    (CODICE_FISCALE, "tax_id"),
    ("2 55 08 14 168 025 38", "national_id_number"),
    ("1234567T", "national_id_number"),
    ("1234567FA", "national_id_number"),
    ("131052-308T", "national_id_number"),
    ("15076500565", "national_id_number"),
    ("123.456.789-09", "tax_id"),
    ("2345 6789 0124", "national_id_number"),
    ("ABCPE1234F", "tax_id"),
]
CHECK_BROKEN = [
    "44051401358",
    "736028/5164",
    "12345678A",
    "X1234567T",
    "GB 12 34 56 C",
    CODICE_FISCALE[:-1] + "T",
    "2 55 08 14 168 025 39",
    "1234567A",
    "131052-308U",
    "15076500566",
    "123.456.789-08",
    "2345 6789 0125",
    "ABCCE1234F",
]
NAMED = [
    ("PESEL: 44051401359", "44051401359", "national_id_number"),
    ("rodn\u00e9 \u010d\u00edslo 7360285163", "7360285163", "national_id_number"),
    ("NIR 255081416802538", "255081416802538", "national_id_number"),
    ("Steuer-ID: 86095742719", "86095742719", "tax_id"),
    ("NIF: 123456789", "123456789", "tax_id"),
    ("BSN: 123456782", "123456782", "national_id_number"),
    ("burgerservicenummer 111222333", "111222333", "national_id_number"),
    ("personnummer 811228-9874", "811228-9874", "national_id_number"),
    ("personnummer 19811228-9874", "19811228-9874", "national_id_number"),
    ("CPR 070761-4285", "070761-4285", "national_id_number"),
    ("SIN 046 454 286", "046 454 286", "national_id_number"),
    ("TFN 123 456 782", "123 456 782", "tax_id"),
    ("CPF: 12345678909", "12345678909", "tax_id"),
    ("aadhaar 234567890124", "234567890124", "national_id_number"),
    ("Personalausweisnummer: T22000129", "T22000129", "national_id_number"),
    ("Personalausweisnummer: T220001293", "T220001293", "national_id_number"),
    ("Carta d'identita n. CA00000AA", "CA00000AA", "national_id_number"),
    ("carta d\u2019identit\u00e0 n. CA00000AA", "CA00000AA", "national_id_number"),
    ("Carta d'identita n. AA 0000000", "AA 0000000", "national_id_number"),
    ("Cartao de Cidadao: 00000000 0 ZZ4", "00000000 0 ZZ4", "national_id_number"),
    ("Cart\u00e3o de Cidad\u00e3o: 000000000ZZ4", "000000000ZZ4", "national_id_number"),
]
NAMED_REFUSED = [
    "CPR 320761-4285",
    "personnummer 811328-9874",
    "Personalausweisnummer: T220001294",
    "Personalausweisnummer: C22000129",
    "Cartao de Cidadao: 00000000 0 ZZ3",
]


def found(text: str) -> list[tuple[str, str]]:
    """Each finding's entity and the text it spans."""

    return [(f.entity, text[f.start : f.end]) for f in SCANNER.scan(text)]


@pytest.mark.parametrize(("number", "entity"), FOUND_ALONE)
def test_a_number_its_check_proves_is_found_alone(number: str, entity: str) -> None:
    assert found(f"id {number}.") == [(entity, number)]


@pytest.mark.parametrize("number", CHECK_BROKEN)
def test_a_number_failing_its_check_is_no_identifier(number: str) -> None:
    assert [e for e, _ in found(f"id {number}.") if e in {"national_id_number", "tax_id"}] == []


@pytest.mark.parametrize(("text", "number", "entity"), NAMED)
def test_a_weakly_checked_number_is_found_after_a_word_naming_it(
    text: str,
    number: str,
    entity: str,
) -> None:
    assert found(text) == [(entity, number)]
    assert found(f"ref {number}") == []


def test_a_number_inside_a_longer_run_is_no_finding() -> None:
    assert found("44051401359-7") == []
    assert found("A12345678Z") == []
    assert [e for e, _ in found("card 5234 7891 2345 6789") if e == "national_id_number"] == []


def test_a_column_named_for_a_weakly_checked_number_holds_it() -> None:
    (verdict,) = SCANNER.classify([Field(("staff", "bsn"), ("123456782", "111222333"))])

    assert verdict.entity == "national_id_number"


@pytest.mark.parametrize("text", NAMED_REFUSED)
def test_a_named_number_failing_its_grammar_or_check_is_no_finding(text: str) -> None:
    assert found(text) == []
