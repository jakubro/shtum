"""A labelled secrets bench, generated from a seed at test time and never committed.

Each kind of credential, and each kind of value that only looks like one, is written into every
context `PER_CONTEXT` times. Every value is random and assembled from parts, so no literal here
reads as a live key to a secret scanner; tokens whose format defines a checksum or a structure carry
a valid one, so the bench measures detection rather than a format check. A line is the unit: a
credential's line is found when a finding on it counts at the command's default threshold.
"""

from __future__ import annotations

import base64
import json
import random
import string
import zlib
from collections.abc import Callable
from dataclasses import dataclass


SEED = 20261102
PER_CONTEXT = 6

_ALNUM = string.ascii_letters + string.digits
_BASE62 = string.digits + string.ascii_uppercase + string.ascii_lowercase
_HEX = "0123456789abcdef"
_BASE32 = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"
_B64 = _ALNUM + "+/"
_URLSAFE = _ALNUM + "-_"
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_WORDS = (
    "correct",
    "horse",
    "battery",
    "staple",
    "orange",
    "river",
    "window",
    "marble",
    "tiger",
    "lamp",
    "violet",
    "canyon",
)


@dataclass(frozen=True)
class BenchLine:
    """One labelled line: whether it holds a credential, of which kind, in which context."""

    kind: str
    category: str
    context: str
    line: int


@dataclass(frozen=True)
class BenchFile:
    """One context's file: its text and the label of each line holding a value."""

    context: str
    text: str
    lines: tuple[BenchLine, ...]


def secrets_bench(seed: int = SEED) -> tuple[BenchFile, ...]:
    """Every context's file of the bench generated from `seed`."""

    rng = random.Random(seed)
    placed: dict[str, list[tuple[str, str, str]]] = {context: [] for context in _CONTEXTS}

    for kind, table in (("positive", _positives()), ("negative", _negatives())):
        for category, (key, make) in table.items():
            for context, render in _CONTEXTS.items():
                for _ in range(PER_CONTEXT):
                    placed[context].append((kind, category, render(key, make(rng))))

    files = []

    for context, items in placed.items():
        rng.shuffle(items)
        lines = ["{"] if context == "json" else []
        labelled = []

        for kind, category, text in items:
            lines.append(text)
            labelled.append(BenchLine(kind, category, context, len(lines)))

        lines += ['  "end": true', "}"] if context == "json" else []
        files.append(BenchFile(context, "\n".join(lines) + "\n", tuple(labelled)))

    return tuple(files)


def checksummed(prefix: str, body: str) -> str:
    """A token of the GitHub and npm format: `prefix`, `body`, its CRC32 in six base62 digits."""

    return prefix + body + _base(zlib.crc32(body.encode()), _BASE62, 6)


