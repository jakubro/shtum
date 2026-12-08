"""Self-describing credentials: private keys, JWTs, password hashes, URI passwords, auth headers."""

from __future__ import annotations

import base64
import binascii
import json
import re
from collections.abc import Callable, Iterator, Sequence

from ._engines import Column, candidates
from ._tiers import STRUCTURAL, VALIDATED
from ..types import Finding


__all__ = ["Credentials"]

_NAME = "credentials"
_ENTITIES = frozenset(
    {"access_token", "credential", "jwt", "password", "password_hash", "private_key"},
)

_PEM_BEGIN_RE = re.compile(r"-----BEGIN ((?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?)-----")
_PEM_BODY_RE = re.compile(r"(?:(?:\r?\n|\\[nr])[A-Za-z0-9+/=]+)*")
_PEM_LINE_RE = re.compile(r"\r?\n|\\[nr]")
_PEM_MIN_BASE64 = 40
_PEM_WRAPPING = "\"'`\\*,; \t"
_PEM_JOINED_RE = re.compile(r"^\+\s*[\"'`]|[\"'`]\s*\+$")
_PEM_ENCRYPTED_RE = re.compile(r"Proc-Type: ?4,ENCRYPTED")
_FAILS_STRUCTURE = "fails its structure"
_DER_DEPTH = 16
_OPENSSH_MAGIC = b"openssh-key-v1\x00"
_PGP_SECRET_KEY_TAGS = frozenset({5, 7})

_JWT_RE = re.compile(r"e[wy][A-Za-z0-9_-]{14,}(?:\.[A-Za-z0-9_-]*){2,4}")
_TOKEN_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")

_HASH_RES = tuple(
    re.compile(pattern)
    for pattern in (
        r"(?:bcrypt(?:_sha256)?\$)?\$2[abxy]?\$\d{2}\$[./A-Za-z0-9]{53}",
        (
            r"(?:argon2)?\$argon2(?:id|i|d)\$(?:v=\d+\$)?m=\d+,t=\d+,p=\d+"
            r"\$[A-Za-z0-9+/]{11,}\$[A-Za-z0-9+/]{16,}"
        ),
        r"\$scrypt\$ln=\d+,r=\d+,p=\d+\$[A-Za-z0-9+/.]{8,}\$[A-Za-z0-9+/.]{16,}",
        r"\$7\$[./A-Za-z0-9]{11,}\$[./A-Za-z0-9]{43}",
        r"\$g?y\$[./A-Za-z0-9]+\$[./A-Za-z0-9]+\$[./A-Za-z0-9]{43}",
        r"\$5\$(?:rounds=\d+\$)?[./A-Za-z0-9]{1,16}\$[./A-Za-z0-9]{43}",
        r"\$6\$(?:rounds=\d+\$)?[./A-Za-z0-9]{1,16}\$[./A-Za-z0-9]{86}",
        r"\$(?:1|apr1)\$[./A-Za-z0-9]{1,8}\$[./A-Za-z0-9]{22}",
        r"\$sha1\$\d+\$[./A-Za-z0-9]{1,64}\$[./A-Za-z0-9]{28}",
        r"\$pbkdf2(?:-sha(?:1|256|512))?\$\d+\$[./A-Za-z0-9+]{8,}\$[./A-Za-z0-9+]{16,}",
        r"pbkdf2_sha(?:1|256)\$\d+\$[A-Za-z0-9]{8,}\$[A-Za-z0-9+/]{27,}={0,2}",
        r"(?:pbkdf2:sha(?:1|256|512)(?::\d+)?|scrypt:\d+:\d+:\d+)\$[A-Za-z0-9]{8,}\$[0-9a-f]{40,}",
        (
            r"\{(?:SSHA(?:256|512)?|SHA(?:256|512)?|SMD5|CRYPT|PBKDF2(?:-SHA(?:256|512))?)\}"
            r"[A-Za-z0-9+/=.$]{16,}"
        ),
    )
)
_HASH_CHARS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789/+=$")

_SCHEME_END_RE = re.compile("://")
_USERINFO_PASSWORD_RE = re.compile(r"[^\s/?#@:\"<>\[\]{}\\]*:([^\s/?#@\"<>\[\]{}\\]+)@[^\s@]")
_QUERY_PASSWORD_RE = re.compile(
    r"[?&;](?:password|passwd|pwd|pass)=([^&;#\s\"'<>]+)",
    re.IGNORECASE,
)
_PLACEHOLDER_RE = re.compile(r"\$\{.*\}|\{\{.*\}\}|<.*>|%s|\$[A-Za-z_]\w*|\*+|[xX]+")
_BEARER_RE = re.compile(r"(?<![\w-])(?i:bearer)[ \t]+([A-Za-z0-9._~+/-]{16,}=*)(?![\w.~+/=-])")
_BASIC_RE = re.compile(r"(?<![\w-])(?i:basic)[ \t]+([A-Za-z0-9+/]{4,}={0,2})(?![\w+/=])")


