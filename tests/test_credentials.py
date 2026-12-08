"""Credentials that describe themselves are found; public keys, certificates and digests are not.

Every credential is assembled at test time from parts, so no literal here reads as a live secret.
"""

from __future__ import annotations

import base64
import json
import shutil
import string
import subprocess
from pathlib import Path
from typing import Any

import pytest

from shtum import Finding, Scanner
from shtum.detectors import Credentials
from ._builders import DASHES, DER, PRIVATE, accented_key, block, der, der_length, noise, pick


CRYPT = string.ascii_letters + string.digits + "./"
B64 = string.ascii_letters + string.digits + "+/"
URLSAFE = string.ascii_letters + string.digits + "-_"


def found(text: str) -> list[tuple[str, str]]:
    """Each finding as its entity and the text it spans, through a scanner holding credentials."""

    return [(f.entity, text[f.start : f.end]) for f in Scanner([Credentials()]).scan(text)]


def scored(text: str) -> list[tuple[str, float]]:
    """Each finding as its entity and its score."""

    return [(f.entity, f.score) for f in Scanner([Credentials()]).scan(text)]


def marked(text: str) -> list[tuple[str, str, str | None]]:
    """Each finding as its entity, the text it spans and its special-use mark."""

    return [
        (f.entity, text[f.start : f.end], f.special_use)
        for f in Scanner([Credentials()]).scan(text)
    ]


def nested(depth: int) -> bytes:
    """One integer inside `depth` DER sequences, each holding the next."""

    body = b"\x02\x01\x01"

    for _ in range(depth):
        body = b"\x30" + der_length(len(body)) + body

    return body


def generated(folder: Path, commands: list[list[str]]) -> str:
    """The PEM `openssl` writes running `commands` in turn; `PREVIOUS` names the last one's file."""

    openssl = shutil.which("openssl")

    if openssl is None:
        pytest.fail("openssl is not on PATH; the tests of real keys generate them with it")

    previous = None

    for index, arguments in enumerate(commands):
        output = folder / f"step{index}.pem"
        filled = [str(previous) if argument == "PREVIOUS" else argument for argument in arguments]
        subprocess.run(
            [openssl, *filled[:1], "-out", str(output), *filled[1:]],
            check=True,
            capture_output=True,
        )
        previous = output

    assert previous is not None

    return previous.read_text(encoding="ascii")


def segment(document: dict[str, object]) -> str:
    """A JSON object as one unpadded base64url segment."""

    return base64.urlsafe_b64encode(json.dumps(document).encode()).rstrip(b"=").decode()


def jwt(header: dict[str, object], signature: str | None = None) -> str:
    """A compact JWS: `header`, a fixed claim set, and a seeded signature unless one is given."""

    tail = pick(URLSAFE, 43) if signature is None else signature

    return f"{segment(header)}.{segment({'sub': '1024', 'name': 'Ada Abara'})}.{tail}"


PBES2 = b"\x30\x0b\x06\x09" + bytes.fromhex("2a864886f70d01050d")
ENCRYPTED_DER = (
    b"\x30" + der_length(len(PBES2) + 260) + PBES2 + b"\x04" + der_length(256) + noise(256, 0x5A)
)
OPENSSH = b"openssh-key-v1\x00" + noise(150, 0x00)
PGP_SECRET_KEY = noise(150, 0x95)


