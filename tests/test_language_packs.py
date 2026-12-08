"""Each shipped language pack reads its language's column names, value words and addresses."""

from __future__ import annotations

from dataclasses import dataclass, field

import pytest

from shtum import Field, Scanner


@dataclass(frozen=True)
class Language:
    """What a pack is expected to read, written by hand."""

    table: str
    names: dict[str, str | None]
    gender_words: tuple[str, ...]
    addresses: tuple[str, ...]
    not_addresses: tuple[str, ...] = ()
    english_reads_none: tuple[str, ...] = ()
    postcodes: dict[str, tuple[str, ...]] = field(default_factory=dict)
    postcode_column: tuple[str, tuple[str, ...]] | None = None


LANGUAGES = {
    "de": Language(
        table="kunden",
        names={
            "Vorname": "person_name",
            "Nachname": "person_name",
            "Kundenname": "person_name",
            "Geburtsdatum": "date_of_birth",
            "Kundennachname": "person_name",
            "Rechnungsadresse": "postal_address",
            "Strasse": "postal_address",
            "Stra\u00dfe": "postal_address",
            "Geschlecht": "gender",
            "Staatsangeh\u00f6rigkeit": "nationality",
            "Staatsangehoerigkeit": "nationality",
            "PLZ": "postal_code",
            "Firmenname": None,
            "Dateiname": None,
            "Produktname": None,
        },
        gender_words=("m\u00e4nnlich", "weiblich", "divers"),
        addresses=(
            "Lindenweg 14, 80331 M\u00fcnchen",
            "Hauptstra\u00dfe 5, 1010 Wien",
            "Bahnhofstrasse 12, 8001 Z\u00fcrich",
            "Am Markt 3, 3011 Bern",
        ),
        not_addresses=("8001", "1010", "Spring 2024", "Lindenweg"),
        english_reads_none=("Vorname", "Nachname", "Geburtsdatum", "PLZ", "Strasse", "Geschlecht"),
    ),
    "fr": Language(
        table="clients",
        names={
            "prenom": "person_name",
            "pr\u00e9nom": "person_name",
            "nom_de_famille": "person_name",
            "date_de_naissance": "date_of_birth",
            "adresse_postale": "postal_address",
            "lieu_de_naissance": "postal_address",
            "sexe": "gender",
            "nationalit\u00e9": "nationality",
            "nationalite": "nationality",
            "code_postal": "postal_code",
            "nom_entreprise": None,
            "nom_fichier": None,
            "nom_produit": None,
        },
        gender_words=("masculin", "f\u00e9minin", "homme", "femme"),
        addresses=(
            "12 rue des Lilas, 69003 Lyon",
            "Rue de la Loi 16, 1000 Bruxelles",
            "Rue du Rh\u00f4ne 8, 1204 Gen\u00e8ve",
            "2 rue Notre-Dame, L-2240 Luxembourg",
        ),
        not_addresses=("1000", "69003", "Spring 2024", "rue des Lilas"),
        english_reads_none=("prenom", "nom_de_famille", "date_de_naissance", "sexe", "code_postal"),
    ),
    "es": Language(
        table="clientes",
        names={
            "nombre_completo": "person_name",
            "apellidos": "person_name",
            "primer_apellido": "person_name",
            "fecha_nacimiento": "date_of_birth",
            "fecha_de_nacimiento": "date_of_birth",
            "direccion_postal": "postal_address",
            "direcci\u00f3n": "postal_address",
            "direccion": "postal_address",
            "sexo": "gender",
            "nacionalidad": "nationality",
            "codigo_postal": "postal_code",
            "nombre_empresa": None,
            "nombre_archivo": None,
            "nombre_producto": None,
        },
        gender_words=("masculino", "femenino", "hombre", "mujer"),
        addresses=(
            "Calle Mayor 14, 28013 Madrid",
            "Avenida Paseo de la Reforma 222, Col. Ju\u00e1rez, 06600 Ciudad de M\u00e9xico",
            "Avenida Corrientes 1234, C1043AAZ Buenos Aires",
        ),
        not_addresses=("28013", "06600", "Spring 2024", "Calle Mayor"),
        english_reads_none=("apellidos", "fecha_nacimiento", "direccion", "sexo", "codigo_postal"),
    ),
    "pt": Language(
        table="clientes",
        names={
            "nome_completo": "person_name",
            "sobrenome": "person_name",
            "primeiro_nome": "person_name",
            "data_nascimento": "date_of_birth",
            "data_de_nascimento": "date_of_birth",
            "endereco_residencial": "postal_address",
            "endere\u00e7o": "postal_address",
            "endereco": "postal_address",
            "morada": "postal_address",
            "sexo": "gender",
            "cep": "postal_code",
            "nome_empresa": None,
            "nome_arquivo": None,
            "nome_produto": None,
        },
        gender_words=("masculino", "feminino"),
        addresses=(
            "Rua das Flores 120, 4050-262 Porto",
            "Avenida Paulista 1578, S\u00e3o Paulo - SP, 01310-100",
        ),
        not_addresses=("01310-100", "4050-262", "Spring 2024", "Rua das Flores"),
        english_reads_none=("sobrenome", "data_nascimento", "endereco", "morada", "sexo"),
    ),
    "it": Language(
        table="clienti",
        names={
            "cognome": "person_name",
            "nome_completo": "person_name",
            "nominativo": "person_name",
            "data_di_nascita": "date_of_birth",
            "luogo_di_nascita": "postal_address",
            "indirizzo_residenza": "postal_address",
            "nazionalit\u00e0": "nationality",
            "nazionalita": "nationality",
            "sesso": "gender",
            "indirizzo": "postal_address",
            "cap": "postal_code",
            "nome_azienda": None,
            "nome_file": None,
            "nome_prodotto": None,
        },
        gender_words=("maschio", "femmina", "uomo", "donna"),
        addresses=(
            "Via Garibaldi 21, 10122 Torino",
            "Via Nassa 5, 6900 Lugano",
        ),
        not_addresses=("6900", "10122", "Spring 2024", "Via Garibaldi"),
        english_reads_none=("cognome", "data_di_nascita", "indirizzo", "sesso", "nominativo"),
    ),
    "nl": Language(
        table="klanten",
        names={
            "voornaam": "person_name",
            "achternaam": "person_name",
            "tussenvoegsel": "person_name",
            "geboortedatum": "date_of_birth",
            "klantachternaam": "person_name",
            "factuuradres": "postal_address",
            "straatnaam": "postal_address",
            "geslacht": "gender",
            "nationaliteit": "nationality",
            "postcode": "postal_code",
            "bedrijfsnaam": None,
            "bestandsnaam": None,
            "productnaam": None,
        },
        gender_words=("man", "vrouw"),
        addresses=(
            "Keizersgracht 123, 1015 CJ Amsterdam",
            "Kerkstraat 5, 2000 Antwerpen",
            "Laan van Meerdervoort 50, 2517 AK Den Haag",
        ),
        not_addresses=("2000", "Spring 2024", "Keizersgracht"),
        english_reads_none=("voornaam", "achternaam", "geboortedatum", "geslacht", "tussenvoegsel"),
        postcodes={"1015 CJ": ("1015 CJ",), "Postcode 2517 AK, Den Haag": ("2517 AK",)},
    ),
    "pl": Language(
        table="klienci",
        names={
            "imie": "person_name",
            "imi\u0119": "person_name",
            "nazwisko": "person_name",
            "data_urodzenia": "date_of_birth",
            "miejsce_urodzenia": "postal_address",
            "adres_zamieszkania": "postal_address",
            "p\u0142e\u0107": "gender",
            "plec": "gender",
            "obywatelstwo": "nationality",
            "ulica": "postal_address",
            "kod_pocztowy": "postal_code",
            "nazwa_firmy": None,
            "nazwa_pliku": None,
            "nazwa_produktu": None,
        },
        gender_words=("m\u0119\u017cczyzna", "kobieta"),
        addresses=("ul. D\u0142uga 5, 00-238 Warszawa", "D\u0142uga 5, 00-238 Warszawa"),
        not_addresses=("00-238", "Spring 2024", "ul. D\u0142uga"),
        english_reads_none=("imie", "nazwisko", "data_urodzenia", "plec", "ulica"),
        postcode_column=("kod_pocztowy", ("00-238", "31-042", "80-831")),
    ),
    "cs": Language(
        table="zakaznici",
        names={
            "jmeno": "person_name",
            "jm\u00e9no": "person_name",
            "prijmeni": "person_name",
            "p\u0159\u00edjmen\u00ed": "person_name",
            "datum_narozeni": "date_of_birth",
            "misto_narozeni": "postal_address",
            "adresa_bydliste": "postal_address",
            "pohlavi": "gender",
            "statni_obcanstvi": "nationality",
            "psc": "postal_code",
            "nazev_firmy": None,
            "nazev_souboru": None,
            "nazev_produktu": None,
        },
        gender_words=("mu\u017e", "\u017eena"),
        addresses=(
            "Vinohradsk\u00e1 12, 120 00 Praha 2",
            "n\u00e1m\u011bst\u00ed M\u00edru 5, 120 00 Praha 2",
        ),
        not_addresses=("120 00", "Spring 2024", "Vinohradsk\u00e1 12"),
        english_reads_none=("jmeno", "prijmeni", "datum_narozeni", "pohlavi", "psc"),
        postcode_column=("psc", ("120 00", "602 00", "110 00")),
    ),
    "sk": Language(
        table="zakaznici",
        names={
            "meno": "person_name",
            "priezvisko": "person_name",
            "rodne_priezvisko": "person_name",
            "datum_narodenia": "date_of_birth",
            "miesto_narodenia": "postal_address",
            "adresa_trvaleho_pobytu": "postal_address",
            "\u0161t\u00e1tna_pr\u00edslu\u0161nos\u0165": "nationality",
            "statna_prislusnost": "nationality",
            "pohlavie": "gender",
            "ob\u010dianstvo": "nationality",
            "psc": "postal_code",
            "nazov_firmy": None,
            "nazov_suboru": None,
            "nazov_produktu": None,
        },
        gender_words=("mu\u017e", "\u017eena"),
        addresses=("Obchodn\u00e1 7, 811 06 Bratislava", "n\u00e1mestie SNP 12, 811 06 Bratislava"),
        not_addresses=("811 06", "Spring 2024", "Obchodn\u00e1 7"),
        english_reads_none=("meno", "priezvisko", "datum_narodenia", "pohlavie", "psc"),
        postcode_column=("psc", ("811 06", "040 01", "949 01")),
    ),
}


