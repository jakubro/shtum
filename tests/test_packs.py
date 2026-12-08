"""A language pack holds a language's names, value words and addresses; a scanner reads several."""

from __future__ import annotations

import os
import pickle
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import polars as pl
import pytest

import shtum
from shtum import Field, FieldDetector, Scanner, Signal
from shtum.detectors import FieldNames, Formats


DOCUMENT = Path(__file__).resolve().parents[1] / "docs" / "PACKS.md"
PIN = '[[rules]]\nentity = "pin"\ntier = "weak"\ntokens = ["pin"]\n'
STREETS = "[addresses]\nstreets = ['(?P<type>Lane) \\d{1,3}']\n"
SPANISH = (
    'language = "es"\n[[rules]]\nentity = "username"\ntier = "strong"\n'
    'tokens = ["usuario", "usuario_baja"]\n'
)
PIN_RULE = 'language = "xx"\n' + PIN
LISTED = 'language = "xx"\n' + PIN + "[[values]]\n"
RANGED = 'language = "xx"\n' + PIN + '[[ranges]]\nentity = "pin"\n'
NA, AA, II, MA = chr(0x0928), chr(0x093E), chr(0x0940), chr(0x092E)


def example(tmp_path: Path) -> Path:
    """The pack docs/PACKS.md shows, written out, so the document's own example is what runs."""

    (block,) = re.findall(r"```toml\n(.*?)```", DOCUMENT.read_text(encoding="utf-8"), re.DOTALL)
    pack = tmp_path / "eo.toml"
    pack.write_text(block, encoding="utf-8")

    return pack


def verdicts(scanner: Scanner, table: str, *names: str) -> dict[str, str | None]:
    """Each named field's verdict entity, the fields given as siblings in one table."""

    return {
        verdict.path[-1]: verdict.entity
        for verdict in scanner.classify([Field((table, name)) for name in names])
    }


def positive(signals: list[Signal]) -> set[str]:
    """The entities the signals argue for."""

    return {signal.entity for signal in signals if signal.score > 0}


def found(scanner: Scanner, text: str) -> list[tuple[str, str]]:
    """Each finding's entity and the text it spans."""

    return [(f.entity, text[f.start : f.end]) for f in scanner.scan(text)]


def refusal(tmp_path: Path, body: str) -> str:
    """The message a scanner refuses the pack `body` with, after the path it opens with."""

    pack = tmp_path / "xx.toml"
    pack.write_text(body, encoding="utf-8")

    with pytest.raises(ValueError) as error:
        Scanner(language=pack)

    assert str(error.value).startswith(str(pack))

    return str(error.value).removeprefix(str(pack))


class TestSeveralPacks:
    def test_the_default_scanner_reads_english_alone(self) -> None:
        names = [d.name for d in Scanner().detectors if isinstance(d, FieldDetector)]

        assert names == ["names:en"]

    def test_each_column_is_judged_by_the_pack_that_knows_it(self, tmp_path: Path) -> None:
        pack = tmp_path / "es.toml"
        pack.write_text(SPANISH, encoding="utf-8")
        columns = ("USUARIO_BAJA", "created_by")

        assert verdicts(Scanner(language=("en", pack)), "clientes", *columns) == {
            "USUARIO_BAJA": "username",
            "created_by": "username",
        }
        assert verdicts(Scanner(), "clientes", *columns) == {
            "USUARIO_BAJA": None,
            "created_by": "username",
        }

    def test_a_pack_of_ones_own_brings_its_addresses(self, tmp_path: Path) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text('language = "xx"\n' + PIN + STREETS, encoding="utf-8")

        assert found(Scanner(language=("en", pack)), "go to Lane 12 now") == [
            ("postal_address", "Lane 12"),
        ]
        assert found(Scanner(), "go to Lane 12 now") == []

    def test_a_path_alone_reads_that_pack_alone(self, tmp_path: Path) -> None:
        pack = tmp_path / "es.toml"
        pack.write_text(SPANISH, encoding="utf-8")
        names = [d.name for d in Scanner(language=pack).detectors if isinstance(d, FieldDetector)]

        assert names == ["names:es"]
        assert found(Scanner(language=pack), "17 Larkspur Ave, Millbrook, NY 12545") == []

    @pytest.mark.parametrize("language", [5, ["en", 5], b"en"])
    def test_a_language_that_is_neither_a_code_nor_a_path_is_refused(
        self,
        language: Any,
    ) -> None:
        with pytest.raises(TypeError, match="language"):
            Scanner(language=language)

    def test_an_empty_language_is_refused(self) -> None:
        with pytest.raises(ValueError, match="language"):
            Scanner(language=())

    def test_a_pack_read_twice_names_two_detectors_alike(self) -> None:
        with pytest.raises(ValueError, match="'names:en'"):
            Scanner(language=("en", "en"))

    def test_a_scanner_reading_a_pack_file_survives_pickling(self, tmp_path: Path) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text('language = "xx"\n' + PIN + STREETS, encoding="utf-8")
        scanner = pickle.loads(pickle.dumps(Scanner(language=("en", pack))))

        assert found(scanner, "Lane 12") == [("postal_address", "Lane 12")]

    def test_a_dataframe_finds_a_packs_addresses_as_a_list_does(self, tmp_path: Path) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text(
            'language = "xx"\n' + PIN + STREETS + "precheck = '(?i){types}'\n"
            "[addresses.lists]\ntypes = ['Lane']\n",
            encoding="utf-8",
        )
        scanner = Scanner(language=pack)
        texts = ["Lane 12", "lane 12", "Lanes 12", "nothing"]
        frame = scanner.scan_values(pl.Series(texts))

        assert isinstance(frame, pl.DataFrame)
        assert frame["value_index"].to_list() == [0]
        assert [len(found) for found in scanner.scan_values(texts)] == [1, 0, 0, 0]