class TestPrivateKeys:
    @pytest.mark.parametrize(
        ("label", "payload"),
        [
            (PRIVATE, DER),
            ("RSA " + PRIVATE, DER),
            ("EC " + PRIVATE, DER),
            ("ENCRYPTED " + PRIVATE, ENCRYPTED_DER),
            ("OPENSSH " + PRIVATE, OPENSSH),
            ("PGP " + PRIVATE + " BLOCK", PGP_SECRET_KEY),
        ],
        ids=["pkcs8", "rsa", "ec", "encrypted-pkcs8", "openssh", "pgp"],
    )
    def test_a_key_block_is_found_spanning_the_block(self, label: str, payload: bytes) -> None:
        key = block(label, payload)

        assert found(f"deploy key:\n{key}\nend") == [("private_key", key)]
        assert scored(key) == [("private_key", 0.95)]

    def test_a_key_that_is_the_whole_value_is_found_whole(self) -> None:
        key = block(PRIVATE, DER)

        assert Scanner([Credentials()]).scan(key) == [
            Finding("private_key", 0, len(key), 0.95, "credentials"),
        ]

    def test_a_key_with_escaped_newlines_is_found(self) -> None:
        key = block("RSA " + PRIVATE, DER, newline="\\n")

        assert found(f'{{"key": "{key}"}}') == [("private_key", key)]

    def test_a_pgp_block_with_armour_headers_and_checksum_decodes(self) -> None:
        armour = block("PGP " + PRIVATE + " BLOCK", PGP_SECRET_KEY, headers=("Version: 2",))
        head, _, tail = armour.rpartition("\n")
        key = f"{head}\n=AbCd\n{tail}"

        assert scored(key) == [("private_key", 0.95)]

    @pytest.mark.parametrize(
        ("opening", "line", "closing"),
        [
            ('String key = "{}\\n" +', '    "{}\\n" +', '    "{}";'),
            ("KEY = ('{}\\n'", "       '{}\\n'", "       '{}')"),
            ('key := "{}\\n" +', '    + "{}\\n"', '    + "{}"'),
            ("/* {}", " * {}", " * {} */"),
            ("KEY={}\\", "{}\\", "{}"),
        ],
        ids=["java", "python", "leading-plus", "comment", "shell"],
    )
    def test_a_key_quoted_line_by_line_in_source_code_parses(
        self,
        opening: str,
        line: str,
        closing: str,
    ) -> None:
        head, *lines, tail = block("RSA " + PRIVATE, DER).split("\n")
        source = "\n".join(
            [opening.format(head), *(line.format(part) for part in lines), closing.format(tail)],
        )

        assert scored(source) == [("private_key", 0.95)]

    def test_words_after_the_begin_marker_are_no_part_of_the_body(self) -> None:
        head, rest = block("RSA " + PRIVATE, DER).split("\n", 1)

        assert scored(f"{head} fake\n{rest}") == [("private_key", 0.95)]

    def test_a_legacy_encrypted_key_with_headers_is_found_and_not_marked(self) -> None:
        headers = ("Proc-Type: 4,ENCRYPTED", "DEK-Info: AES-128-CBC,0123456789ABCDEF")
        key = block("RSA " + PRIVATE, noise(300, 0x9C), headers=headers)

        assert scored(key) == [("private_key", 0.8)]
        assert marked(key) == [("private_key", key, None)]

    def test_a_block_ends_at_its_own_end_marker_not_a_later_one(self) -> None:
        key = block(PRIVATE, DER)

        assert found(f"{key}\nnotes\n{DASHES}END {PRIVATE}{DASHES}") == [("private_key", key)]

    def test_two_blocks_in_one_value_are_found_apart(self) -> None:
        first, second = block(PRIVATE, DER), block(PRIVATE, der(200, seed=8))

        assert found(f"{first}\n{second}") == [("private_key", first), ("private_key", second)]

    @pytest.mark.parametrize(
        "length",
        [29, 127, 128, 70000],
        ids=["odd", "longest-short", "long", "three-byte"],
    )
    def test_a_der_body_of_any_length_form_decodes(self, length: int) -> None:
        assert scored(block(PRIVATE, der(length))) == [("private_key", 0.95)]

    def test_a_body_of_forty_base64_characters_is_enough_and_thirty_six_is_not(self) -> None:
        assert scored(block(PRIVATE, der(28))) == [("private_key", 0.95)]
        assert [mark for *_, mark in marked(block(PRIVATE, der(25)))] == ["fails its structure"]

    def test_a_key_flattened_onto_one_line_is_found(self) -> None:
        key = block(PRIVATE, DER, newline=" ")

        assert found(key) == [("private_key", key)]
        assert scored(key) == [("private_key", 0.95)]

    def test_a_key_missing_its_base64_padding_still_decodes(self) -> None:
        key = block(PRIVATE, der(298))

        assert "=" in key
        assert scored(key.replace("=", "")) == [("private_key", 0.95)]

    def test_a_body_with_a_character_outside_base64_scores_lower(self) -> None:
        key = block(PRIVATE, DER)
        head, body, tail = key.split("\n", 2)[0], key.split("\n")[1], key.split("\n", 2)[2]

        assert scored(f"{head}\n{body[:30]}*{body[30:]}\n{tail}") == [("private_key", 0.8)]

    def test_a_body_holding_a_non_ascii_character_scores_lower_and_loses_nothing_beside_it(
        self,
    ) -> None:
        accented, beside = accented_key(), f"{block(PRIVATE, der(200, seed=8))}\nada@example.org"
        together = f"{accented}\n{beside}"
        scanner = Scanner()
        found = scanner.scan(together)
        alone = [(f.entity, f.start, f.end, f.score) for f in scanner.scan(beside)]

        assert [(f.entity, together[f.start : f.end], f.score) for f in found[:1]] == [
            ("private_key", accented, 0.8),
        ]
        assert [
            (f.entity, f.start - len(accented) - 1, f.end - len(accented) - 1, f.score)
            for f in found[1:]
        ] == alone
        assert [entity for entity, *_ in alone] == ["private_key", "email_address"]
        assert scanner.scan_values([accented, beside]) == [
            scanner.scan(accented),
            scanner.scan(beside),
        ]

    def test_an_empty_block_is_not_a_key(self) -> None:
        assert (
            found(DASHES + "BEGIN " + PRIVATE + DASHES + "\n" + DASHES + "END " + PRIVATE + DASHES)
            == []
        )

    @pytest.mark.parametrize("header", [0xC5, 0x9D], ids=["new-format-packet", "secret-subkey"])
    def test_other_pgp_secret_key_packets_decode(self, header: int) -> None:
        assert scored(block("PGP " + PRIVATE + " BLOCK", noise(150, header))) == [
            ("private_key", 0.95),
        ]

    def test_a_marker_without_an_end_or_a_body_is_not_a_key(self) -> None:
        assert found(DASHES + "BEGIN " + PRIVATE + DASHES + " is how the file starts") == []

    @pytest.mark.parametrize(
        "label",
        ["PUBLIC KEY", "RSA PUBLIC KEY", "CERTIFICATE", "PGP PUBLIC KEY BLOCK"],
    )
    def test_public_material_is_not_reported(self, label: str) -> None:
        assert found(block(label, DER)) == []


