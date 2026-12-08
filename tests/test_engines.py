"""A polars or pyarrow column runs the built-in patterns in its engine; findings equal Python's."""

from __future__ import annotations

import base64
import random
import re
import string
import sys
import tomllib
import unicodedata
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import polars as pl
import pyarrow as pa
import pytest
from hypothesis import given
from hypothesis import strategies as st

from shtum import Finding, Scanner
from shtum.detectors import Credentials, Formats, Rules
from shtum.detectors._engines import Column
from shtum.detectors.rules._dialects import python_pattern
from ._builders import CORPUS, TAXONOMY, accented_key, corpus, key, pick, rule
from ._examples import example
from .eval._synthetic import synthetic_strings


ENGINES = ("polars", "pyarrow")
SERIES: dict[str, Callable[[list[str]], Any]] = {
    "polars": pl.Series,
    "pyarrow": lambda texts: pa.chunked_array([texts], pa.string()),
}
DIGITS = string.digits + "".join(chr(0x0660 + n) for n in range(10)) + chr(0xFF13) + chr(0x1D7D8)
KELVIN, LONG_S = chr(0x212A), chr(0x17F)


def segment(text: str) -> str:
    """`text` as one unpadded base64url segment of a JSON web token."""

    return base64.urlsafe_b64encode(text.encode()).rstrip(b"=").decode()


TRICKY = [
    "SSN "
    + "".join(chr(0x0660 + int(c)) if c.isdigit() else c for c in "536-90-4417")
    + " on file",
    "call (312) 555-0142 or +44 7700 900123 today",
    "card 4111 1111 1111 1111, ref 4111-1111-1111-1111",
    "IBAN DE89 3704 0044 0532 0130 00 and GB82WEST12345698765432",
    "hosts 192.0.2.17, fe80::1, addr:2001:db8::8a2e:370:7334 and 02:1a:2b:3c:4d:5e",
    "site 51.50735, -0.12776 or 51.50735" + chr(0xB0) + " N, 0.12776" + chr(0xB0) + " W",
    "mail zo" + chr(0xEB) + "@example.org or ada@example.com.",
    "postgres://admin:" + "pw" + "@db.example.com/x and https://example.com/?Pass" + "Word=x1",
    "-----BEGIN " + "PRIVATE KEY-----\n" + "A" * 64 + "\n-----END " + "PRIVATE KEY-----",
    "$2" + "b$12$" + "x" * 53 + " and {SSHA}" + "y" * 20,
    "token " + ".".join(segment(part) for part in ('{"alg":"HS256"}', '{"sub":"1"}', "sig")),
    "ship to 17 Larkspur Ave, Millbrook, NY 12545 or 4 Quarry Lane, Leeds",
    "postcodes LS6 2AB and M5V 3L9",
    "lots 17 Larkspur Ave_, 18 Larkspur Ave" + chr(0x301) + " and 19 Larkspur Ave" + chr(0x200D),
    "Personalausweisnummer: LC1F2G3HJ",
    "codice fiscale RSSMRAURTMLARSNL on file",
    "phone " + chr(0xFF0B) + "44 20 7946 0958",
]
PLANTED = [
    {"us_ssn"},
    {"phone_number"},
    {"payment_card_number"},
    {"iban"},
    {"ip_address", "mac_address"},
    {"geo_coordinates"},
    {"email_address"},
    {"password"},
    {"private_key"},
    {"password_hash"},
    {"jwt"},
    {"postal_address"},
    {"postal_code"},
    {"postal_address"},
    {"national_id_number"},
    {"tax_id"},
    {"phone_number"},
]


def scan_both(scanner: Scanner, texts: list[str], engine: str) -> tuple[Any, Any]:
    """Findings of `texts` as a list and as a series of `engine`'s library, as frame rows."""

    listed = [
        (index, f.entity, f.start, f.end, f.score, f.detector)
        for index, found in enumerate(scanner.scan_values(texts))
        for f in found
    ]
    frame = scanner.scan_values(SERIES[engine](texts))
    columns = ["value_index", "entity", "start", "end", "score", "detector"]
    rows = (
        frame.select(columns).rows()
        if isinstance(frame, pl.DataFrame)
        else [tuple(r[c] for c in columns) for r in frame.to_pylist()]
    )

    return listed, rows