class TestTheFormat:
    def test_the_documented_example_reads_as_the_document_says(self, tmp_path: Path) -> None:
        scanner = Scanner(language=example(tmp_path))
        named = verdicts(
            scanner,
            "klientoj",
            "familia_nomo",
            "kliento_familia_nomo",
            "firmao_nomo",
            "dosieronomo",
            "fakturadreso",
        )
        (gender,) = scanner.classify([Field(("klientoj", "c3"), ("vira", "virina", "vira"))])

        assert named == {
            "familia_nomo": "person_name",
            "kliento_familia_nomo": "person_name",
            "firmao_nomo": None,
            "dosieronomo": None,
            "fakturadreso": "postal_address",
        }
        assert gender.entity == "gender"
        assert found(scanner, "Strato Rozoj 14, 10115 Verdurbo") == [
            ("postal_address", "Strato Rozoj 14, 10115 Verdurbo"),
        ]

    @pytest.mark.parametrize(
        ("addresses", "subject"),
        [
            ("colour = 1\n", "colour"),
            ("locality = 'x'\n", "streets"),
            ("streets = []\n", "streets"),
            ("streets = ['{nowhere} 1']\n", "nowhere"),
            ("streets = ['(?=Lane)Lane 1']\n", "(?="),
            ("streets = ['(Lane) \\1']\n", "\\\\1"),
            ("streets = ['(?P<road>Lane) 1']\n", "streets[0]"),
            ("streets = ['Lane (']\n", "streets[0]"),
            ("streets = ['{a}']\n[addresses.patterns]\na = '{a}'\n", "'a'"),
            ("streets = ['{a:upper}']\n[addresses.patterns]\na = 'x'\n", "streets[0]"),
            ("streets = ['x']\npostcodes = ['zip']\n", "zip"),
            ("streets = ['x']\nprecheck = '{a}'\n[addresses.patterns]\na = 'x'\n", "{a}"),
            (
                "streets = ['x']\n[addresses.lists]\na = ['x']\n[addresses.patterns]\na = 'x'\n",
                "'a'",
            ),
            ("streets = ['x']\n[addresses.lists]\nupper = ['x']\n", "'upper'"),
        ],
    )
    def test_a_malformed_address_format_is_refused_naming_the_file_and_the_key(
        self,
        tmp_path: Path,
        addresses: str,
        subject: str,
    ) -> None:
        assert subject in refusal(tmp_path, 'language = "xx"\n' + PIN + "[addresses]\n" + addresses)

    @pytest.mark.parametrize(
        ("body", "subject"),
        [
            ("strip_accents = 1\n", "strip_accents"),
            ("compounds = 'yes'\n", "compounds"),
            ("head_first = 1\n", "head_first"),
            ("folds = [['ae']]\n", "folds"),
            ("folds = [['', 'a']]\n", "folds"),
        ],
    )
    def test_a_malformed_spelling_key_is_refused(
        self,
        tmp_path: Path,
        body: str,
        subject: str,
    ) -> None:
        assert subject in refusal(tmp_path, 'language = "xx"\n' + body + PIN)