class TestKeysOpensslGenerates:
    @pytest.mark.parametrize(
        ("commands", "label", "score"),
        [
            ([["genrsa", "-traditional", "2048"]], "RSA ", 0.95),
            ([["genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048"]], "", 0.95),
            ([["ecparam", "-name", "prime256v1", "-genkey"]], "EC ", 0.95),
            ([["ecparam", "-name", "prime256v1", "-genkey", "-noout"]], "EC ", 0.95),
            ([["genpkey", "-algorithm", "ED25519"]], "", 0.95),
            ([["genpkey", "-algorithm", "X25519"]], "", 0.95),
            (
                [
                    [
                        "genpkey",
                        "-genparam",
                        "-algorithm",
                        "DSA",
                        "-pkeyopt",
                        "dsa_paramgen_bits:2048",
                    ],
                    ["genpkey", "-paramfile", "PREVIOUS"],
                ],
                "",
                0.95,
            ),
            (
                [["genpkey", "-algorithm", "RSA", "-aes-256-cbc", "-pass", "pass:lantern-orbit"]],
                "ENCRYPTED ",
                0.95,
            ),
            (
                [["genrsa", "-traditional", "-aes256", "-passout", "pass:lantern-orbit", "2048"]],
                "RSA ",
                0.8,
            ),
        ],
        ids=[
            "rsa-pkcs1",
            "rsa-pkcs8",
            "ec-sec1-with-parameters",
            "ec-sec1",
            "ed25519",
            "x25519",
            "dsa-pkcs8",
            "encrypted-pkcs8",
            "legacy-encrypted-rsa",
        ],
    )
    def test_a_key_is_found_unmarked_and_counted(
        self,
        tmp_path: Path,
        commands: list[list[str]],
        label: str,
        score: float,
    ) -> None:
        text = generated(tmp_path, commands)
        key = text[text.index(DASHES + "BEGIN " + label + PRIVATE + DASHES) :].strip()
        findings = Scanner().scan(text)

        assert [(f.entity, text[f.start : f.end], f.score, f.special_use) for f in findings] == [
            ("private_key", key, score, None),
        ]


