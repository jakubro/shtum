"""Vendor the cl100k_base tokenizer ranks, checked against their pinned sha256 and repacked smaller.

The ranks file OpenAI publishes for tiktoken holds one `base64-token rank` line per token, the
ranks running from 0 without a gap. The package keeps the tokens alone, in rank order, each
behind one byte giving its length, which rebuilds the published file byte for byte; tiktoken's
licence, which its maintainers state covers the ranks files, is kept beside them.

Usage: python scripts/fetch_tokenizer.py
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import urllib.request
from pathlib import Path


FOLDER = Path(__file__).resolve().parents[1] / "src" / "shtum" / "detectors" / "_tokenizer"
RANKS_URL = "https://openaipublic.blob.core.windows.net/encodings/cl100k_base.tiktoken"
RANKS_SHA256 = "223921b76ee99bde995b7ff738513eef100fb51d18c93597a113bcffe865b2a7"
LICENSE_URL = (
    "https://raw.githubusercontent.com/openai/tiktoken/"
    "4e71bbe0c078468e00fefbf94b39849389f346e5/LICENSE"
)
LICENSE_SHA256 = "418cb499b436128d653d79941333a5437b7be2ea9213dcc2f04d15d5d2c51d86"


def pack(ranks_file: bytes) -> bytes:
    """The tokens of a ranks file in rank order, each after a byte holding its length, gzipped.

    Raises `ValueError` when the ranks do not run from 0 without a gap.
    """

    tokens = []

    for expected, line in enumerate(ranks_file.splitlines()):
        token, rank = line.split()

        if int(rank) != expected:
            message = (
                f"rank {int(rank)} where {expected} was expected; the ranks must be contiguous"
            )

            raise ValueError(message)

        tokens.append(base64.b64decode(token))

    buffer = io.BytesIO()

    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as handle:
        handle.write(b"".join(bytes([len(token)]) + token for token in tokens))

    return buffer.getvalue()


def unpack(packed: bytes) -> bytes:
    """The ranks file `pack` was given."""

    data = gzip.decompress(packed)
    lines = []
    offset = 0

    while offset < len(data):
        size = data[offset]
        token = data[offset + 1 : offset + 1 + size]
        lines.append(base64.b64encode(token) + b" " + str(len(lines)).encode())
        offset += 1 + size

    return b"\n".join(lines) + b"\n"


def update(folder: Path = FOLDER) -> dict[str, object]:
    """Fetch both pinned files, write the packed ranks, the licence and `source.toml`; return it."""

    ranks = _fetch(RANKS_URL, RANKS_SHA256)
    (folder / "cl100k_base.bin.gz").write_bytes(pack(ranks))
    (folder / "LICENSE").write_bytes(_fetch(LICENSE_URL, LICENSE_SHA256))
    source = {
        "name": "tiktoken cl100k_base",
        "url": RANKS_URL,
        "sha256": RANKS_SHA256,
        "license": "MIT",
        "license_url": LICENSE_URL,
        "license_sha256": LICENSE_SHA256,
        "license_scope": "https://github.com/openai/tiktoken/issues/92#issuecomment-1497875652",
        "tokens": len(ranks.splitlines()),
    }
    lines = [
        "# The vendored tokenizer ranks and their licence; written by scripts/fetch_tokenizer.py.",
        "",
    ]
    lines += [f"{key} = {json.dumps(value)}" for key, value in source.items()]
    (folder / "source.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return source


def _fetch(url: str, sha256: str) -> bytes:
    with urllib.request.urlopen(url, timeout=120) as response:
        body = response.read()

    if hashlib.sha256(body).hexdigest() != sha256:
        message = f"{url}: sha256 does not match the pinned {sha256}; nothing written"

        raise SystemExit(message)

    return body


if __name__ == "__main__":
    print(json.dumps(update(), indent=2))