def _positives() -> dict[str, tuple[str, Callable[[random.Random], str]]]:
    return {
        "github_pat_classic": (
            "GITHUB_TOKEN",
            lambda r: checksummed("gh" + "p_", _pick(r, _ALNUM, 30)),
        ),
        "github_pat_fine": (
            "GH_TOKEN",
            lambda r: "github" + "_pat_" + _pick(r, _ALNUM, 22) + "_" + _pick(r, _ALNUM, 59),
        ),
        "gitlab_pat": ("GITLAB_TOKEN", lambda r: "gl" + "pat-" + _pick(r, _ALNUM + "-_", 20)),
        "aws_access_key_id": ("AWS_ACCESS_KEY_ID", lambda r: "AK" + "IA" + _pick(r, _BASE32, 16)),
        "aws_secret_key": ("AWS_SECRET_ACCESS_KEY", lambda r: _pick(r, _ALNUM + "+/", 40)),
        "slack_bot_token": (
            "SLACK_BOT_TOKEN",
            lambda r: (
                "xo"
                + f"xb-{_pick(r, string.digits, 12)}-{_pick(r, string.digits, 13)}-"
                + _pick(r, _ALNUM, 24)
            ),
        ),
        "slack_webhook": (
            "SLACK_WEBHOOK",
            lambda r: (
                "https://hooks.slack.com/services/T"
                + _pick(r, string.ascii_uppercase + string.digits, 10)
                + "/B"
                + _pick(r, string.ascii_uppercase + string.digits, 10)
                + "/"
                + _pick(r, _ALNUM, 24)
            ),
        ),
        "live_secret_key": ("PAYMENT_SECRET_KEY", lambda r: "sk" + "_live_" + _pick(r, _ALNUM, 99)),
        "openai_key": (
            "OPENAI_API_KEY",
            lambda r: (
                "sk" + "-proj-" + _pick(r, _URLSAFE, 74) + "T3Blbk" + "FJ" + _pick(r, _URLSAFE, 74)
            ),
        ),
        "anthropic_key": (
            "ANTHROPIC_API_KEY",
            lambda r: "sk" + "-ant-api03-" + _pick(r, _URLSAFE, 93) + "AA",
        ),
        "google_api_key": ("GOOGLE_API_KEY", lambda r: "AI" + "za" + _pick(r, _URLSAFE, 35)),
        "npm_token": ("NPM_TOKEN", lambda r: checksummed("np" + "m_", _pick(r, _ALNUM, 30))),
        "pypi_token": ("PYPI_TOKEN", _pypi_token),
        "sendgrid_key": (
            "SENDGRID_API_KEY",
            lambda r: "S" + "G." + _pick(r, _URLSAFE, 22) + "." + _pick(r, _URLSAFE, 43),
        ),
        "huggingface_token": (
            "HF_TOKEN",
            lambda r: "h" + "f_" + _pick(r, string.ascii_letters, 34),
        ),
        "databricks_token": ("DATABRICKS_TOKEN", lambda r: "da" + "pi" + _pick(r, _HEX, 32)),
        "digitalocean_token": ("DO_TOKEN", lambda r: "do" + "p_v1_" + _pick(r, _HEX, 64)),
        "shopify_token": ("SHOPIFY_TOKEN", lambda r: "shp" + "at_" + _pick(r, _HEX, 32)),
        "azure_storage_conn": (
            "AZURE_STORAGE_CONNECTION_STRING",
            lambda r: (
                "DefaultEndpointsProtocol=https;AccountName=acme"
                + _pick(r, string.ascii_lowercase, 6)
                + ";Account"
                + "Key="
                + _pick(r, _B64, 86)
                + "==;EndpointSuffix=core.windows.net"
            ),
        ),
        "postgres_uri_password": (
            "DATABASE_URL",
            lambda r: f"postgres://app_user:{_pick(r, _ALNUM, 16)}@db.internal.example:5432/app",
        ),
        "jwt": ("SESSION_TOKEN", _jwt),
        "private_key_pem": ("TLS_KEY", _random_integer_rsa_key),
        "generic_random_b62_40": ("SECRET_KEY", lambda r: _pick(r, _ALNUM, 40)),
        "generic_random_b64_44": ("JWT_SIGNING_SECRET", lambda r: _pick(r, _B64, 43) + "="),
        "generic_hex_32": ("API_KEY", lambda r: _pick(r, _HEX, 32)),
        "generic_hex_64": ("WEBHOOK_SECRET", lambda r: _pick(r, _HEX, 64)),
        "generic_password_symbols": (
            "DB_PASSWORD",
            lambda r: _pick(r, _ALNUM, 10) + r.choice("#$%!@") + _pick(r, _ALNUM, 3),
        ),
        "generic_password_words": (
            "ADMIN_PASSWORD",
            lambda r: "-".join(r.sample(_WORDS, 4)) + str(r.randint(1, 99)),
        ),
        "basic_auth_header": (
            "AUTH_HEADER",
            lambda r: (
                "Basic " + base64.b64encode(f"admin:{_pick(r, _ALNUM, 12)}".encode()).decode()
            ),
        ),
        "bearer_header": ("AUTH_HEADER", lambda r: "Bearer " + _pick(r, _ALNUM, 48)),
    }