class TestPasswordHashes:
    @pytest.mark.parametrize(
        "digest",
        [
            "$2" + "b$12$" + pick(CRYPT, 53),
            "$2" + "y$10$" + pick(CRYPT, 53),
            "$argon2" + "id$v=19$m=65536,t=3,p=4$" + pick(B64, 22) + "$" + pick(B64, 43),
            "$argon2" + "i$m=4096,t=3,p=1$" + pick(B64, 16) + "$" + pick(B64, 32),
            "$scrypt$" + "ln=16,r=8,p=1$" + pick(B64, 22) + "$" + pick(B64, 43),
            "$7$" + pick(CRYPT, 14) + "$" + pick(CRYPT, 43),
            "$y$" + "j9T$" + pick(CRYPT, 22) + "$" + pick(CRYPT, 43),
            "$5$" + "rounds=5000$" + pick(CRYPT, 16) + "$" + pick(CRYPT, 43),
            "$6$" + pick(CRYPT, 16) + "$" + pick(CRYPT, 86),
            "$1$" + pick(CRYPT, 8) + "$" + pick(CRYPT, 22),
            "$apr1$" + pick(CRYPT, 8) + "$" + pick(CRYPT, 22),
            "$sha1$" + "40000$" + pick(CRYPT, 8) + "$" + pick(CRYPT, 28),
            "$pbkdf2-sha256$" + "29000$" + pick(CRYPT, 22) + "$" + pick(CRYPT, 43),
            "pbkdf2_sha256$"
            + "600000$"
            + pick(string.ascii_letters, 22)
            + "$"
            + pick(B64, 43)
            + "=",
            "pbkdf2:sha256:"
            + "600000$"
            + pick(string.ascii_letters, 16)
            + "$"
            + pick("0123456789abcdef", 64),
            "scrypt:32768:8:1$"
            + pick(string.ascii_letters, 16)
            + "$"
            + pick("0123456789abcdef", 128),
            "{SSHA}" + pick(B64, 32),
        ],
        ids=[
            "bcrypt",
            "bcrypt-y",
            "argon2id",
            "argon2i-no-version",
            "scrypt",
            "scrypt-crypt",
            "yescrypt",
            "sha256-crypt",
            "sha512-crypt",
            "md5-crypt",
            "apr1",
            "sha1-crypt",
            "pbkdf2-sha256",
            "django-pbkdf2",
            "werkzeug-pbkdf2",
            "werkzeug-scrypt",
            "ldap-ssha",
        ],
    )
    def test_a_password_hash_is_found(self, digest: str) -> None:
        assert found(f"password_hash={digest} on row") == [("password_hash", digest)]
        assert scored(digest) == [("password_hash", 0.8)]

    def test_a_hash_ending_a_sentence_leaves_the_full_stop_out(self) -> None:
        digest = "$2" + "b$12$" + pick(CRYPT, 53)

        assert found(f"stored as {digest}.") == [("password_hash", digest)]

    @pytest.mark.parametrize(
        "text",
        [
            "checksum " + pick("0123456789abcdef", 64) + " verified",
            "$2" + "b$12$" + pick(CRYPT, 54),
            "x$2" + "b$12$" + pick(CRYPT, 53),
            "$2" + "b$12$" + pick(CRYPT, 53) + ".xyz rest",
            "price $1.50 or $6 today",
        ],
        ids=["bare-digest", "one-too-long", "glued-before", "joined-after", "prices"],
    )
    def test_strings_that_are_not_password_hashes_are_not_reported(self, text: str) -> None:
        assert found(text) == []


