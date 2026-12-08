"""A random-looking secret no rule knows is flagged; identifiers random by design and words are not.

Every token, key and identifier here is generated at test time from a fixed seed.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import random
import string
import subprocess
import sys
import uuid
from functools import reduce
from pathlib import Path

import pytest

import shtum
from shtum import Scanner


ALNUM = string.ascii_letters + string.digits
URLSAFE = ALNUM + "-_"
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
BASE62 = string.digits + string.ascii_uppercase + string.ascii_lowercase
MOMENT = 1_768_000_000
COMPACT = "4111111111111111"
B64 = ALNUM + "+/"
OPENSSH_KEY_TYPES = (
    "ssh-rsa-cert-v01@openssh.com",
    "ssh-dss-cert-v01@openssh.com",
    "ecdsa-sha2-nistp256-cert-v01@openssh.com",
    "ecdsa-sha2-nistp384-cert-v01@openssh.com",
    "ecdsa-sha2-nistp521-cert-v01@openssh.com",
    "ssh-ed25519-cert-v01@openssh.com",
    "sk-ecdsa-sha2-nistp256@openssh.com",
    "sk-ecdsa-sha2-nistp256-cert-v01@openssh.com",
    "sk-ssh-ed25519@openssh.com",
    "sk-ssh-ed25519-cert-v01@openssh.com",
)


def token(seed: int, length: int = 32, alphabet: str = ALNUM) -> str:
    """A random string of `length` characters drawn from `alphabet`."""

    return "".join(random.Random(seed).choices(alphabet, k=length))


def ssh_body(name: str, seed: int) -> str:
    """The base64 body of an SSH key or certificate of type `name`: the name, then random bytes."""

    raw = name.encode()

    return base64.b64encode(
        len(raw).to_bytes(4) + raw + random.Random(seed).randbytes(280),
    ).decode()


def scored(text: str) -> list[tuple[str, str, float]]:
    """Each finding as its entity, the text it spans and its score, through the default scanner."""

    return [(f.entity, text[f.start : f.end], f.score) for f in Scanner().scan(text)]


def secrets(text: str) -> list[str]:
    """The text each `secret` finding spans, through the default scanner."""

    return [span for entity, span, _ in scored(text) if entity == "secret"]


def encoded(value: int, alphabet: str, width: int) -> str:
    """`value` written in `alphabet`, most significant digit first, padded to `width`."""

    digits = ""

    while value:
        value, digit = divmod(value, len(alphabet))
        digits = alphabet[digit] + digits

    return digits.rjust(width, alphabet[0])


def versioned_uuid(version: int, seed: int) -> str:
    """A UUID of `version` with the RFC 9562 variant, its other bits random."""

    bits = random.Random(seed).getrandbits(128)
    bits = (bits & ~(0xF << 76)) | (version << 76)
    bits = (bits & ~(0x3 << 62)) | (0x2 << 62)

    return str(uuid.UUID(int=bits))


def ulid(seed: int) -> str:
    """A ULID dated at `MOMENT` with a random tail."""

    return encoded(MOMENT * 1000, CROCKFORD, 10) + token(seed, 16, CROCKFORD)


def ksuid(moment: int, seed: int) -> str:
    """A KSUID dated at `moment` with a random payload."""

    payload = random.Random(seed).getrandbits(128)

    return encoded(((moment - 1_400_000_000) << 128) | payload, BASE62, 27)


def objectid(seed: int) -> str:
    """A Mongo ObjectId dated at `MOMENT` with a random tail."""

    return f"{MOMENT:08x}" + f"{random.Random(seed).getrandbits(64):016x}"


def hexdigest(seed: int) -> str:
    """A 160-bit random hex digest."""

    return f"{random.Random(seed).getrandbits(160):040x}"


def padded(seed: int) -> str:
    """Base64 of 29 random bytes, which ends in padding."""

    return base64.b64encode(random.Random(seed).randbytes(29)).decode()


def double_slash(*, inner: bool) -> str:
    """Base64 holding a double slash, which starts inside it or at its first character."""

    rng = random.Random(65)
    head = rng.randbytes(15) if inner else b""

    return base64.b64encode(head + b"\xff\xf3\x10" + rng.randbytes(13)).decode()


def found_cases() -> list[tuple[str, str, list[str]]]:
    """Each run flagged as one secret: a label, the text holding it and the spans expected."""

    inner = "/".join((token(60, 14), "5", token(61, 9), "Gw", token(62, 11), "x9", token(63, 8)))
    lower = string.ascii_lowercase + string.digits
    keys = f"/users/{versioned_uuid(4, 69)}/keys/"
    dashed = ["-".join(token(seed * 4 + part, 5, lower) for part in range(4)) for seed in range(20)]
    cases = [
        ("bare token", token(1), [token(1)]),
        ("readable prefix", f"session obs_{token(2)} expired", ["obs_" + token(2)]),
        ("padding", padded(3), [padded(3)]),
        ("padding then path word", f"{padded(71)}/download", [padded(71)]),
        (
            "padding then path word beside an identifier",
            f"/files/{versioned_uuid(4, 70)}/{padded(71)}/download",
            [padded(71)],
        ),
        ("padding after a path word", f"/files/{padded(71)}/download", ["/files/" + padded(71)]),
        (
            "ksuid dated before the format existed",
            ksuid(1_450_000_000, 39),
            [ksuid(1_450_000_000, 39)],
        ),
        ("capitals after a prefix", "KEY_" + token(40, 24, string.ascii_uppercase), None),
        (
            "base64 beside an identifier",
            f"/files/{versioned_uuid(4, 38)}/{token(37, 20)}/{token(38, 20)}",
            [f"{token(37, 20)}/{token(38, 20)}"],
        ),
        (
            "base64 across word-shaped pieces",
            f"/files/{versioned_uuid(4, 64)}/{inner}",
            [inner],
        ),
        (
            "double slash inside base64",
            f"/files/{versioned_uuid(4, 68)}/{double_slash(inner=True)}",
            [double_slash(inner=True)],
        ),
        (
            "double slash leading base64",
            f"/files/{versioned_uuid(4, 68)}/{double_slash(inner=False)}",
            [double_slash(inner=False)],
        ),
        (
            "token beside an identifier before a name",
            f"/files/{versioned_uuid(4, 48)}/{token(46)}/user_profile_photo_large",
            [token(46)],
        ),
        (
            "hex digests beside an identifier",
            f"/{versioned_uuid(4, 49)}/{hexdigest(47)}/keys/{hexdigest(47)}",
            [hexdigest(47), hexdigest(47)],
        ),
        (
            "token after a path word",
            f"/users/{versioned_uuid(4, 44)}/sessions/sess_{token(43)}",
            ["sess_" + token(43)],
        ),
        (
            "hex before a readable suffix",
            f"{random.Random(45).getrandbits(128):032x}_thumb",
            [f"{random.Random(45).getrandbits(128):032x}_thumb"],
        ),
        (
            "token in a path beside an identifier",
            f"/orders/{versioned_uuid(4, 34)}/{token(33)}",
            [token(33)],
        ),
        ("run shaped like a ksuid but later than any", "z" + token(15, 26), ["z" + token(15, 26)]),
        (
            "run shaped like an objectid but later than any",
            "ffffffff" + f"{random.Random(16).getrandbits(64):016x}",
            ["ffffffff" + f"{random.Random(16).getrandbits(64):016x}"],
        ),
        (
            "base64 of random bytes",
            base64.b64encode(random.Random(5).randbytes(30)).decode(),
            [base64.b64encode(random.Random(5).randbytes(30)).decode()],
        ),
        (
            "base64 of text without words",
            base64.b64encode(token(6, 30).encode()).decode(),
            [base64.b64encode(token(6, 30).encode()).decode()],
        ),
        (
            "an ssh key whose body names another algorithm",
            "ssh-rsa AAAAC3NzaC1lZDI1NTE5AAAAI" + token(3, 43, B64),
            ["AAAAC3NzaC1lZDI1NTE5AAAAI" + token(3, 43, B64)],
        ),
        (
            "a certificate body after another type",
            f"ssh-rsa-cert-v01@openssh.com {ssh_body('ssh-ed25519-cert-v01@openssh.com', 9)}",
            [ssh_body("ssh-ed25519-cert-v01@openssh.com", 9)],
        ),
        *(
            (f"prefixed hex {prefix}", prefix + versioned_uuid(4, 36).replace("-", ""), None)
            for prefix in ("key_", "tok_", "sk_")
        ),
        *(
            (
                f"path word {word!r} after the token",
                f"/files/{versioned_uuid(4, 71)}/{token(70)}/{word}",
                [token(70)],
            )
            for word in (
                "raw",
                "keys",
                "download",
                "user_profile_photo_large",
                "v2",
                "en",
                "pods",
                "",
            )
        ),
        *(
            (
                f"short path word {word} before the token",
                f"/files/{versioned_uuid(4, 77)}/{word}/{token(76)}",
                [token(76)],
            )
            for word in ("v2", "en", "pods", "2024")
        ),
        *(
            (
                f"short path word {word} before a hex digest",
                f"/{versioned_uuid(4, 79)}/{word}/{hexdigest(78)}",
                [hexdigest(78)],
            )
            for word in ("v1", "2024", "10", "id")
        ),
        *((f"dashed token {index}", value, [value]) for index, value in enumerate(dashed)),
        *(
            (f"dashed token {index} after a path word", f"{keys}{value}", [value])
            for index, value in enumerate(dashed)
        ),
    ]

    return [(label, text, spans if spans is not None else [text]) for label, text, spans in cases]


def clear_cases() -> list[tuple[str, str]]:
    """Each text holding no secret: a label and the text."""

    parts = {
        "<uuid>": versioned_uuid(4, 42),
        "<ulid>": ulid(35),
        "<objectid>": objectid(32),
        "<ksuid>": ksuid(MOMENT, 74),
    }
    templates = (
        "user_<ulid>",
        "<uuid>_thumb",
        "evt_<uuid>",
        "/files/<uuid>/avatar.png",
        "/items/<objectid>",
        "/v1/<ulid>",
        "/2024/10/<ulid>",
        "/Users/<uuid>",
        "s3://my-bucket/2024/<objectid>",
        "<ksuid>/quarterly-garden-report-draft",
    )
    declared = {
        "b64_86": token(1, 86, B64),
        "b64_27": token(2, 27, B64),
        "b64_43": token(3, 43, B64),
        "hex_64": token(4, 64, "0123456789abcdef"),
        "text_b64": base64.b64encode(b"tiger lamp violet canyon river window").decode(),
        "lines_b64": base64.b64encode(b"tiger lamp violet\ncanyon river window\n").decode(),
    }
    lines = (
        '"integrity": "sha512-{b64_86}=="',
        '"integrity": "sha1-{b64_27}="',
        "example.com/mod v1.2.3 h1:{b64_43}=",
        "image@sha256:{hex_64}",
        "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI{b64_43} deploy@example.com",
        "{text_b64}",
        "{lines_b64}",
    )
    words = (
        "Maria Lopez",
        "the telescope needs a new eyepiece before the transit",
        "how-to-align-the-telescope-mount-for-the-winter-sky",
        "/srv/observatory/charts/star-catalogue-northern.yaml",
        "observatory_booking_reference_number",
        "StarChartRendererFactoryBuilder",
        "correcthorsebatterystaple",
        "DE_FUEHRERSCHEIN",
    )

    return [
        ("a run of 15", token(6, 15)),
        ("a run of 513", token(7, 513)),
        ("a repeated pair of digits", "8" * 20 + "4" * 20),
        ("random digits", "".join(random.Random(8).choices(string.digits, k=40))),
        *(
            (f"uuid v{version} {form}", text)
            for version in range(1, 9)
            for form, text in (
                ("dashed", versioned_uuid(version, version)),
                ("plain", versioned_uuid(version, version).replace("-", "")),
                ("braced", "{" + versioned_uuid(version, version).upper() + "}"),
                ("urn", f"urn:uuid:{versioned_uuid(version, version)}"),
            )
        ),
        ("nil uuid", str(uuid.UUID(int=0))),
        ("max uuid", str(uuid.UUID(int=(1 << 128) - 1))),
        ("ulid", ulid(12)),
        ("lower-case ulid", ulid(12).lower()),
        ("ksuid", ksuid(MOMENT, 13)),
        ("objectid", objectid(14)),
        *(
            (template, reduce(lambda t, p: t.replace(*p), parts.items(), template))
            for template in templates
        ),
        ("digits then a readable suffix", "20240802192905466_export"),
        ("a readable prefix then digits", "order_6615650392321141244"),
        *((line, line.format(**declared)) for line in lines),
        *((text, text) for text in words),
    ]


FOUND = found_cases()
CLEAR = clear_cases()


@pytest.mark.parametrize(("label", "text", "spans"), FOUND, ids=[row[0] for row in FOUND])
def test_a_random_looking_run_is_one_secret_spanning_it(
    label: str,
    text: str,
    spans: list[str],
) -> None:
    assert secrets(text) == spans


@pytest.mark.parametrize(("label", "text"), CLEAR, ids=[row[0] for row in CLEAR])
def test_an_identifier_a_word_or_a_declared_value_is_no_secret(label: str, text: str) -> None:
    assert secrets(text) == []


@pytest.mark.parametrize("alphabet", [ALNUM, URLSAFE, ALNUM + "+/"])
@pytest.mark.parametrize("length", [16, 24, 41, 64])
def test_tokens_of_every_length_and_alphabet_are_found(alphabet: str, length: int) -> None:
    value = token(length, length, alphabet)

    assert secrets(f"X-Internal-Sig: {value}") == [value]


@pytest.mark.parametrize(
    "line",
    ["SESSION_SIGNING_SALT={}", "Cookie: sid={}; Path=/", "https://obs.example/cb?code={}&state=1"],
)
def test_a_token_after_an_equals_sign_is_found(line: str) -> None:
    value = token(30)

    assert secrets(line.format(value)) == [value]


def test_a_secret_scores_below_every_validated_or_rule_matched_finding() -> None:
    github = "gh" + "p_" + token(4, 36)
    stronger = scored(
        f"card 4111 1111 1111 1111, mail ada@example.org, call (312) 555-0142, key {github}",
    )
    weakest = min(score for _, _, score in stronger)
    (secret_score,) = (score for entity, _, score in scored(token(5)) if entity == "secret")

    assert {entity for entity, _, _ in stronger} == {
        "payment_card_number",
        "email_address",
        "phone_number",
        "github_pat",
    }
    assert secret_score < weakest


@pytest.mark.parametrize("digest", ["md5", "sha1", "sha256", "sha512"])
def test_a_bare_hex_digest_scores_below_a_random_token(digest: str) -> None:
    value = hashlib.new(digest, b"observatory").hexdigest()
    (digest_score,) = (s for e, span, s in scored(value) if e == "secret" and span == value)
    (token_score,) = (s for e, _, s in scored(token(5)) if e == "secret")

    assert digest_score < token_score


def jwt_text() -> str:
    """A compact JWS whose header names HS256."""

    def part(document: dict[str, object]) -> str:
        return base64.urlsafe_b64encode(json.dumps(document).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'HS256', 'typ': 'JWT'})}.{part({'sub': '1'})}.{token(10, 43, URLSAFE)}"


@pytest.mark.parametrize(
    ("text", "entities"),
    [
        ("gh" + "p_" + token(9, 36), ["github_pat"]),
        (jwt_text(), ["jwt"]),
        ("$2" + "b$12$" + token(11, 53, ALNUM + "./"), ["password_hash"]),
    ],
    ids=["provider key", "jwt", "password hash"],
)
def test_a_credential_a_rule_explains_is_not_also_a_random_one(
    text: str,
    entities: list[str],
) -> None:
    assert [entity for entity, _, _ in scored(text)] == entities


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            f"/users/{versioned_uuid(4, 81)}/{token(80)}/cc/{COMPACT}",
            [("secret", token(80)), ("payment_card_number", COMPACT)],
        ),
        (
            f"/users/{versioned_uuid(4, 73)}/{token(72)}/cards/{COMPACT}",
            [("secret", token(72)), ("payment_card_number", COMPACT)],
        ),
    ],
    ids=["short word between", "path word between"],
)
def test_a_token_and_a_card_number_in_one_path_are_both_found(
    text: str,
    expected: list[tuple[str, str]],
) -> None:
    assert [(entity, span) for entity, span, _ in scored(text)] == expected


@pytest.mark.parametrize("head", ["web-frontend", "etcd", "my-app", "argocd-server"])
def test_a_pod_name_beside_an_identifier_is_a_path_word(head: str) -> None:
    safe = "".join(sorted(set(string.ascii_lowercase + string.digits) - set("aeiouy013")))
    pods = [f"{head}-{token(seed, 10, safe)}-{token(seed + 1, 5, safe)}" for seed in range(20)]
    cluster = f"/clusters/{versioned_uuid(4, 52)}/namespaces/default/pods"

    assert [pod for pod in pods if secrets(f"{cluster}/{pod}")] == []


@pytest.mark.parametrize("name", OPENSSH_KEY_TYPES)
def test_an_openssh_certificate_or_fido_key_line_gives_only_its_comment(name: str) -> None:
    body = ssh_body(name, 8)

    assert len(body) <= 512
    assert [(e, s) for e, s, _ in scored(f"{name} {body} alice@example.com")] == [
        ("email_address", "alice@example.com"),
    ]


def test_the_detector_reads_its_tokenizer_with_no_network() -> None:
    script = (
        "import socket, sys\n"
        "attempts = []\n"
        "def refuse(*args, **kwargs):\n"
        "    attempts.append(args[:1])\n"
        "    raise OSError('no network in this test')\n"
        "socket.getaddrinfo = refuse\n"
        "socket.socket.connect = refuse\n"
        "from shtum.detectors import Randomness\n"
        "print(len(Randomness().detect([sys.argv[1]])[0]), attempts)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script, token(16)],
        env={**os.environ, "PYTHONPATH": str(Path(shtum.__file__).resolve().parents[1])},
        capture_output=True,
        text=True,
        check=True,
    )

    assert result.stdout == "1 []\n"