def _negatives() -> dict[str, tuple[str, Callable[[random.Random], str]]]:
    return {
        "uuid4": (
            "REQUEST_ID",
            lambda r: (
                f"{r.getrandbits(32):08x}-{r.getrandbits(16):04x}-4{r.getrandbits(12):03x}-"
                f"{0x8000 | r.getrandbits(14):04x}-{r.getrandbits(48):012x}"
            ),
        ),
        "git_sha": ("COMMIT", lambda r: _pick(r, _HEX, 40)),
        "sha256_digest": ("CHECKSUM", lambda r: "sha256:" + _pick(r, _HEX, 64)),
        "npm_integrity": ("integrity", lambda r: "sha512-" + _pick(r, _B64, 86) + "=="),
        "go_sum": ("go_sum", lambda r: "h1:" + _pick(r, _B64, 43) + "="),
        "ulid": ("EVENT_ID", lambda r: "01J" + _pick(r, _CROCKFORD, 23)),
        "objectid": ("DOC_ID", lambda r: "6" + _pick(r, _HEX, 23)),
        "env_reference": (
            "DB_PASSWORD",
            lambda r: r.choice(
                [
                    "${DB_PASSWORD}",
                    "$(cat /run/secrets/db)",
                    "{{ vault_db_password }}",
                    "%DB_PASSWORD%",
                ],
            ),
        ),
        "placeholder": (
            "API_KEY",
            lambda r: r.choice(
                ["<your-api-key>", "changeme", "xxxxxxxxxxxxxxxx", "your_token_here", "REPLACE_ME"],
            ),
        ),
        "aws_doc_example": ("AWS_ACCESS_KEY_ID", lambda _: "AK" + "IA" + "IOSFODNN7" + "EXAMPLE"),
        "camel_identifier": (
            "HANDLER",
            lambda r: "".join(word.capitalize() for word in r.sample(_WORDS, 5)) + "Factory",
        ),
        "semver_ua": (
            "USER_AGENT",
            lambda r: (
                f"Mozilla/5.0 (X11; Linux x86_64) Chrome/{r.randint(100, 140)}.0."
                f"{r.randint(1000, 7000)}.{r.randint(10, 200)}"
            ),
        ),
        "url_no_creds": (
            "HOMEPAGE",
            lambda r: (
                f"https://docs.example.com/{'/'.join(r.sample(_WORDS, 3))}?page={r.randint(1, 9)}"
            ),
        ),
        "base64_text": (
            "GREETING_B64",
            lambda r: base64.b64encode(" ".join(r.sample(_WORDS, 6)).encode()).decode(),
        ),
        "file_path": ("CONFIG_PATH", lambda r: "/etc/" + "/".join(r.sample(_WORDS, 3)) + ".yaml"),
        "public_key_ssh": (
            "DEPLOY_PUBKEY",
            lambda r: (
                "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAI" + _pick(r, _B64, 43) + " deploy@example.com"
            ),
        ),
    }


_CONTEXTS: dict[str, Callable[[str, str], str]] = {
    "env": lambda key, value: f"{key}={value}",
    "yaml": lambda key, value: f'{key.lower()}: "{value}"',
    "json": lambda key, value: f'  "{key.lower()}": "{value}",',
    "python": lambda key, value: f'{key} = "{value}"',
    "log": lambda _, value: f"2026-10-30T12:00:01Z INFO request completed value={value} status=200",
}


def _pick(rng: random.Random, alphabet: str, n: int) -> str:
    return "".join(rng.choice(alphabet) for _ in range(n))


def _base(value: int, alphabet: str, width: int) -> str:
    digits = ""

    while value:
        value, digit = divmod(value, len(alphabet))
        digits = alphabet[digit] + digits

    return digits.rjust(width, alphabet[0])


def _b64url(document: dict[str, object]) -> str:
    return (
        base64.urlsafe_b64encode(json.dumps(document, separators=(",", ":")).encode())
        .decode()
        .rstrip("=")
    )


def _jwt(rng: random.Random) -> str:
    header = _b64url({"alg": "HS256", "typ": "JWT"})
    payload = _b64url(
        {
            "sub": str(rng.randint(10**5, 10**6)),
            "iat": 1761000000 + rng.randint(0, 10**6),
            "role": "user",
        },
    )

    return f"{header}.{payload}.{_pick(rng, _URLSAFE, 43)}"


def _random_integer_rsa_key(rng: random.Random) -> str:
    sizes = (1, 256, 3, 256, 128, 128, 128, 128, 128)
    integers = b"".join(
        _der(0x02, bytes([rng.randint(1, 0x7F)]) + rng.randbytes(size - 1)) for size in sizes
    )
    body = base64.b64encode(_der(0x30, integers)).decode()
    lines = [body[i : i + 64] for i in range(0, len(body), 64)]

    return "\\n".join(
        ["-----BEGIN RSA " + "PRIVATE KEY-----", *lines, "-----END RSA " + "PRIVATE KEY-----"],
    )


def _der(tag: int, content: bytes) -> bytes:
    size = len(content)

    if size < 0x80:
        return bytes([tag, size]) + content

    width = (size.bit_length() + 7) >> 3

    return bytes([tag, 0x80 | width]) + size.to_bytes(width) + content


def _pypi_token(rng: random.Random) -> str:
    return "py" + "pi-" + base64.urlsafe_b64encode(_macaroon_v2(rng)).decode().rstrip("=")


def _macaroon_v2(rng: random.Random) -> bytes:
    caveat = json.dumps({"version": 1, "permissions": "user"}).encode()
    return (
        b"\x02"
        + _field(1, b"pypi.org")
        + _field(2, rng.randbytes(16).hex().encode())
        + b"\x00"
        + _field(2, caveat)
        + b"\x00"
        + b"\x00"
        + _field(6, rng.randbytes(32))
    )


def _field(kind: int, content: bytes) -> bytes:
    return bytes([kind]) + _varint(len(content)) + content


def _varint(value: int) -> bytes:
    out = b""

    while value >= 0x80:
        out += bytes([value & 0x7F | 0x80])
        value >>= 7

    return out + bytes([value])