class TestUriCredentials:
    """Each URI is assembled from a template whose `<pw>` no scanner reads as a password."""

    @pytest.mark.parametrize(
        ("template", "secret"),
        [
            ("postgres://admin:<pw>@db.example.org:5432/app", "s3cret-Pa55"),
            ("redis://:<pw>@cache.example.net/0", "hunter2"),
            ("see https://ada:<pw>@intranet.example.com/wiki now", "open-sesame"),
            ("https://example.org/login?user=ada&password=<pw>&next=/", "hunter2"),
            ("https://example.org/login?PWD=<pw>", "hunter2"),
            ("Server=db;User Id=ada;Password=<pw>;", "hunter2"),
            ("see x://ada:<pw>@example.org", "hunter2"),
            ("sign in at https://example.org/x?password=<pw>.", "hunter2"),
            ("(see https://example.org/x?pwd=<pw>)", "hunter2"),
            ("[link](https://example.org/x?password=<pw>), then", "hunter2"),
            ("https://example.org/x?password=<pw>&next=/", "ab.cd)"),
            ("sign in at https://example.org/x?password=<pw>.", "hunter2X"),
        ],
        ids=[
            "database",
            "no-user",
            "http",
            "query",
            "query-case",
            "connection-string",
            "one-letter-scheme",
            "query-then-full-stop",
            "query-in-brackets",
            "query-in-a-link",
            "punctuation-inside-the-value",
            "letter-before-the-full-stop",
        ],
    )
    def test_the_password_is_found_spanning_the_secret_alone(
        self,
        template: str,
        secret: str,
    ) -> None:
        text = template.replace("<pw>", secret)

        assert found(text) == [("password", secret)]
        assert scored(text) == [("password", 0.8)]

    @pytest.mark.parametrize(
        "text",
        [
            "postgres://admin@db.example.org:5432/app",
            "https://intranet.example.com/wiki",
            "https://example.org:8443/login@home",
            "https://example.org/login?user=ada&next=/",
            "postgres://admin:${DB_PASSWORD}@db.example.org/app",
            "postgres://admin:{{ password }}@db.example.org/app",
            "postgres://admin:<password>@db.example.org/app",
            "https://example.org/?password=********",
            "https://example.org/?password=$PASSWORD",
            "time 12:30://x:y@ z",
            '{"site":"https://acme.example","email":"ada@acme.example"}',
        ],
        ids=[
            "user-only",
            "no-userinfo",
            "port-then-path",
            "no-password-parameter",
            "shell-variable",
            "template",
            "angle-placeholder",
            "masked",
            "env-variable",
            "no-scheme",
            "json-after-a-url",
        ],
    )
    def test_a_uri_without_a_real_password_reports_none(self, text: str) -> None:
        assert found(text) == []

    def test_a_uri_password_is_not_also_read_as_an_email_address(self) -> None:
        text = "postgres://admin:<pw>@db.example.org/app".replace("<pw>", "s3cret")

        assert [f.entity for f in Scanner().scan(text)] == ["password"]


class TestAuthorizationHeaders:
    @pytest.mark.parametrize(
        "prefix",
        ["Authorization: Bearer ", "AUTH_HEADER=Bearer ", "value=bearer "],
    )
    def test_a_bearer_token_is_an_access_token(self, prefix: str) -> None:
        value = pick(string.ascii_letters + string.digits, 48)

        assert scored(f"{prefix}{value} status=200") == [("access_token", 0.8)]
        assert found(f"{prefix}{value}") == [("access_token", value)]

    @pytest.mark.parametrize("ending", ["", "\n"], ids=["bare", "line-break"])
    def test_a_basic_value_holding_a_user_and_password_is_a_credential(self, ending: str) -> None:
        pair = f"admin:{pick(string.ascii_letters, 12)}{ending}"
        value = base64.b64encode(pair.encode()).decode()

        assert found(f"Authorization: Basic {value}") == [("credential", value)]

    @pytest.mark.parametrize(
        "text",
        [
            "a Bearer token is required",
            "Bearer <token>",
            "Bearer ${API_TOKEN}",
            "Bearer abcdefghijklmnopqrst",
            "Basic " + base64.b64encode(b"hello world").decode(),
            "Basic " + base64.b64encode(b":no-user").decode(),
            "Basic not-base64!",
        ],
    )
    def test_a_scheme_word_without_a_credential_is_no_finding(self, text: str) -> None:
        assert found(text) == []


def cut(key: str) -> str:
    """`key` without its end marker and the line break before it."""

    return key[: key.index(DASHES + "END")].rstrip("\n")


def redacted(redaction: str) -> str:
    """A key whose second body line is replaced by `redaction`."""

    head, *lines, tail = block("RSA " + PRIVATE, DER).split("\n")

    return "\n".join([head, lines[0], redaction, *lines[2:], tail])


MARKERS = DASHES + "BEGIN " + PRIVATE + DASHES, DASHES + "END " + PRIVATE + DASHES
FAILING_STRUCTURE = {
    "not-der": block(PRIVATE, noise(300, 0x31)),
    "nested-too-deep": block(PRIVATE, nested(1500)),
    "unencrypted-der": block("ENCRYPTED " + PRIVATE, DER),
    "no-openssh-magic": block("OPENSSH " + PRIVATE, noise(150, 0x6F)),
    "not-a-secret-key-packet": block("PGP " + PRIVATE + " BLOCK", noise(150, 0x15)),
    "redacted-words": redacted("...REDACTED..."),
    "redacted-brackets": redacted("[REDACTED]"),
    "redacted-dots": redacted("..."),
    "redacted-snip": redacted("<snip>"),
    "placeholder-sentence": (
        f"{MARKERS[0]}\n<paste the base64 body of your key here, one line>\n{MARKERS[1]}"
    ),
    "placeholder-run": f"{MARKERS[0]}\n{'x' * 64}\n{MARKERS[1]}",
    "elided": f"{MARKERS[0]} ... {MARKERS[1]}",
}
JOSE_FREE = [
    jwt({"typ": "JWT"}),
    jwt({"alg": 256}),
    segment({"alg": "HS256"}) + "." + segment({"sub": "1"}),
    jwt({"alg": "HS256"}) + "." + pick(URLSAFE, 8),
    ".".join(
        [segment({"alg": "dir"}), "", pick(URLSAFE, 16), pick(URLSAFE, 40), pick(URLSAFE, 22)],
    ),
    segment({"alg": "HS256"}) + ".." + pick(URLSAFE, 43),
    "ey" + pick(URLSAFE, 20) + "." + segment({"sub": "1"}) + "." + pick(URLSAFE, 43),
    "ey" + pick(URLSAFE, 15) + "." + segment({"sub": "1"}) + "." + pick(URLSAFE, 43),
]