@pytest.fixture(scope="module", params=sorted(LANGUAGES))
def language(request: pytest.FixtureRequest) -> tuple[str, Language, Scanner]:
    """One shipped pack's expectations and a scanner reading it beside English."""

    return request.param, LANGUAGES[request.param], Scanner(language=("en", request.param))


def test_each_column_name_reads_as_its_entity(language: tuple[str, Language, Scanner]) -> None:
    _, case, scanner = language
    verdicts = scanner.classify([Field((case.table, name)) for name in case.names])

    assert {v.path[-1]: v.entity for v in verdicts} == case.names


def test_a_column_of_gender_words_holds_gender(language: tuple[str, Language, Scanner]) -> None:
    _, case, scanner = language
    values = (*case.gender_words, case.gender_words[0])
    (verdict,) = scanner.classify([Field((case.table, "c3"), values)])

    assert verdict.entity == "gender"


def test_an_address_of_its_countries_is_found_whole(
    language: tuple[str, Language, Scanner],
) -> None:
    _, case, scanner = language

    for text in case.addresses:
        assert [(f.entity, text[f.start : f.end]) for f in scanner.scan(text)] == [
            ("postal_address", text),
        ]


def test_a_bare_number_or_a_word_is_no_address(language: tuple[str, Language, Scanner]) -> None:
    _, case, scanner = language

    assert {text: scanner.scan(text) for text in case.not_addresses} == {
        text: [] for text in case.not_addresses
    }


