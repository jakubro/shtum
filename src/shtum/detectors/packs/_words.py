"""The words of a field name and of a value, as a pack reads them."""

from __future__ import annotations

import re
import unicodedata


__all__ = ["name_tokens", "normalized"]

_WORDING_RE = re.compile(r"[\W_]+")
_APOSTROPHES = str.maketrans("", "", "'\u2019")
_LOOKAHEAD = 2


def name_tokens(name: str) -> tuple[str, ...]:
    """Return `name` split into lower-case words at separators, case changes and digits."""

    text = unicodedata.normalize("NFKC", name)
    words: list[str] = []
    current: list[str] = []

    for index, char in enumerate(text):
        if not (char.isalnum() or unicodedata.category(char).startswith("M")):
            if current:
                words.append("".join(current))
                current = []

            continue

        if (
            current
            and char.isupper()
            and _starts_word(current[-1], text[index + 1 : index + 1 + _LOOKAHEAD])
        ):
            words.append("".join(current))
            current = []

        current.append(char)

    if current:
        words.append("".join(current))

    return tuple(word.casefold() for word in words)


def normalized(text: str) -> str:
    """Return `text` in lower case, apostrophes dropped, words separated by single spaces."""

    folded = unicodedata.normalize("NFKC", text).casefold().translate(_APOSTROPHES)

    return " ".join(_WORDING_RE.sub(" ", folded).split())


def _starts_word(previous: str, following: str) -> bool:
    if previous.islower() or previous.isdigit():
        return True

    return (
        previous.isupper()
        and len(following) == _LOOKAHEAD
        and following.isalpha()
        and following.islower()
    )
