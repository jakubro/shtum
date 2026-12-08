"""A name attached to a value in text is read as a field's name is, and its value found."""

from __future__ import annotations

import string
from pathlib import Path

import pytest

from shtum import Field, Scanner
from shtum.cli import main
from shtum.detectors import Credentials, Formats


def found(text: str, scanner: Scanner | None = None) -> list[tuple[str, str]]:
    """Each finding in `text` from the default scanner, or `scanner`, as entity and spanned text."""

    return [(f.entity, text[f.start : f.end]) for f in (scanner or Scanner()).scan(text)]


def token(length: int) -> str:
    """A random-looking token assembled here, so no credential literal is committed."""

    alphabet = string.ascii_letters + string.digits

    return "".join(alphabet[(index * 23 + 7) % len(alphabet)] for index in range(length))


class TestNamesInText:
    def test_an_insert_reads_its_columns_as_names(self) -> None:
        text = "INSERT INTO users (email, first_name, ssn) VALUES ('a@x.io', 'Ana', '529-31-4417')"

        assert ("person_name", "Ana") in found(text)
        assert {entity for entity, _ in found(text)} == {"email_address", "person_name", "us_ssn"}

    def test_siblings_in_one_block_strengthen_a_bare_name(self) -> None:
        text = (
            "customer:\n  name: Ana Ruiz\n  email: ana.ruiz@mail.test\n  phone: +1 415 555 0134\n"
        )

        assert ("person_name", "Ana Ruiz") in found(text)
        assert found("customer:\n  name: Ana Ruiz\n  plan: pro\n") == []

    @pytest.mark.parametrize(
        ("entity", "token", "value"),
        [
            pytest.param("password", "heslo", "modra reka 42", id="a password in words"),
            pytest.param("employee_number", "osobni_cislo", "004217", id="digits of a staff id"),
        ],
    )
    def test_text_reading_follows_the_packs_a_scanner_reads(
        self,
        tmp_path: Path,
        entity: str,
        token: str,
        value: str,
    ) -> None:
        pack = tmp_path / "cs.toml"
        pack.write_text(
            f'language = "cs"\n[[rules]]\nentity = "{entity}"\ntier = "strong"\n'
            f'tokens = ["{token}"]\n',
            encoding="utf-8",
        )

        assert found(f"{token}: {value}", Scanner(language=("en", pack))) == [(entity, value)]
        assert found(f"{token}: {value}") == []

    def test_a_scanner_without_a_field_detector_reads_no_names(self) -> None:
        scanner = Scanner([Formats(), Credentials()])

        assert found('password: "orange river lamp 42"', scanner) == []

    def test_the_finding_names_the_pack_that_read_the_name(self) -> None:
        (finding,) = Scanner().scan("dob=1990-04-12")

        assert finding.detector == "names:en"
        assert finding.score >= 0.5

    def test_a_field_of_labelled_values_is_read_too(self) -> None:
        values = ("password: orange river lamp 42", "password: violet canyon 7")
        (verdict,) = Scanner().classify([Field(("logs", "line"), values)])

        assert verdict.entity == "password"


FOUND_BY_NAME = [
    pytest.param(
        'password: "orange river lamp 42"',
        [("password", "orange river lamp 42")],
        id="a natural-language password",
    ),
    pytest.param(
        "created_by=jsmith dob=1990-04-12",
        [("username", "jsmith"), ("date_of_birth", "1990-04-12")],
        id="each pair of a log line",
    ),
    pytest.param("User name: lkernan", [("username", "lkernan")], id="a label in prose"),
    pytest.param(
        "INSERT INTO people (first_name, plan) VALUES ('Ana', 'pro'), ('Li', 'free');",
        [("person_name", "Ana"), ("person_name", "Li")],
        id="every row of an insert",
    ),
    pytest.param(
        '{"account": {"username": "mvarga", "plan": "pro"}, "count": 3}',
        [("username", "mvarga")],
        id="quoted pairs inside their object",
    ),
    pytest.param(f'API_KEY = "{token(32)}"', [("api_key", token(32))], id="an assignment in code"),
    pytest.param(
        f"GET /v1/items HTTP/1.1\nX-Api-Key: {token(36)}\nAccept: */*\n",
        [("api_key", token(36))],
        id="a header line",
    ),
]
NOT_FOUND_BY_NAME = [
    *(
        pytest.param(text, id=f"reference or placeholder: {text}")
        for text in (
            "password: ${DB_PASSWORD}",
            "password: $(cat /run/secrets/db)",
            "password: {{ vault_db_password }}",
            "password: %DB_PASSWORD%",
            "token: <your-token-here>",
            "api_key: changeme",
            "api_key: REPLACE_ME",
            "api_key: your_token_here",
            "api_key: xxxxxxxxxxxxxxxx",
        )
    ),
    *(
        pytest.param(text, id=f"implausible value: {text}")
        for text in (
            "password: true",
            "password: no",
            "first_name: 42",
            "dob: unknown",
            "password = get_password()",
            "token = settings[name]",
            "password: req.body.password",
            "client_secret: CONSUMER_SECRET",
            "access_token = refresh_token",
            "client_secret: clientSecret",
            '"refresh_token": "secret-refresh-token"',
            'api_key = "test-api-key-123"',
            "spring.datasource.password= # the database password",
            "status_invalid_token = 0xC0000465",
            "private_key: /etc/ssl/private/server.key",
            '"access_token": "\u4ee4\u724c\u65e0\u6548"',
            "PublicKeyToken=b77a5c56",
        )
    ),
    pytest.param("academic_year_code: 2023", id="a vetoed name"),
    pytest.param("company_name: Acme Holdings", id="a vetoed name, an organisation"),
    pytest.param("name: Ana Ruiz", id="a weak name alone"),
    pytest.param("colour: orange river lamp", id="a name no pack knows"),
]


@pytest.mark.parametrize(("text", "expected"), FOUND_BY_NAME)
def test_a_name_attached_to_a_value_makes_the_value_a_finding(
    text: str,
    expected: list[tuple[str, str]],
) -> None:
    assert found(text) == expected


@pytest.mark.parametrize("text", NOT_FOUND_BY_NAME)
def test_a_reference_a_placeholder_an_implausible_value_or_a_weak_name_gives_no_finding(
    text: str,
) -> None:
    assert found(text) == []


class TestTheCommand:
    def test_shtum_scan_reports_a_named_value_in_a_text_file(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (tmp_path / "notes.txt").write_text(
            "deploy notes\npassword: orange river lamp 42\n",
            encoding="utf-8",
        )
        monkeypatch.chdir(tmp_path)

        assert main(["scan", "notes.txt"]) == 1
        assert "notes.txt:2:11" in capsys.readouterr().out
