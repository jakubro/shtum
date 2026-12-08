"""Language packs: what a language's field names, value words and street addresses say, as data.

A pack is a TOML file for one language, documented key by key in `docs/PACKS.md`. `load` reads a
shipped pack by its language code, or any pack file by its path, and refuses a malformed one with a
message naming the file and the key.
"""

from __future__ import annotations

import os
import re
from collections.abc import Sequence
from functools import cache
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path

from ._pack import Addresses, Folding, Listed, Pack, Range, Rule
from ._parse import parse


__all__ = [
    "Addresses",
    "Folding",
    "Listed",
    "Pack",
    "Range",
    "Rule",
    "languages",
    "load",
    "shipped",
]

_LANGUAGE_RE = re.compile(r"[A-Za-z0-9_-]+")


def languages(
    language: str | os.PathLike[str] | Sequence[str | os.PathLike[str]],
) -> tuple[str | os.PathLike[str], ...]:
    """`language` as a tuple of shipped language codes and pack paths.

    Raises `TypeError` for anything but a code, a path or a sequence of them, and `ValueError` for
    an empty sequence.
    """

    if isinstance(language, str | os.PathLike):
        return (language,)

    if not isinstance(language, Sequence) or isinstance(language, bytes | bytearray):
        message = f"language takes a code, a pack path or a sequence of them, not {language!r}"

        raise TypeError(message)

    packs = tuple(language)

    for item in packs:
        if not isinstance(item, str | os.PathLike):
            message = f"language holds {item!r}, which is neither a code nor a pack path"

            raise TypeError(message)

    if not packs:
        message = "language names no pack; pass a code such as 'en'"

        raise ValueError(message)

    return packs


def load(pack: str | os.PathLike[str]) -> Pack:
    """The pack shipped for language code `pack`, or the pack file at path `pack`.

    Raises `ValueError` for an unknown language or a malformed pack, naming the file and the key.
    """

    if isinstance(pack, str):
        return _shipped_pack(pack)

    path = Path(pack)

    return parse(path.read_text(encoding="utf-8"), str(path))


def shipped() -> list[str]:
    """The language codes of the packs shipped with the package, sorted."""

    return sorted(
        p.name.removesuffix(".toml")
        for p in resources.files(__name__).iterdir()
        if p.name.endswith(".toml")
    )


@cache
def _shipped_pack(language: str) -> Pack:
    found: Traversable = resources.files(__name__).joinpath(f"{language}.toml")

    if not _LANGUAGE_RE.fullmatch(language) or not found.is_file():
        message = (
            f"no shipped field-name pack for {language!r}; shipped: {shipped()}; "
            "pass a pathlib.Path to load a pack file"
        )

        raise ValueError(message)

    return parse(found.read_text(encoding="utf-8"), str(found))