@pytest.mark.parametrize("engine", ENGINES)
class TestSameFindings:
    def test_every_vendored_rule_finds_the_same_in_the_engine(self, engine: str) -> None:
        rules = tomllib.loads((CORPUS / "rules.toml").read_text(encoding="utf-8"))["rules"]
        texts = []

        for spec in rules:
            rng = random.Random(spec["id"])
            shape = python_pattern(re.sub(r"\(\?[a-zA-Z-]+\)", "", spec["regex"]))
            keyword = spec["keywords"][0]

            for _ in range(3):
                text = example(shape, rng)
                texts += [f"{keyword} = {text}", f"{keyword}={chr(0xE9)}{text}{chr(0xE9)}"]
                texts += [f"{keyword}\v{text}\v", f"{keyword.upper()}: {text}{chr(0xA0)}"]

        detector = Rules()

        assert detector._detect_in(Column(texts, engine)) == detector.detect(texts)
        assert sum(map(len, detector.detect(texts))) > 1000

    def test_every_character_lowered_into_ascii_opens_the_keyword_it_writes(
        self,
        engine: str,
        tmp_path: Path,
    ) -> None:
        lowered = [
            char
            for char in map(chr, range(0x80, sys.maxunicode + 1))
            if any(part.isascii() for part in char.lower())
        ]
        keywords = ["z" + "".join(p for p in char.lower() if p.isascii()) for char in lowered]
        path = corpus(tmp_path, rule("quokka-key", r"qk_[a-z0-9]{24}", keywords=keywords))
        texts = [f"Z{char} {key()}" for char in lowered]
        detector = Rules(path, taxonomy=TAXONOMY)

        assert len(lowered) >= 2
        assert all(detector.detect(texts))
        assert detector._detect_in(Column(texts, engine)) == detector.detect(texts)

    def test_a_rule_the_engine_cannot_run_runs_in_python(
        self,
        engine: str,
        tmp_path: Path,
    ) -> None:
        wide = "".join(chr(code) for code in range(0x100, 0x800, 2))
        path = corpus(
            tmp_path,
            rule("quokka-wide", f"qk_[{wide}]{{500}}"),
            rule("quokka-nested", r"qk_(?:[a-z0-9]{1,100}){1,100}"),
        )
        texts = [f"quokka {key()}", "quokka qk_" + wide[:500], "nothing"]
        detector = Rules(path, taxonomy=TAXONOMY)
        refused = [
            spec["regex"]
            for spec in tomllib.loads(path.read_text(encoding="utf-8"))["rules"]
            if Column([""], engine).search(spec["regex"]) is None
        ]

        assert len(refused) == 1
        assert detector._detect_in(Column(texts, engine)) == detector.detect(texts)
        assert [len(found) for found in detector.detect(texts)] == [1, 1, 0]

    def test_formats_and_credentials_find_the_same_in_the_engine(self, engine: str) -> None:
        texts = [item.text for item in synthetic_strings()] + TRICKY

        for detector in (Formats(), Credentials()):
            assert detector._detect_in(Column(texts, engine)) == detector.detect(texts)

        assert [
            {f.entity for f in [*formats, *credentials]}
            for formats, credentials in zip(
                Formats().detect(TRICKY),
                Credentials().detect(TRICKY),
                strict=True,
            )
        ] == PLANTED

    def test_a_key_body_that_cannot_be_decoded_loses_no_finding_beside_it(
        self,
        engine: str,
    ) -> None:
        texts = [accented_key(), "ada@example.org", f"{accented_key()} ada@example.org"]
        listed, rows = scan_both(Scanner(), texts, engine)

        assert rows == listed
        assert [(index, entity, score) for index, entity, _, _, score, _ in rows] == [
            (0, "private_key", 0.8),
            (1, "email_address", 0.8),
            (2, "private_key", 0.8),
            (2, "email_address", 0.8),
        ]

    def test_every_decimal_digit_python_reads_is_one_the_engine_reads(self, engine: str) -> None:
        digits = [char for char in map(chr, range(sys.maxunicode + 1)) if re.fullmatch(r"\d", char)]

        assert len(digits) > 600
        assert Column(digits, engine).search(r"\p{Nd}") == list(range(len(digits)))

    def test_an_ssn_in_any_digits_python_reads_is_found_alike_in_the_engine(
        self,
        engine: str,
    ) -> None:
        zeros = [
            char
            for char in map(chr, range(sys.maxunicode + 1))
            if re.fullmatch(r"\d", char) and unicodedata.digit(char) == 0
        ]
        texts = [
            "SSN " + "".join(chr(ord(zero) + int(c)) if c.isdigit() else c for c in "536-90-4417")
            for zero in zeros
        ]
        listed, rows = scan_both(Scanner([Formats()]), texts, engine)

        assert len(zeros) > 60
        assert rows == listed
        assert {index for index, entity, *_ in rows if entity == "us_ssn"} == set(range(len(texts)))

    @given(st.lists(st.text(alphabet=DIGITS + " -.,:@+$({)?&;pPAZew/" + chr(0xB0), max_size=40)))
    def test_formats_find_the_same_on_any_text(self, engine: str, texts: list[str]) -> None:
        for detector in (Formats(), Credentials()):
            assert detector._detect_in(Column(texts, engine)) == detector.detect(texts)

    def test_a_series_reports_the_list_s_findings_at_code_point_offsets(self, engine: str) -> None:
        prefix = "Zo" + chr(0xEB) + " " + chr(0x1F30C) + " e" + chr(0x301) + " "
        token = "gh" + "p_" + pick("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdef0123456789", 36, 5)
        texts = [prefix + token, prefix + "ada@example.org", "nothing"]
        listed, rows = scan_both(Scanner(), texts, engine)

        assert rows == listed
        assert {(index, start, end) for index, _, start, end, _, _ in rows} >= {
            (0, len(prefix), len(prefix) + 40),
            (1, len(prefix), len(prefix) + 15),
        }


