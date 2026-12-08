"""A language pack as parsed: its rules, value lists, ranges, folding and address formats."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from ._words import name_tokens, normalized


__all__ = [
    "MOSTLY",
    "SCORES",
    "Addresses",
    "Folding",
    "Listed",
    "Pack",
    "Range",
    "Rule",
]

SCORES = {"strong": 0.9, "weak": 0.4, "lowers": -0.9}
MOSTLY = 0.5
_ACCENTS = re.compile("[\u0300-\u036f]")


@dataclass(frozen=True)
class Rule:
    """A run of words at the end of a name, or anywhere in it, signalling an entity."""

    entity: str
    score: float
    tokens: tuple[str, ...]
    position: str
    not_after: frozenset[str]
    not_in_table: frozenset[str]

    @property
    def detail(self) -> str:
        """How a signal names the run behind it, as `first_name token`."""

        return f"{'_'.join(self.tokens)} token"

    def fits(self, words: tuple[str, ...], width: int) -> bool:
        """Whether the run's last `width` words of `words` stand where the rule allows."""

        return (
            self.position == "end"
            or (self.position == "whole" and width == len(words))
            or (self.position == "end-of-longer" and width < len(words))
        )


@dataclass(frozen=True)
class Listed:
    """Words and shapes a field's values may hold, giving or backing an entity."""

    entity: str
    words: frozenset[str]
    also: frozenset[str]
    backs: bool
    patterns: tuple[re.Pattern[str], ...] = ()

    def fits(self, texts: frozenset[str], written: Sequence[str] = ()) -> bool:
        """Whether `texts`, worded, include one of `words` and lie mostly within the list.

        A value of `written`, as the field holds it, shaped whole as one of `patterns` counts as
        one of `words`, worded as `texts` are.
        """

        shaped = {
            normalized(text)
            for text in written
            if any(pattern.fullmatch(text.strip()) for pattern in self.patterns)
        }
        held = (texts & self.words) | (texts & shaped)

        if not held:
            return False

        listed = (texts & self.words) | (texts & self.also) | (texts & shaped)

        return len(listed) > MOSTLY * len(texts)


@dataclass(frozen=True)
class Range:
    """Numbers within a range, most with at least `decimals` decimals, backing an entity."""

    entity: str
    low: float
    high: float
    decimals: int


@dataclass(frozen=True)
class Addresses:
    """A pack's street addresses and the postcodes found standing alone, compiled.

    `precheck` and `postcode_precheck` are RE2 patterns every text holding one matches; empty for
    every text.
    """

    streets: tuple[re.Pattern[str], ...]
    locality: re.Pattern[str] | None
    postcode: re.Pattern[str] | None
    precheck: str
    postcode_precheck: str


@dataclass(frozen=True)
class Folding:
    """How a pack reads spellings alike: accents stripped, then each fold's spelling rewritten."""

    strip_accents: bool = False
    folds: tuple[tuple[str, str], ...] = ()

    def tokens(self, name: str) -> tuple[str, ...]:
        """`name` split into lower-case words, each folded."""

        return tuple(map(self.fold, name_tokens(name)))

    def wording(self, text: str) -> str:
        """`text` as a value list compares it: lower case, words separated by single spaces."""

        return " ".join(map(self.fold, normalized(text).split()))

    def fold(self, word: str) -> str:
        """`word`, already lower case, with its accents stripped and the folds applied in order."""

        if self.strip_accents:
            word = unicodedata.normalize(
                "NFC",
                _ACCENTS.sub("", unicodedata.normalize("NFKD", word)),
            )

        for spelled, read in self.folds:
            word = word.replace(spelled, read)

        return word


@dataclass(frozen=True)
class Pack:
    """One language's pack, parsed: its name vocabulary, value words and address formats."""

    language: str
    folding: Folding
    compounds: bool
    head_first: bool
    rules: tuple[Rule, ...]
    ending: Mapping[tuple[str, ...], tuple[Rule, ...]]
    anywhere: tuple[Rule, ...]
    siblings: Mapping[str, frozenset[str]]
    abbreviations: Mapping[str, tuple[str, ...]]
    holders: frozenset[str]
    qualifiers: frozenset[str]
    words: frozenset[str]
    known: frozenset[str]
    parts: frozenset[tuple[str, ...]]
    fillers: frozenset[str]
    values: tuple[Listed, ...]
    ranges: tuple[Range, ...]
    addresses: Addresses | None