class TestSpellingsReadAlike:
    def pack(self, tmp_path: Path, keys: str) -> FieldNames:
        """A pack reading `staatsangehorigkeit` as nationality, with `keys` on top."""

        pack = tmp_path / "de.toml"
        pack.write_text(
            'language = "de"\n' + keys + '[[rules]]\nentity = "nationality"\ntier = "strong"\n'
            'tokens = ["staatsangeh\u00f6rigkeit"]\n',
            encoding="utf-8",
        )

        return FieldNames(pack)

    @pytest.mark.parametrize(
        "name",
        ["Staatsangeh\u00f6rigkeit", "Staatsangehoerigkeit", "STAATSANGEHORIGKEIT"],
    )
    def test_accents_and_folds_read_every_spelling_alike(self, tmp_path: Path, name: str) -> None:
        detector = self.pack(tmp_path, 'strip_accents = true\nfolds = [["oe", "o"]]\n')
        (signal,) = detector.assess(Field(("kunden", name)))

        assert (signal.entity, signal.score) == ("nationality", 0.9)

    def test_without_them_only_the_spelling_written_matches(self, tmp_path: Path) -> None:
        detector = self.pack(tmp_path, "")

        assert detector.assess(Field(("kunden", "Staatsangehoerigkeit"))) == []
        assert detector.assess(Field(("kunden", "Staatsangehorigkeit"))) == []

    def test_value_words_fold_as_names_do(self, tmp_path: Path) -> None:
        pack = tmp_path / "de.toml"
        pack.write_text(
            'language = "de"\nstrip_accents = true\nfolds = [["ae", "a"]]\n'
            + PIN
            + '[[values]]\nentity = "gender"\nsource = "here"\nwords = ["m\u00e4nnlich", "weiblich"]\n',
            encoding="utf-8",
        )
        signals = FieldNames(pack).assess(Field(("t", "c1"), ("maennlich", "weiblich", "MANNLICH")))

        assert [s.entity for s in signals] == ["gender"]


class TestValueShapes:
    BODY = (
        'language = "xx"\n[[rules]]\nentity = "health"\ntier = "strong"\ntokens = ["blood_type"]\n'
        '[[values]]\nentity = "health"\nsource = "here"\nbacks = true\n'
        "patterns = ['(?:A|B|AB|O)[+-]']\n"
    )

    def signals(self, tmp_path: Path, name: str, values: tuple[str, ...]) -> list[tuple[str, str]]:
        """Each signal's entity and detail for a field `name` holding `values`."""

        pack = tmp_path / "xx.toml"
        pack.write_text(self.BODY, encoding="utf-8")

        return [(s.entity, s.detail) for s in FieldNames(pack).assess(Field(("t", name), values))]

    def test_a_value_written_in_a_shape_counts_as_a_word_of_its_list(self, tmp_path: Path) -> None:
        assert self.signals(tmp_path, "blood_type", ("A+", "O-", "AB+")) == [
            ("health", "blood_type token"),
            ("health", "values: health words"),
        ]

    def test_values_outside_the_shapes_back_nothing(self, tmp_path: Path) -> None:
        assert self.signals(tmp_path, "blood_type", ("A+B", "O", "type AB")) == [
            ("health", "blood_type token"),
        ]

    @pytest.mark.parametrize(
        ("patterns", "subject"),
        [
            ("['(?=A)A']", "(?="),
            ("['A(']", "patterns[0]"),
        ],
    )
    def test_a_shape_outside_re2_is_refused(
        self,
        tmp_path: Path,
        patterns: str,
        subject: str,
    ) -> None:
        body = (
            'language = "xx"\n'
            + PIN
            + f'[[values]]\nentity = "pin"\nsource = "here"\npatterns = {patterns}\n'
        )

        assert subject in refusal(tmp_path, body)