def keyword_gate_cases() -> list[Any]:
    """Rules whose keywords are written in ways an engine could read apart from Python."""

    token, other = key(), "nb_" + pick("abcdefghij0123456789", 24, 3)
    stra = "stra" + chr(0xDF) + "e"
    plain = r"qk_[a-z0-9]{24}"
    words = {pick(string.ascii_lowercase, 8, seed) for seed in range(150_000)}

    return [
        pytest.param(
            [
                rule("quokka-key", plain, keywords=["quokka", "okka", "quo", "kq"]),
                rule("numbat-key", r"nb_[a-z0-9]{24}", keywords=["ey", "key"], entity="numbat_key"),
            ],
            [
                f"QUOKKA {token}",
                f"quokk {token}",
                f"Okka {token}",
                f"{KELVIN}q {token}",
                f"k{chr(0x130)}q {token}",
                f"{KELVIN}EY {other}",
                f"key {other} quo {token}",
                f"nothing {token} {other}",
            ],
            [True, True, True, True, False, True, True, False],
            id="a keyword however the text writes it",
        ),
        pytest.param(
            [rule("quokka-key", plain, keywords=[stra])],
            [f"{stra.upper()} {token}", f"{stra} {token}", f"strasse {token}", token],
            [False, True, False, False],
            id="a non-ASCII keyword",
        ),
        pytest.param(
            [rule("quokka-key", plain, keywords=[])],
            [f"{stra.upper()} {token}", f"{stra} {token}", f"strasse {token}", token],
            [True, True, True, True],
            id="no keyword",
        ),
        pytest.param(
            [rule("quokka-key", r"qk_[]a-z0-9]{24}")],
            [f"quokka qk_{']' * 4}{pick('abcdef0123', 20, 9)}", f"quokka {key()}", "quokka qk_"],
            [True, True, False],
            id="a class opening with a bracket",
        ),
        pytest.param(
            [rule("quokka-key", r"(qk_[a-z0-9]{24})", keywords=["quokka", *words])],
            [f"quokka {key()}", key(), "nothing"],
            [True, False, False],
            id="keywords too many for one engine pattern",
        ),
        *(
            pytest.param(
                [rule("quokka-key", regex, keywords=keywords)],
                [f"quokka{prefix}{key()}" for prefix in prefixes],
                [found] * len(prefixes),
                id=f"{regex} after {prefixes}",
            )
            for regex, keywords, prefixes, found in [
                (r"(?i)quokka\W(qk_[a-z0-9]{24})", ["quokka"], [KELVIN, "-", LONG_S], True),
                (r"(?i)quokka[^a-z0-9](qk_[a-z0-9]{24})", ["quokka"], [KELVIN, "-", LONG_S], True),
                (r"(?i:quokka)[^a-z0-9](qk_[a-z0-9]{24})", ["quokka"], ["-", "+"], True),
                (r"quokka[!--](qk_[a-z0-9]{24})", ["quokka"], ["-", "+", "!"], True),
                (r"quokka[[a]b](qk_[a-z0-9]{24})", ["quokka"], ["[b]", "ab]"], True),
                (r"quokka[[:space:]-k](qk_[a-z0-9]{24})", ["quokka"], ["+", "-", " "], True),
                (r"(?i)quokka[^\u00e9](qk_[a-z0-9]{24})", ["quokka"], ["\u00c9", "-"], True),
                ("(?i)quokka[^\u00e9](qk_[a-z0-9]{24})", ["quokka"], ["\u00c9", "-"], True),
                (r"quokka[^\S\r\n](qk_[a-z0-9]{24})", ["quokka"], ["\v", " "], True),
                (r"(qk_[a-z0-9]{24})", [""], [" ", "quokka "], False),
            ]
        ),
        *(
            pytest.param(
                [rule("quokka-key", regex)],
                [shape.format(key()), "quokka"],
                [True, False],
                id=f"{regex} written as {shape}",
            )
            for regex, shape in [
                (r"quokka (qk_[a-z0-9]{24})$(?m:x?)", "quokka {}\n"),
                (r"quokka \(?m?(qk_[a-z0-9]{24})$", "quokka {}\n"),
                (r"quokka=\<(qk_[a-z0-9]{24})", "quokka=<{}"),
                (r"quokka:{,3}(qk_[a-z0-9]{24})", "quokka::{}"),
                (r"(?x)quokka[ :](qk_[a-z0-9]{24})", "quokka {}"),
                (r"(?i)quokka[^^](qk_[a-z0-9]{24})", "quokka-{}"),
                (r"quokka(?#[)(qk_[a-z0-9]{24})", "quokka{}"),
                (r"quokka\b{start}(qk_[a-z0-9]{24})", "quokka{{start}}{}"),
            ]
        ),
    ]


@pytest.mark.filterwarnings("ignore:Possible:FutureWarning")
@pytest.mark.parametrize("engine", ENGINES)
@pytest.mark.parametrize(("rules", "texts", "found"), keyword_gate_cases())
def test_a_rule_the_dialects_read_apart_finds_in_the_engine_what_python_finds(
    engine: str,
    tmp_path: Path,
    rules: list[dict[str, object]],
    texts: list[str],
    found: list[bool],
) -> None:
    detector = Rules(corpus(tmp_path, *rules), taxonomy=TAXONOMY)

    assert [bool(findings) for findings in detector.detect(texts)] == found
    assert detector._detect_in(Column(texts, engine)) == detector.detect(texts)


@pytest.mark.parametrize("engine", ENGINES)
def test_a_subclass_of_a_built_in_detector_runs_its_own_detect(engine: str) -> None:
    class NoEmails(Formats):
        def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
            return [
                [f for f in found if f.entity != "email_address"] for found in super().detect(texts)
            ]

    listed, rows = scan_both(Scanner([NoEmails()]), ["ada@example.org", "+44 7700 900123"], engine)

    assert rows == listed
    assert [(index, entity) for index, entity, *_ in rows] == [(1, "phone_number")]