@pytest.mark.parametrize("code", sorted(c for c, case in LANGUAGES.items() if case.postcodes))
def test_a_postcode_of_a_shape_nothing_else_has_is_found_alone(code: str) -> None:
    scanner = Scanner(language=("en", code))
    found = {
        text: tuple(text[f.start : f.end] for f in scanner.scan(text) if f.entity == "postal_code")
        for text in LANGUAGES[code].postcodes
    }

    assert found == LANGUAGES[code].postcodes


@pytest.mark.parametrize(
    "code",
    sorted(c for c, case in LANGUAGES.items() if case.postcode_column),
)
def test_a_postcode_found_only_by_its_column_name_holds_postal_codes(code: str) -> None:
    case = LANGUAGES[code]
    assert case.postcode_column is not None
    name, values = case.postcode_column
    scanner = Scanner(language=("en", code))
    (verdict,) = scanner.classify([Field((case.table, name), values)])

    assert verdict.entity == "postal_code"
    assert {value: scanner.scan(value) for value in values} == {value: [] for value in values}


def test_without_the_pack_its_names_are_read_as_before(
    language: tuple[str, Language, Scanner],
) -> None:
    _, case, _ = language
    names = case.english_reads_none
    english = {
        v.path[-1]: v.entity for v in Scanner().classify([Field((case.table, n)) for n in names])
    }

    assert english == dict.fromkeys(names)


def test_a_word_two_packs_read_alike_counts_once(language: tuple[str, Language, Scanner]) -> None:
    _, _, scanner = language
    english = Scanner().classify([Field(("models", "name"))])
    both = scanner.classify([Field(("models", "name"))])

    assert [(v.entity, v.score) for v in both] == [(v.entity, v.score) for v in english]
