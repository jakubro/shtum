"""Encoded values are decoded, scanned again, and found at the encoded run, never shown decoded."""

from __future__ import annotations

import base64
import json
import zlib
from collections.abc import Callable
from pathlib import Path

import pytest

from shtum import Field, Scanner
from shtum.cli import main


SCANNER = Scanner()
BASE62 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def b64(text: str) -> str:
    """`text` in standard base64."""

    return base64.b64encode(text.encode()).decode()


def hexed(text: str) -> str:
    """`text` in hex."""

    return text.encode().hex()


def found(text: str) -> list[tuple[str, str, tuple[str, ...]]]:
    """Each finding in `text`: entity, spanned text and the encodings it was found under."""

    return [(f.entity, text[f.start : f.end], f.decoded) for f in SCANNER.scan(text)]


def github_token() -> str:
    """A GitHub-shaped token whose CRC32 holds, assembled here so no literal is committed."""

    body = "".join(BASE62[(index * 11 + 5) % 62] for index in range(30))
    value, digits = zlib.crc32(body.encode()), ""

    while value:
        value, digit = divmod(value, 62)
        digits = BASE62[digit] + digits

    return "gh" + "p_" + body + digits.rjust(6, "0")


def private_key() -> str:
    """A PEM block of an RSA key's shape, assembled from a DER sequence built here."""

    def der(tag: int, content: bytes) -> bytes:
        size = len(content)

        if size < 0x80:
            return bytes([tag, size]) + content

        width = (size.bit_length() + 7) >> 3

        return bytes([tag, 0x80 | width]) + size.to_bytes(width) + content

    integers = b"".join(
        der(0x02, bytes([0x41]) * size) for size in (1, 64, 3, 64, 32, 32, 32, 32, 32)
    )
    body = base64.b64encode(der(0x30, integers)).decode()

    return "\n".join(
        [
            "-----BEGIN RSA " + "PRIVATE KEY-----",
            *(body[i : i + 64] for i in range(0, len(body), 64)),
            "-----END RSA " + "PRIVATE KEY-----",
        ],
    )


class TestDecoded:
    def test_a_base64_config_holds_a_password_and_an_email(self) -> None:
        config = b64(
            json.dumps(
                {"db_pass" + "word": "orange river lamp 42", "admin_email": "ana.ruiz@mail.test"},
            ),
        )
        text = f"CONFIG_B64={config}"

        assert sorted(found(text)) == [
            ("email_address", config, ("base64",)),
            ("password", config, ("base64",)),
        ]

    def test_a_percent_encoded_email_is_found_over_its_encoded_span(self) -> None:
        assert found("redirect=/login?email=jane.doe%40mail.test") == [
            ("email_address", "jane.doe%40mail.test", ("percent",)),
        ]

    def test_hex_of_a_private_key_is_a_private_key(self) -> None:
        encoded = private_key().encode().hex()

        assert [(e, d) for e, _, d in found(f"key_hex: {encoded}")] == [("private_key", ("hex",))]

    def test_base64_of_base64_of_a_token_is_found(self) -> None:
        nested = b64(b64(github_token()))

        assert [(e, d) for e, _, d in found(nested)] == [("github_pat", ("base64", "base64"))]

    def test_base64_of_plain_text_is_no_finding(self) -> None:
        assert found(b64("the window by the river stays open all night")) == []

    def test_a_field_of_encoded_emails_holds_emails(self) -> None:
        values = tuple(b64(f"{name}@mail.test") for name in ("ana.ruiz", "li.wei", "omar.haddad"))
        (verdict,) = SCANNER.classify([Field(("export", "c4"), values)])

        assert verdict.entity == "email_address"

    @pytest.mark.parametrize(
        ("addresses", "encode", "reason"),
        [
            ("ana.ruiz@example.com omar.haddad@mail.io", b64, None),
            ("omar.haddad@mail.io ana.ruiz@example.com", b64, None),
            ("ana.ruiz@example.com li.wei@example.org", b64, "reserved domain"),
            ("ana.ruiz@example.com omar.haddad@mail.io", hexed, None),
        ],
    )
    def test_a_real_address_in_a_run_beside_a_reserved_one_is_not_marked(
        self,
        addresses: str,
        encode: Callable[[str], str],
        reason: str | None,
    ) -> None:
        run = encode(f"contacts: {addresses}")

        assert [(f.entity, f.special_use) for f in SCANNER.scan(f"blob {run}")] == [
            ("email_address", reason),
        ]

    def test_a_finding_in_text_as_given_names_no_encoding(self) -> None:
        assert found("write to ana.ruiz@mail.test") == [("email_address", "ana.ruiz@mail.test", ())]


class TestNeverShown:
    def test_the_command_masks_the_encoded_span_and_never_shows_the_decoded_value(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        encoded = b64(f"deploy token {github_token()}")
        (tmp_path / "notes.txt").write_text(f"payload {encoded}\n", encoding="utf-8")
        monkeypatch.chdir(tmp_path)

        assert main(["scan", "notes.txt"]) == 1
        out = capsys.readouterr().out
        assert github_token() not in out
        assert encoded not in out
        assert "notes.txt:1:9  github_pat" in out
        assert "base64)" in out
