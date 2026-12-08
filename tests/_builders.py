"""Builders several test files share: invented rule corpora and armoured private keys."""

from __future__ import annotations

import base64
import json
import random
import string
from pathlib import Path

from shtum import Taxonomy


REPO_ROOT = Path(__file__).resolve().parents[1]
CORPUS = REPO_ROOT / "src" / "shtum" / "detectors" / "rules" / "corpus"
TAXONOMY = (
    Taxonomy()
    .extend("quokka_key", ["api_key"])
    .extend("quokka_token", ["access_token"])
    .extend("numbat_key", ["api_key"])
)
KEY_CHARS = string.ascii_lowercase + string.digits
DASHES = "-" * 5
PRIVATE = "PRIVATE " + "KEY"


def pick(alphabet: str, length: int, seed: int = 7) -> str:
    """`length` characters drawn from `alphabet` by a seeded generator."""

    rng = random.Random(seed)

    return "".join(rng.choice(alphabet) for _ in range(length))


def key(seed: int = 7) -> str:
    """An invented provider's key: `qk_` and 24 random lower-case letters and digits."""

    return "qk_" + pick(KEY_CHARS, 24, seed)


def rule(rule_id: str, regex: str, **fields: object) -> dict[str, object]:
    """A rule reporting `quokka_key` at 0.9 behind the keyword `quokka`, unless overridden."""

    return {
        "id": rule_id,
        "entity": "quokka_key",
        "regex": regex,
        "keywords": ["quokka"],
        "score": 0.9,
        **fields,
    }


def corpus(directory: Path, *rules: dict[str, object], **global_filter: list[str]) -> Path:
    """A corpus file in the converter's shape holding `rules`, written under `directory`."""

    lines = ["[source]", 'name = "Testleaks"']

    if global_filter:
        lines += [
            "",
            "[filter]",
            *(f"{name} = {json.dumps(v)}" for name, v in global_filter.items()),
        ]

    for spec in rules:
        lines += [
            "",
            "[[rules]]",
            *(f"{field} = {json.dumps(value)}" for field, value in spec.items()),
        ]

    path = directory / "rules.toml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return path


def noise(length: int, first: int, seed: int = 7) -> bytes:
    """`length` seeded random bytes starting with the byte `first`."""

    rng = random.Random(seed)

    return bytes([first, *(rng.randrange(256) for _ in range(length - 1))])


def block(label: str, payload: bytes, newline: str = "\n", headers: tuple[str, ...] = ()) -> str:
    """An armoured block: `label` between its markers, `payload` in base64 lines of 64."""

    encoded = base64.b64encode(payload).decode()
    lines = [
        *headers,
        *([""] if headers else []),
        *(encoded[i : i + 64] for i in range(0, len(encoded), 64)),
    ]
    head = DASHES + "BEGIN " + label + DASHES
    tail = DASHES + "END " + label + DASHES

    return newline.join([head, *lines, tail])


def der_length(size: int) -> bytes:
    """The DER encoding of a length of `size` bytes, in its shortest form."""

    width = (size.bit_length() + 7) >> 3

    return bytes([size]) if size < 0x80 else bytes([0x80 + width]) + size.to_bytes(width, "big")


def der(length: int, seed: int = 7) -> bytes:
    """A DER sequence of `length` content bytes: one integer, each length in its shortest form."""

    for width in range(4):
        value = length - 2 - width

        if value > 0 and len(der_length(value)) == 1 + width:
            return (
                b"\x30"
                + der_length(length)
                + b"\x02"
                + der_length(value)
                + noise(value, 0x01, seed)
            )

    message = f"no integer fills {length} content bytes"

    raise ValueError(message)


def accented_key() -> str:
    """A private key block whose body holds one accented letter, so it cannot be base64 decoded."""

    head, body, tail = block(PRIVATE, DER).split("\n", 2)

    return f"{head}\n{body[:30]}\u00e9{body[30:]}\n{tail}"


DER = der(300)
