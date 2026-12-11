"""Person names in values, read from lists of the given and family names Wikidata records."""

from __future__ import annotations

import gzip
import re
import tomllib
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from importlib import resources
from itertools import pairwise

from .._tiers import PATTERN
from ...types import Finding


__all__ = ["PersonNames"]

_NAME = "people"
_ENTITIES = frozenset({"person_name"})
_LONE = 0.3
_LONE_MIN_CARRIERS = 100
_MAX_WORDS = 4
_WHOLE_VALUE_MAX = 100
_SPACES = frozenset({" ", "\xa0"})
_STARTS = frozenset({"Lu", "Lt", "Lo"})
_LOWER = frozenset({"Ll", "Lm"})
_BMP = 0x10000
_GEORGIAN = range(0x10D0, 0x1100)
_SUFFIXES = frozenset({"ii", "iii", "iv", "jr", "sr"})

_Word = tuple[int, int, str]


class PersonNames:
    """Finds person names with lists of given and family names; not part of the built-in set.

    Two to four words starting with a given name and ending with a family name score 0.5, as does
    `Family, Given` making up a whole value; a lone given name carried by at least 100 people
    scores 0.3 when it is the whole value, unless it is in lower case (Georgian, written without
    capitals, aside). After `Family, Given` come only listed names, initials and suffixes such as
    `Jr` or `III`. Words are in title case, initials and suffixes may be in capitals, or a value
    holding the name alone is in one case throughout. A name holding or followed by an organisation
    or place word is not reported, nor is a given-first name starting with an article, a preposition
    or a colour, nor a lone month or weekday; an ordinary word that is also a given name (`Grant`,
    `Max`, `Hall`) is, alone. The lists are Wikidata's (CC0): one-word names in their native script
    and in English, carried by at least ten people with a Wikidata entry. They favour names common
    among notable people, which leans European and historical, and miss names written without
    spaces between their parts, as Chinese and Japanese names often are.
    """

    def __init__(self) -> None:
        self._lists = _lists()

    @property
    def name(self) -> str:
        """`people`."""

        return _NAME

    @property
    def entities(self) -> frozenset[str]:
        """`person_name` alone."""

        return _ENTITIES

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Return the names found in each text, one list per text, in order."""

        return [_findings(text, self._lists) for text in texts]


@dataclass(frozen=True)
class _Lists:
    given: Mapping[str, int]
    family: frozenset[str]
    organisation: frozenset[str]
    first: frozenset[str]
    calendar: frozenset[str]


def _findings(text: str, lists: _Lists) -> list[Finding]:
    words_re, runs_re = _patterns()
    whole = text.strip()
    words = _words(words_re, text, 0, len(text)) if len(whole) <= _WHOLE_VALUE_MAX else []

    if (
        words
        and len(words) <= _MAX_WORDS
        and text[words[0][0] : words[-1][1]] == whole
        and (alone := _whole_value(text, words, whole, lists)) is not None
    ):
        return [alone]

    found = []

    for run in runs_re.finditer(text):
        found += _full_names(text, _words(words_re, text, *run.span()), whole, lists)

    return found


def _whole_value(text: str, words: list[_Word], whole: str, lists: _Lists) -> Finding | None:
    if len(words) == 1:
        word = words[0][2]
        carriers = _carriers(word, lists.given)

        if (
            carriers is not None
            and carriers >= _LONE_MIN_CARRIERS
            and _key(word) not in lists.calendar
            and not (word.islower() and not all(ord(char) in _GEORGIAN for char in word))
            and _cased(text, words, whole)
        ):
            return Finding("person_name", words[0][0], words[0][1], _LONE, _NAME)

        return None

    if text[words[0][1] : words[1][0]] == ", ":
        rest = words[1:]

        if (
            _known(words[0][2], lists.family)
            and _carriers(rest[0][2], lists.given) is not None
            and all(_listed(w, lists) or _tail(w) for *_, w in rest[1:])
            and _spaced(text, rest)
            and _clean(words, lists)
            and (
                _cased(text, words, whole)
                or (
                    all(_title(w) for *_, w in words[:2])
                    and all(_title(w) or (_tail(w) and w.isupper()) for *_, w in words[2:])
                )
            )
        ):
            return Finding("person_name", words[0][0], words[-1][1], PATTERN, _NAME)

        return None

    if _full_name(text, words, 0, whole, lists) == len(words):
        return Finding("person_name", words[0][0], words[-1][1], PATTERN, _NAME)

    return None


def _full_names(text: str, words: list[_Word], whole: str, lists: _Lists) -> list[Finding]:
    found = []
    index = 0

    while index < len(words):
        width = _full_name(text, words, index, whole, lists)

        if width:
            end = words[index + width - 1][1]
            found.append(Finding("person_name", words[index][0], end, PATTERN, _NAME))
            index += width
        else:
            index += 1

    return found


def _full_name(text: str, words: list[_Word], index: int, whole: str, lists: _Lists) -> int:
    first = words[index][2]

    if _carriers(first, lists.given) is None or _key(first) in lists.first:
        return 0

    for width in range(min(_MAX_WORDS, len(words) - index), 1, -1):
        run = words[index : index + width]
        after = words[index + width] if index + width < len(words) else None

        if (
            _spaced(text, run)
            and _known(run[-1][2], lists.family)
            and all(
                _carriers(w, lists.given) is not None or _known(w, lists.family)
                for _, _, w in run[1:-1]
            )
            and _clean([*run, after] if after and _spaced(text, [run[-1], after]) else run, lists)
            and _cased(text, run, whole)
        ):
            return width

    return 0


def _tail(word: str) -> bool:
    letter = unicodedata.normalize("NFC", word)

    return (len(letter) == 1 and letter.upper() != letter.lower()) or _key(word) in _SUFFIXES


def _listed(word: str, lists: _Lists) -> bool:
    return _carriers(word, lists.given) is not None or _known(word, lists.family)


def _clean(words: Sequence[_Word], lists: _Lists) -> bool:
    return not any(_key(word) in lists.organisation for _, _, word in words)


def _spaced(text: str, run: Sequence[_Word]) -> bool:
    return all(text[a[1] : b[0]] in _SPACES for a, b in pairwise(run))


def _cased(text: str, run: Sequence[_Word], whole: str) -> bool:
    if all(_title(word) for _, _, word in run):
        return True

    return text[run[0][0] : run[-1][1]] == whole and (
        all(word.isupper() for _, _, word in run) or all(word.islower() for _, _, word in run)
    )


def _title(word: str) -> bool:
    if not any(char.isupper() or char.islower() for char in word):
        return True

    return word[0].isupper() and any(char.islower() for char in word[1:])


def _carriers(word: str, given: Mapping[str, int]) -> int | None:
    key = _key(word)
    found = given.get(key)

    return given.get(_stripped(key)) if found is None else found


def _known(word: str, family: frozenset[str]) -> bool:
    key = _key(word)

    return key in family or _stripped(key) in family


def _key(word: str) -> str:
    return unicodedata.normalize("NFC", word).casefold()


def _stripped(name: str) -> str:
    if name.isascii() or not all(
        unicodedata.name(char, "").startswith("LATIN") for char in name if char.isalpha()
    ):
        return name

    kept = (char for char in unicodedata.normalize("NFKD", name) if not unicodedata.combining(char))

    return unicodedata.normalize("NFC", "".join(kept))


def _words(pattern: re.Pattern[str], text: str, start: int, end: int) -> list[_Word]:
    return [(m.start(), m.end(), m.group()) for m in pattern.finditer(text, start, end)]


@cache
def _lists() -> _Lists:
    folder = resources.files(__name__)
    given: dict[str, int] = {}

    for line in _lines(folder.joinpath("given.tsv.gz").read_bytes()):
        name, count = line.split("\t")
        given[name] = int(count)

    family = set(_lines(folder.joinpath("family.txt.gz").read_bytes()))

    for name, count in list(given.items()):
        given.setdefault(_stripped(name), count)

    family |= {_stripped(name) for name in family}
    vetoes = tomllib.loads(folder.joinpath("vetoes.toml").read_text(encoding="utf-8"))

    return _Lists(
        given=given,
        family=frozenset(family),
        organisation=frozenset(vetoes["organisation"]),
        first=frozenset(vetoes["first"]),
        calendar=frozenset(vetoes["calendar"]),
    )


def _lines(compressed: bytes) -> list[str]:
    return gzip.decompress(compressed).decode("utf-8").splitlines()


@cache
def _patterns() -> tuple[re.Pattern[str], re.Pattern[str]]:
    # `re` lacks \p{L} and \p{M}; generated classes stay in the BMP, where it tests them by bitmap.
    letters, marks, starts = _classes()
    rest = f"[{letters}{marks}]*"
    word = f"[{letters}]{rest}(?:['\\u2019-][{letters}]{rest})*"
    capital = f"[{starts}]{rest}(?:['\\u2019-][{letters}]{rest})*"

    return re.compile(word), re.compile(f"\\b{capital}(?:[ \\xa0]{capital})+")


def _classes() -> tuple[str, str, str]:
    ranges: dict[str, list[list[int]]] = {"letters": [], "marks": [], "starts": []}

    for code in range(_BMP):
        category = unicodedata.category(chr(code))
        kinds = ("letters", "starts") if category in _STARTS else ("marks",) * (category[0] == "M")
        kinds += ("letters",) * (category in _LOWER)

        for kind in kinds:
            spans = ranges[kind]

            if spans and spans[-1][1] == code - 1:
                spans[-1][1] = code
            else:
                spans.append([code, code])

    letters, marks, starts = (
        "".join(
            re.escape(chr(low)) if low == high else f"{re.escape(chr(low))}-{re.escape(chr(high))}"
            for low, high in ranges[kind]
        )
        for kind in ("letters", "marks", "starts")
    )

    return letters, marks, starts