class TestCompounds:
    BODY = (
        'language = "de"\n[heads]\nthings = ["firmen", "datei"]\n'
        '[[rules]]\nentity = "person_name"\ntier = "strong"\ntokens = ["nachname"]\n'
        '[[rules]]\nentity = "person_name"\ntier = "weak"\ntokens = ["name"]\nnot_after = "things"\n'
        '[[rules]]\nentity = "postal_address"\ntier = "strong"\ntokens = ["adresse"]\n'
        '[[rules]]\nentity = "tax_id"\ntier = "strong"\ntokens = ["steuer_nummer"]\n'
    )

    def entities(self, tmp_path: Path, name: str, *, compounds: bool) -> dict[str, float]:
        """Each entity `name` signals and its score, with or without compound splitting."""

        pack = tmp_path / "de.toml"
        pack.write_text(f"compounds = {str(compounds).lower()}\n" + self.BODY, encoding="utf-8")

        return {s.entity: s.score for s in FieldNames(pack).assess(Field(("kunden", name)))}

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("Kundennachname", {"person_name": 0.9}),
            ("Rechnungsadresse", {"postal_address": 0.9}),
            ("Kundensteuernummer", {"tax_id": 0.9}),
            ("Firmenname", {"person_name": -0.9}),
            ("Dateiname", {"person_name": -0.9}),
        ],
    )
    def test_a_compound_is_read_by_the_words_it_ends_in(
        self,
        tmp_path: Path,
        name: str,
        expected: dict[str, float],
    ) -> None:
        assert self.entities(tmp_path, name, compounds=True) == expected
        assert self.entities(tmp_path, name, compounds=False) == {}

    @pytest.mark.parametrize("name", ["Nachnamen", "Adressen", "Xadresse"])
    def test_a_word_no_split_reads_stays_whole(self, tmp_path: Path, name: str) -> None:
        assert self.entities(tmp_path, name, compounds=True) == {}


class TestHeadFirst:
    BODY = (
        'language = "fr"\nholders = ["client"]\nqualifiers = ["numero"]\n'
        '[heads]\nthings = ["entreprise", "produits"]\n'
        '[[rules]]\nentity = "person_name"\ntier = "weak"\ntokens = ["nom"]\n'
        'not_after = "things"\nnot_in_table = "things"\n'
        '[[rules]]\nentity = "date_of_birth"\ntier = "strong"\ntokens = ["date_de_naissance"]\n'
        '[[rules]]\nentity = "phone_number"\ntier = "strong"\ntokens = ["telephone"]\n'
    )

    def entities(self, tmp_path: Path, path: tuple[str, ...], *, head_first: bool) -> dict:
        """Each entity the field at `path` signals and its score, read head first or not."""

        pack = tmp_path / "fr.toml"
        pack.write_text(f"head_first = {str(head_first).lower()}\n" + self.BODY, encoding="utf-8")

        return {s.entity: s.score for s in FieldNames(pack).assess(Field(path))}

    @pytest.mark.parametrize(
        ("name", "expected"),
        [
            ("date_de_naissance_client", {"date_of_birth": 0.9}),
            ("telephone_client", {"phone_number": 0.9}),
            ("nom_entreprise", {"person_name": -0.9}),
            ("numero_telephone", {"phone_number": 0.9}),
            ("tbl_telephone_client", {"phone_number": 0.9}),
            ("client_telephone", {"phone_number": 0.9}),
            ("entreprise_telephone", {}),
        ],
    )
    def test_a_run_counts_at_the_start_and_a_veto_reads_the_word_after_it(
        self,
        tmp_path: Path,
        name: str,
        expected: dict[str, float],
    ) -> None:
        assert self.entities(tmp_path, ("clients", name), head_first=True) == expected

    @pytest.mark.parametrize("name", ["date_de_naissance_client", "telephone_client"])
    def test_read_from_the_first_word_to_the_last_the_run_is_missed(
        self,
        tmp_path: Path,
        name: str,
    ) -> None:
        assert self.entities(tmp_path, ("clients", name), head_first=False) == {}

    def test_a_table_is_named_by_the_first_word_of_its_own_name(self, tmp_path: Path) -> None:
        path = ("public.produits_vendus", "nom")

        assert self.entities(tmp_path, path, head_first=True) == {"person_name": -0.9}
        assert self.entities(tmp_path, path, head_first=False) == {"person_name": 0.4}


