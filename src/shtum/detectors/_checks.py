"""Offline checks a provider token's format defines: a checksum, or a structure that must parse."""

from __future__ import annotations

import base64
import binascii
import string
import zlib
from collections.abc import Callable
from dataclasses import replace

from ._tiers import VALIDATED
from ..taxonomy import Taxonomy
from ..types import Finding


def checked(finding: Finding, text: str, taxonomy: Taxonomy) -> Finding:
    """`finding` scored 0.95 or more when its token passes its format's check, marked when it fails.

    GitHub's `ghp_`, `gho_`, `ghu_`, `ghs_` and `ghr_` tokens and npm's `npm_` tokens end in a
    CRC32 of the 30 characters before it, in six base62 digits; a PyPI token's body is a version 2
    macaroon. A failing token is marked `fails its checksum` or `fails its structure`; a token of
    any other entity or of a shape its check does not cover, such as a GitHub App token in the
    longer format, or one already marked, is returned as it is. Nothing is sent anywhere.
    """

    if finding.special_use is not None:
        return finding

    held = next(
        (
            _CHECKS[key]
            for key in (finding.entity, *taxonomy.ancestors(finding.entity))
            if key in _CHECKS
        ),
        None,
    )

    if held is None:
        return finding

    check, reason = held
    passes = check(text[finding.start : finding.end])

    if passes is None:
        return finding

    if passes:
        return replace(finding, score=max(finding.score, VALIDATED))

    return replace(finding, special_use=reason)


_BASE62 = string.digits + string.ascii_uppercase + string.ascii_lowercase
_CHECKSUMMED_PREFIXES = ("ghp_", "gho_", "ghu_", "ghs_", "ghr_", "npm_")
_BODY = 30
_CHECKSUM = 6
_PYPI_PREFIX = "pypi-"
_MACAROON_VERSION = 2
_LOCATION, _IDENTIFIER, _VERIFICATION, _SIGNATURE = 1, 2, 4, 6
_SIGNATURE_SIZE = 32


def _crc32(token: str) -> bool | None:
    prefix = next((p for p in _CHECKSUMMED_PREFIXES if token.lower().startswith(p)), None)
    rest = token[len(prefix) :] if prefix else ""

    if len(rest) != _BODY + _CHECKSUM or not rest.isalnum():
        return None

    body, checksum = rest[:_BODY], rest[_BODY:]
    value, digits = zlib.crc32(body.encode()), ""

    while value:
        value, digit = divmod(value, len(_BASE62))
        digits = _BASE62[digit] + digits

    return digits.rjust(_CHECKSUM, "0") == checksum


def _macaroon(token: str) -> bool | None:
    if not token.startswith(_PYPI_PREFIX):
        return None

    body = token.removeprefix(_PYPI_PREFIX)

    try:
        data = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    except (binascii.Error, ValueError):
        return False

    return _macaroon_v2(data)


def _macaroon_v2(data: bytes) -> bool:
    try:
        if data[0] != _MACAROON_VERSION:
            return False

        position = _section(data, 1)

        while data[position] != 0:
            position = _section(data, position)

        if data[position + 1] != _SIGNATURE:
            return False

        size, position = _varint(data, position + 2)
    except (IndexError, ValueError):
        return False

    return size == _SIGNATURE_SIZE and position + size == len(data)


def _section(data: bytes, position: int) -> int:
    identified = False

    while (kind := data[position]) != 0:
        if kind not in (_LOCATION, _IDENTIFIER, _VERIFICATION):
            message = f"macaroon field type {kind} is none of version 2's"

            raise ValueError(message)

        size, position = _varint(data, position + 1)
        position += size
        identified = identified or kind == _IDENTIFIER

    if not identified:
        message = "a macaroon section holds no identifier"

        raise ValueError(message)

    return position + 1


def _varint(data: bytes, position: int) -> tuple[int, int]:
    value, shift = 0, 0

    while True:
        byte = data[position]
        position += 1
        value |= (byte & 0x7F) << shift
        shift += 7

        if not byte & 0x80:
            return value, position


_FAILS_CHECKSUM = "fails its checksum"
_FAILS_STRUCTURE = "fails its structure"
_CHECKS: dict[str, tuple[Callable[[str], bool | None], str]] = {
    "github_pat": (_crc32, _FAILS_CHECKSUM),
    "github_oauth": (_crc32, _FAILS_CHECKSUM),
    "github_app_token": (_crc32, _FAILS_CHECKSUM),
    "github_refresh_token": (_crc32, _FAILS_CHECKSUM),
    "npm_access_token": (_crc32, _FAILS_CHECKSUM),
    "pypi_upload_token": (_macaroon, _FAILS_STRUCTURE),
}
