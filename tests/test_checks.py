"""A token's checksum or structure is checked offline: passing raises its score, failing marks it.

Tokens are assembled at test time.
"""

from __future__ import annotations

import base64
import random
import socket
import string
from collections.abc import Sequence
from dataclasses import dataclass

import pytest

from shtum import Finding, Scanner
from tests.eval._bench import checksummed


ALNUM = string.ascii_letters + string.digits


def body(seed: int = 5) -> str:
    """Thirty random letters and digits."""

    return "".join(random.Random(seed).choices(ALNUM, k=30))


def scanned(text: str) -> list[tuple[str, float, str | None]]:
    """Each finding's entity, score and mark, from the default scanner."""

    return [(f.entity, f.score, f.special_use) for f in Scanner().scan(text)]


def macaroon(*, signature: int = 32) -> str:
    """A PyPI token whose body is a version 2 macaroon with one caveat."""

    def field(kind: int, content: bytes) -> bytes:
        return bytes([kind, len(content)]) + content

    data = (
        b"\x02"
        + field(1, b"pypi.org")
        + field(2, b"6b7f3a91c2d84e05")
        + b"\x00"
        + field(2, b'{"version": 1, "permissions": "user"}')
        + b"\x00\x00"
        + field(6, random.Random(6).randbytes(signature))
    )

    return "py" + "pi-" + base64.urlsafe_b64encode(data).decode().rstrip("=")


@pytest.mark.parametrize(
    ("prefix", "entity"),
    [
        ("gh" + "p_", "github_pat"),
        ("gh" + "o_", "github_oauth"),
        ("gh" + "u_", "github_app_token"),
        ("gh" + "s_", "github_app_token"),
        ("gh" + "r_", "github_refresh_token"),
        ("np" + "m_", "npm_access_token"),
    ],
)
def test_a_token_whose_checksum_holds_scores_higher_and_one_that_fails_is_marked(
    prefix: str,
    entity: str,
) -> None:
    valid = checksummed(prefix, body())
    broken = valid[:-1] + ("A" if valid[-1] != "A" else "B")

    assert scanned(f"TOKEN={valid}") == [(entity, 0.95, None)]
    assert scanned(f"TOKEN={broken}") == [(entity, 0.9, "fails its checksum")]


def test_a_pypi_token_whose_body_is_a_macaroon_scores_higher() -> None:
    assert scanned(macaroon()) == [("pypi_upload_token", 0.95, None)]


@pytest.mark.parametrize(
    "token",
    [
        macaroon(signature=31),
        "py" + "pi-AgEIcHlw" + "aS5vcmc" + body(7) + body(8),
    ],
    ids=["short-signature", "random-body"],
)
def test_a_pypi_token_whose_body_is_no_macaroon_is_marked(token: str) -> None:
    assert scanned(token) == [("pypi_upload_token", 0.9, "fails its structure")]


@dataclass(frozen=True)
class Whole:
    """Reports `entity` over each whole text at 0.9, like an extra detector with its own rules."""

    entity: str
    name: str = "whole"

    @property
    def entities(self) -> frozenset[str]:
        """The one entity reported."""

        return frozenset({self.entity})

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """One finding spanning each text."""

        return [[Finding(self.entity, 0, len(text), 0.9, self.name)] for text in texts]


def test_a_token_of_a_shape_its_check_does_not_cover_keeps_its_score_unmarked() -> None:
    longer = "gh" + "s_" + "1234567_" + body(9) + "." + body(10) + "." + body(11)

    assert [
        (f.entity, f.score, f.special_use)
        for f in Scanner([Whole("github_app_token")]).scan(longer)
    ] == [
        ("github_app_token", 0.9, None),
    ]


def test_the_checks_hold_with_the_network_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_: object, **__: object) -> None:
        raise OSError("network disabled")

    text = f"TOKEN={checksummed('gh' + 'p_', body())}\n{macaroon()}"
    expected = scanned(text)
    monkeypatch.setattr(socket, "socket", refuse)

    assert scanned(text) == expected