class TestAddressFormats:
    def test_the_english_formats_are_found_with_the_english_pack_named(self) -> None:
        text = "ship to 17 Larkspur Ave, Millbrook, NY 12545, USA"

        assert Formats("en").detect([text]) == Formats().detect([text])
        assert [f.entity for f in Formats(("en",)).detect([text])[0]] == ["postal_address"]

    def test_a_pack_without_addresses_finds_none(self, tmp_path: Path) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text('language = "xx"\n' + PIN, encoding="utf-8")

        assert Formats(pack).detect(["17 Larkspur Ave, Millbrook, NY 12545", "LS6 2AB"]) == [[], []]

    def test_a_type_running_on_into_a_word_is_no_street(self, tmp_path: Path) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text(
            'language = "xx"\n'
            + PIN
            + "[addresses]\nstreets = ['\\d{1,3} {proper} (?P<type>Way)']\n"
            "[addresses.patterns]\nproper = '{upper}{lower}+'\n",
            encoding="utf-8",
        )
        formats = Formats(pack)

        assert [f.entity for f in formats.detect(["12 \u00c9toile Way"])[0]] == ["postal_address"]
        assert formats.detect(["12 Etoile Wayside"]) == [[]]

    def test_a_locality_extends_a_street_and_a_postcode_stands_alone(self, tmp_path: Path) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text(
            'language = "xx"\n' + PIN + "[addresses]\nstreets = ['Lane \\d{1,3}']\n"
            "locality = ', {code} {upper}{lower}+'\npostcodes = ['code']\n"
            "[addresses.patterns]\ncode = '\\d{4} [A-Z]{2}'\n",
            encoding="utf-8",
        )
        (found,) = Formats(pack).detect(["Lane 12, 1015 CJ Ostrava; 2040 AB"])

        assert [(f.entity, f.start, f.end) for f in found] == [
            ("postal_address", 0, 24),
            ("postal_code", 9, 16),
            ("postal_code", 26, 33),
        ]