@pytest.mark.parametrize("key", list(FAILING_STRUCTURE.values()), ids=list(FAILING_STRUCTURE))
def test_a_block_whose_body_is_no_key_is_reported_failing_its_structure(key: str) -> None:
    assert marked(key) == [("private_key", key, "fails its structure")]


def cut_off_cases() -> list[Any]:
    """A key cut off before its end marker, by the end of the value, by prose and by a later key."""

    key = cut(block(PRIVATE, DER))
    whole = block(PRIVATE, der(200, seed=8))

    return [
        pytest.param(f"{key}\n", [key], id="end of the value"),
        pytest.param(f"{key} (truncated)", [key], id="prose"),
        pytest.param(f"{key}\n\nthen\n\n{whole}", [key, whole], id="a later key"),
    ]


@pytest.mark.parametrize(("text", "keys"), cut_off_cases())
def test_a_block_cut_off_before_its_end_marker_is_found_up_to_its_body(
    text: str,
    keys: list[str],
) -> None:
    assert found(text) == [("private_key", key) for key in keys]


def test_a_cut_off_block_missing_body_lines_scores_below_the_whole_key() -> None:
    key = block(PRIVATE, DER)
    short = cut(key)[: cut(key).rindex("\n")]
    ((_, whole_score),) = scored(key)
    ((entity, short_score),) = scored(short)

    assert entity == "private_key"
    assert short_score < whole_score


def jwt_cases() -> list[tuple[str, str]]:
    """Texts each holding one JWT, and that JWT."""

    plain = jwt({"alg": "HS256", "typ": "JWT"})
    signed = jwt({"alg": "RS256"})
    unsecured = jwt({"alg": "none"}, signature="")
    encrypted = ".".join(
        [
            segment({"alg": "dir", "enc": "A256GCM"}),
            "",
            pick(URLSAFE, 16),
            pick(URLSAFE, 40),
            pick(URLSAFE, 22),
        ],
    )
    glued = jwt({"alg": "HS256"})
    ending_in_x = jwt({"alg": "HS256"}, signature=pick(URLSAFE, 42) + "X")

    return [
        (f"Authorization: Bearer {plain}", plain),
        (f"the token is {signed}. Next", signed),
        (f"token {unsecured} sent", unsecured),
        (f"token {encrypted} sent", encrypted),
        (f"x{glued} and {glued}", glued),
        (f"token {ending_in_x}.", ending_in_x),
    ]


@pytest.mark.parametrize(("text", "token"), jwt_cases(), ids=[text[:30] for text, _ in jwt_cases()])
def test_a_jwt_is_found_whole(text: str, token: str) -> None:
    assert found(text) == [("jwt", token)]


def not_jwt_cases() -> list[str]:
    """Texts that hold a dotted string and no JWT."""

    deep = '{"alg":"HS256","x":' + "[" * 100_000 + "]" * 100_000 + "}"
    encoded = base64.urlsafe_b64encode(deep.encode()).rstrip(b"=").decode()

    return [
        *(f"value {token} end" for token in JOSE_FREE),
        f"value {encoded}.{segment({'sub': '1'})}.{pick(URLSAFE, 43)} end",
        *(f"{before}{jwt({'alg': 'HS256'})}" for before in ("x", "_", "-", "a.")),
        f"{jwt({'alg': 'HS256'})}.x",
    ]


@pytest.mark.parametrize("text", not_jwt_cases(), ids=lambda text: text[:30])
def test_a_dotted_string_that_is_no_jwt_gives_no_finding(text: str) -> None:
    assert found(text) == []