class Credentials:
    """Finds credentials whose own text says what they are.

    Scores: 0.95 where the content decodes to what it declares - a private key's body to its key
    structure, a JWT's header to JSON naming an algorithm - and 0.8 where only its grammar matches:
    a password hash, a password in a URI, a key block whose body is encrypted under `Proc-Type`
    headers, a `Bearer` token of 16 characters or more mixing letter cases or holding a digit,
    reported as `access_token`, and a `Basic` value decoding to `user:password`, reported as
    `credential`. A key quoted line by line in source code is read through its quotes, `+` and
    continuation marks. Any other key block whose body does not parse as the key its label
    declares - redacted, truncated, a placeholder - scores 0.8 and is marked `fails its structure`.
    Public keys, certificates and bare digests are not reported.
    """

    @property
    def name(self) -> str:
        """`credentials`."""

        return _NAME

    @property
    def entities(self) -> frozenset[str]:
        """Every entity the detector reports."""

        return _ENTITIES

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Return the credentials found in each text, one list per text, in order."""

        return [[f for find, _ in _FINDERS for f in find(text)] for text in texts]

    def _detect_in(self, column: Column) -> list[list[Finding]]:
        found: list[list[Finding]] = [[] for _ in column.texts]

        for row, held in candidates(column, [precheck for _, precheck in _FINDERS]).items():
            text = column.texts[row]
            found[row] = [f for index in held for f in _FINDERS[index][0](text)]

        return found


def _private_keys(text: str) -> Iterator[Finding]:
    for begin in _PEM_BEGIN_RE.finditer(text):
        label = begin.group(1)
        footer = f"-----END {label}-----"
        following = _PEM_BEGIN_RE.search(text, begin.end())
        close = text.find(footer, begin.end(), following.start() if following else len(text))

        if close == -1:
            end = next(_PEM_BODY_RE.finditer(text, begin.end())).end()
            body = text[begin.end() : end]
        else:
            body = text[begin.end() : close]
            end = close + len(footer)

        payload = _pem_payload(body)
        placeholder = bool(_PLACEHOLDER_RE.fullmatch(payload))
        enough = len(payload) >= _PEM_MIN_BASE64

        if not payload or (close == -1 and (not enough or placeholder)):
            continue

        if enough and not placeholder and _declares(label, payload):
            yield Finding("private_key", begin.start(), end, VALIDATED, _NAME)
        elif enough and not placeholder and _PEM_ENCRYPTED_RE.search(body):
            yield Finding("private_key", begin.start(), end, STRUCTURAL, _NAME)
        else:
            yield Finding("private_key", begin.start(), end, STRUCTURAL, _NAME, _FAILS_STRUCTURE)


def _jwts(text: str) -> Iterator[Finding]:
    for match in _JWT_RE.finditer(text):
        start, token = match.start(), match.group()

        if text[start - 1 : start] in _TOKEN_CHARS or text[start - 1 : start] == ".":
            continue

        # A sentence's full stop reads as one more, empty, segment.
        for candidate in dict.fromkeys((token, token.rstrip("."))):
            end = start + len(candidate)
            parts = candidate.split(".")

            if len(parts) in {3, 5} and _ends(text, end, _TOKEN_CHARS) and _is_jose(parts):
                yield Finding("jwt", start, end, VALIDATED, _NAME)

                break


def _password_hashes(text: str) -> Iterator[Finding]:
    if "$" not in text and "{" not in text:
        return

    for pattern in _HASH_RES:
        if "$" not in text and not pattern.pattern.startswith(r"\{"):
            continue

        for match in pattern.finditer(text):
            start, end = match.span()

            if not (start and text[start - 1].isalnum()) and _ends(text, end, _HASH_CHARS):
                yield Finding("password_hash", start, end, STRUCTURAL, _NAME)


def _uri_passwords(text: str) -> Iterator[Finding]:
    userinfos = (
        _USERINFO_PASSWORD_RE.match(text, scheme.end())
        for scheme in _SCHEME_END_RE.finditer(text)
        if text[scheme.start() - 1 : scheme.start()].isalnum()
    )

    for match in (*userinfos, *_QUERY_PASSWORD_RE.finditer(text)):
        if match is None:
            continue

        password = match.group(1)

        # Punctuation closing a sentence or a bracket is not part of the value it follows.
        if not text[match.end(1) : match.end(1) + 1].strip():
            password = password.rstrip(".,:!?)]}")

        if password and not _PLACEHOLDER_RE.fullmatch(password):
            end = match.start(1) + len(password)

            yield Finding("password", match.start(1), end, STRUCTURAL, _NAME)


def _authorizations(text: str) -> Iterator[Finding]:
    # Past ASCII, characters such as U+0131 and U+017F match these words case-insensitively too.
    lowered = text.lower() if text.isascii() else None

    for match in _BEARER_RE.finditer(text) if lowered is None or "bearer" in lowered else ():
        token = match.group(1)

        if not _PLACEHOLDER_RE.fullmatch(token) and (
            any(char.isdigit() for char in token) or (token.lower() != token != token.upper())
        ):
            yield Finding("access_token", match.start(1), match.end(1), STRUCTURAL, _NAME)

    for match in _BASIC_RE.finditer(text) if lowered is None or "basic" in lowered else ():
        if _user_and_password(match.group(1)):
            yield Finding("credential", match.start(1), match.end(1), STRUCTURAL, _NAME)


def _user_and_password(value: str) -> bool:
    try:
        decoded = base64.b64decode(value + "=" * (-len(value) % 4), validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return False

    user, colon, password = decoded.rstrip("\r\n").partition(":")

    return bool(user and colon and password) and f"{user}:{password}".isprintable()


def _pem_payload(body: str) -> str:
    pieces = _PEM_LINE_RE.split(body)
    # What follows the BEGIN marker on its own line, such as a `fake` tag, is no part of the body.
    lines = [
        "".join(_unquoted(line).split()) for line in pieces[len(pieces) > 1 :] if ":" not in line
    ]
    lines = [line for line in lines if line]

    # An armoured PGP block ends its body with a line holding `=` and a checksum.
    if lines and lines[-1].startswith("="):
        lines.pop()

    return "".join(lines)


def _unquoted(line: str) -> str:
    stripped = _PEM_JOINED_RE.sub("", line.strip(_PEM_WRAPPING)).strip(_PEM_WRAPPING)

    return "" if stripped == "+" else stripped


def _declares(label: str, payload: str) -> bool:
    try:
        decoded = base64.b64decode(payload + "=" * (-len(payload) % 4), validate=True)
    except ValueError:
        return False

    if label == "OPENSSH PRIVATE KEY":
        return decoded.startswith(_OPENSSH_MAGIC)

    if label == "PGP PRIVATE KEY BLOCK":
        return bool(decoded[0] & 0x80) and _pgp_tag(decoded[0]) in _PGP_SECRET_KEY_TAGS

    return _der_key(label, decoded)


def _der_key(label: str, decoded: bytes) -> bool:
    try:
        tag, content, rest = _tlv(decoded)
        children = _children(content, 1)
    except ValueError:
        return False

    if tag != 0x30 or rest:
        return False

    if label == "ENCRYPTED PRIVATE KEY":
        return children == [0x30, 0x04]

    return children[:1] == [0x02]


def _children(content: bytes, depth: int) -> list[int]:
    if depth > _DER_DEPTH:
        message = "DER nested too deep"

        raise ValueError(message)

    tags = []

    while content:
        tag, inner, content = _tlv(content)

        if tag & 0x20:
            _children(inner, depth + 1)

        tags.append(tag)

    return tags


def _tlv(data: bytes) -> tuple[int, bytes, bytes]:
    if len(data) < 2:
        message = "truncated DER"

        raise ValueError(message)

    size, offset = data[1], 2

    if size & 0x80:
        width = size & 0x7F

        if not 0 < width <= 4 or len(data) < 2 + width:
            message = "unreadable DER length"

            raise ValueError(message)

        size, offset = int.from_bytes(data[2 : 2 + width]), 2 + width

    if len(data) < offset + size:
        message = "truncated DER"

        raise ValueError(message)

    return data[0], data[offset : offset + size], data[offset + size :]


def _pgp_tag(header: int) -> int:
    return header & 0x3F if header & 0x40 else (header >> 2) & 0x0F


def _is_jose(parts: list[str]) -> bool:
    header = _json_object(parts[0])

    if header is None or not isinstance(header.get("alg"), str):
        return False

    if len(parts) == 5:
        return isinstance(header.get("enc"), str)

    return bool(parts[1]) and _decoded(parts[1]) is not None


def _json_object(segment: str) -> dict[str, object] | None:
    decoded = _decoded(segment)

    if decoded is None:
        return None

    try:
        return json.loads(decoded)
    except (ValueError, RecursionError):
        return None


def _decoded(segment: str) -> bytes | None:
    try:
        return base64.urlsafe_b64decode(segment + "==")
    except binascii.Error:
        return None


def _ends(text: str, end: int, chars: frozenset[str]) -> bool:
    # A full stop ends a sentence, but followed by a token character it joins two tokens.
    after = text[end : end + 1]

    return not (after in chars or (after == "." and text[end + 1 : end + 2] in chars))


_FINDERS: tuple[tuple[Callable[[str], Iterator[Finding]], str], ...] = (
    (_private_keys, "-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY"),
    (_jwts, r"e[wy][A-Za-z0-9_-]{14,}\.[A-Za-z0-9_-]*\."),
    (_password_hashes, r"[$\{]"),
    (_uri_passwords, r"://|[?&;][pP]"),
    (_authorizations, r"(?i)bearer[ \t]|basic[ \t]"),
)