class TestPacksAreData:
    @pytest.mark.parametrize(
        "name",
        ["pin_nr", "pinnummer", "kundepin", "pin_kod", "pin_3", "pin4", "kunde_pin_nr_kod"],
    )
    def test_abbreviations_holders_and_qualifiers_come_from_the_pack(
        self,
        tmp_path: Path,
        name: str,
    ) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text(
            'language = "xx"\nholders = ["kunde"]\nqualifiers = ["kod"]\n\n'
            '[abbreviations]\nnr = "nummer"\n\n'
            '[[rules]]\nentity = "pin"\ntier = "strong"\ntokens = ["pin", "pin_nummer"]\n',
            encoding="utf-8",
        )

        assert positive(FieldNames(pack).assess(Field(path=(name,)))) == {"pin"}

    def test_a_run_two_entities_list_signals_both(self, tmp_path: Path) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text(
            PIN_RULE + PIN.replace('"pin"\nt', '"password"\nt'),
            encoding="utf-8",
        )

        assert FieldNames(pack).assess(Field(path=("card_pin",))) == [
            Signal("password", 0.4, "names:xx", "pin token"),
            Signal("pin", 0.4, "names:xx", "pin token"),
        ]

    @pytest.mark.parametrize(
        ("name", "run"),
        [
            ("userIDs", "user_ids"),
            ("customerSSNsCount", "customer_ssns_count"),
            ("SSN", "ssn"),
            ("IPv4Address", "ipv4_address"),
            ("ABTest", "ab_test"),
            ("HTTPServer", "http_server"),
        ],
    )
    def test_a_plural_acronym_stays_one_word(self, tmp_path: Path, name: str, run: str) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text(PIN_RULE.replace('["pin"]', f'["{run}"]'), encoding="utf-8")

        assert positive(FieldNames(pack).assess(Field(path=(name,)))) == {"pin"}

    def test_a_run_ending_a_longer_name_is_not_the_whole_name(self, tmp_path: Path) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text(PIN_RULE + 'position = "end-of-longer"\n', encoding="utf-8")
        detector = FieldNames(pack)

        assert positive(detector.assess(Field(path=("card_pin",)))) == {"pin"}
        assert detector.assess(Field(path=("pin",))) == []

    def test_a_run_of_several_words_lowers_wherever_it_stands(self, tmp_path: Path) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text(
            PIN_RULE.replace('"weak"', '"lowers"').replace('["pin"]', '["fiscal_year"]')
            + 'position = "anywhere"\n',
            encoding="utf-8",
        )
        detector = FieldNames(pack)

        assert detector.assess(Field(path=("prior_fiscal_year_code",))) == [
            Signal("pin", -0.9, "names:xx", "fiscal_year token"),
        ]
        assert detector.assess(Field(path=("year_fiscal_code",))) == []

    def test_a_vowel_sign_is_part_of_its_word(self, tmp_path: Path) -> None:
        name, neem = NA + AA + MA, NA + II + MA
        pack = tmp_path / "hi.toml"
        pack.write_text(
            f'language = "hi"\n[heads]\nthings = ["{NA}{AA}"]\n'
            f'[[rules]]\nentity = "person_name"\ntier = "weak"\ntokens = ["{name}"]\n',
            encoding="utf-8",
        )
        detector = FieldNames(pack)

        assert positive(detector.assess(Field(path=(name,)))) == {"person_name"}
        assert detector.assess(Field(path=(neem,))) == []

    def test_a_language_code_names_a_shipped_pack_and_nothing_else(self, tmp_path: Path) -> None:
        (tmp_path / "zz.toml").write_text(PIN_RULE, encoding="utf-8")
        outside = str(tmp_path / "zz")

        for code in (outside, "../../taxonomy/entities", "en.toml", "xx"):
            with pytest.raises(ValueError, match=re.escape(repr(code))):
                FieldNames(code)

        with pytest.raises(ValueError, match="'xx'"):
            Scanner(language="xx")

    @pytest.mark.parametrize(
        ("pack", "name", "entity"),
        [
            pytest.param("Path(sys.argv[1])", "Strasse", "postal_address", id="a pack file"),
            pytest.param("'de'", "Vorname", "person_name", id="a shipped pack"),
        ],
    )
    def test_a_pack_reads_as_utf8_whatever_the_locale(
        self,
        tmp_path: Path,
        pack: str,
        name: str,
        entity: str,
    ) -> None:
        file = tmp_path / "de.toml"
        file.write_text(
            'language = "de"\n[[rules]]\nentity = "postal_address"\ntier = "strong"\n'
            'tokens = ["stra' + chr(0xDF) + 'e"]\n',
            encoding="utf-8",
        )
        script = (
            "import sys\n"
            "from pathlib import Path\n"
            "from shtum import Field\n"
            "from shtum.detectors import FieldNames\n"
            f"print(FieldNames({pack}).assess(Field(({name!r},))))\n"
        )
        ascii_locale = {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
        result = subprocess.run(
            [sys.executable, "-c", script, str(file)],
            env={
                **os.environ,
                **ascii_locale,
                "PYTHONPATH": str(Path(shtum.__file__).resolve().parents[1]),
            },
            capture_output=True,
            text=True,
            check=True,
        )

        assert entity in result.stdout

    @pytest.mark.parametrize(
        ("body", "field"),
        [
            ("language = \n", "TOML"),
            ("[[rules]]\n", "language"),
            ('language = "xx"\nrules = []\n', "rules"),
            ('language = ""\n' + PIN, "language"),
            ("language = 1\n" + PIN, "language"),
            (
                PIN_RULE + "colour = 1\n",
                "colour",
            ),
            (
                'language = "xx"\ncolour = 1\n' + PIN,
                "colour",
            ),
            ('language = "xx"\nrules = [1]\n', "rules[0]"),
            (PIN_RULE.replace('tier = "weak"\n', ""), "tier"),
            (
                PIN_RULE.replace('"pin"\nt', '""\nt'),
                "entity",
            ),
            (PIN_RULE.replace('"weak"', '"huge"'), "tier"),
            (
                PIN_RULE + 'position = "middle"\n',
                "position",
            ),
            (PIN_RULE.replace('["pin"]', '"pin"'), "tokens"),
            (PIN_RULE.replace('["pin"]', "[]"), "tokens"),
            (PIN_RULE.replace('["pin"]', "[5]"), "tokens"),
            (
                PIN_RULE.replace('["pin"]', '["--"]'),
                "tokens",
            ),
            (
                PIN_RULE + 'not_after = "things"\n',
                "not_after",
            ),
            (
                PIN_RULE + 'not_in_table = 5\n[heads]\nthings = ["firm"]\n',
                "not_in_table",
            ),
            (PIN_RULE + PIN, "pin"),
            (
                PIN_RULE
                + 'position = "whole"\n'
                + PIN
                + 'position = "end-of-longer"\n'
                + PIN
                + 'position = "whole"\n',
                "pin",
            ),
            (
                PIN_RULE
                + 'position = "anywhere"\nnot_after = "things"\n[heads]\nthings = ["firm"]\n',
                "not_after",
            ),
            (
                PIN_RULE
                + 'position = "anywhere"\nnot_in_table = "things"\n'
                + '[heads]\nthings = ["firm"]\n',
                "not_in_table",
            ),
            (PIN_RULE + PIN + 'position = "whole"\n', "pin"),
            (
                PIN_RULE + 'position = "whole"\nnot_after = "things"\n[heads]\nthings = ["firm"]\n',
                "not_after",
            ),
            (
                PIN_RULE
                + 'position = "end-of-longer"\nnot_in_table = "things"\n'
                + '[heads]\nthings = ["firm"]\n',
                "not_in_table",
            ),
            (
                PIN_RULE.replace('["pin"]', '["pin_code"]') + PIN.replace('["pin"]', '["PinCode"]'),
                "pin_code",
            ),
            ('language = "xx"\nheads = 1\n' + PIN, "heads"),
            (PIN_RULE + '[heads]\nthings = "firm"\n', "things"),
            (PIN_RULE + '[heads]\nthings = [""]\n', "things"),
            (
                PIN_RULE + '[heads]\nthings = ["trade_union"]\n',
                "trade_union",
            ),
            ('language = "xx"\nsiblings = 1\n' + PIN, "siblings"),
            ('language = "xx"\nabbreviations = 1\n' + PIN, "abbreviations"),
            (
                PIN_RULE + "[abbreviations]\nnr = 5\n",
                "nr",
            ),
            (
                PIN_RULE + '[abbreviations]\nnr = "--"\n',
                "nr",
            ),
            (
                PIN_RULE + '[abbreviations]\npin_nr = "pin number"\n',
                "pin_nr",
            ),
            ('language = "xx"\nholders = "kunde"\n' + PIN, "holders"),
            (
                'language = "xx"\nholders = ["kunde_nr"]\n' + PIN,
                "kunde_nr",
            ),
            (
                'language = "xx"\nqualifiers = [""]\n' + PIN,
                "qualifiers",
            ),
            ('language = "xx"\nvalues = 1\n' + PIN, "values"),
            (LISTED + 'entity = "pin"\nwords = ["tulip"]\n', "source"),
            (
                LISTED + 'entity = "pin"\nsource = "here"\nwords = []\n',
                "words",
            ),
            (
                LISTED + 'entity = "pin"\nsource = "here"\nwords = ["--"]\n',
                "words",
            ),
            (
                LISTED + 'entity = "pin"\nsource = "here"\nwords = ["tulip"]\nbacks = "yes"\n',
                "backs",
            ),
            (
                LISTED + 'entity = "pin"\nsource = "here"\nwords = ["tulip"]\nalso = ["--"]\n',
                "also",
            ),
            (
                LISTED + 'entity = "age"\nsource = "here"\nwords = ["tulip"]\nbacks = true\n',
                "age",
            ),
            (
                RANGED + 'low = "a"\nhigh = 9\ndecimals = 0\n',
                "low",
            ),
            (
                PIN_RULE + '[[ranges]]\nentity = "age"\nlow = 0\nhigh = 9\ndecimals = 0\n',
                "age",
            ),
            (
                RANGED + "low = 9\nhigh = 1\ndecimals = 0\n",
                "high",
            ),
            (
                RANGED + "low = 1\nhigh = 9\ndecimals = -1\n",
                "decimals",
            ),
            (PIN_RULE + "[siblings]\npin = [1]\n", "pin"),
            (
                PIN_RULE + '[siblings]\npin = ["email_address"]\n',
                "email_address",
            ),
        ],
    )
    def test_a_malformed_pack_is_refused_naming_the_file_and_the_rule(
        self,
        tmp_path: Path,
        body: str,
        field: str,
    ) -> None:
        pack = tmp_path / "xx.toml"
        pack.write_text(body, encoding="utf-8")

        with pytest.raises(ValueError) as error:
            FieldNames(pack)

        assert str(error.value).startswith(str(pack))
        assert field in str(error.value).removeprefix(str(pack))
