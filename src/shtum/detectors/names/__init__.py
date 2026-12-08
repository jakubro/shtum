"""Signals from the names of a field, its table and its siblings, read from a language pack.

A pack names an entity, a tier and the token runs that signal it; a field name is split into
lowercase tokens, so `firstName`, `first_name` and `FIRST-NAME` all read `first name`, and each
token is folded as the pack folds its own words: a pack stripping accents and folding `oe` to `o`
reads `Staatsangehoerigkeit` as it reads the accented spelling. A run matches at the end of the name
unless the rule says otherwise, and where runs for several entities match, only the longest counts.

A pack reading head first, for a language naming what a field holds before whose it is, reads a
name from its last word to its first: `telephone_client` reads as `client telephone` would, so a
run matches at the start of the name, a veto reads the word after the run, and a table is named
by the first word of its own name, a schema before a dot left out. A first word that is a holder
or that the pack does not know, as in `client_telephone` or `cli_telephone`, may be set aside.

A name is also read with its abbreviations spelled out, digits split from the word they end, and
each glued word split into the pack's words where the split forms part of a run, or a word of
`holders` before a whole run: `cust_nm`, `street1`, `lastname` and `donorage` read `customer name`,
`street 1`, `last name` and `donor age`. A pack reading compound words splits any other word before
the longest pack word it ends in, again and again, so `Rechnungsadresse` reads `rechnungs adresse`
and a veto sees `rechnungs` as the word before the run. Then trailing numbers and words of
`qualifiers` are set aside one at a time, a qualifier staying after a word of `holders`: `street_2`
and `fax_no` read `street` and `fax`, while `recipient_no` stays a recipient's number. The reading
ending in the longest run counts, the earlier one on a tie.

A pack's `values` lists words a field's values may hold. Values, `fillers` such as `unknown` left
out, drawn mostly from one list whose `words` they include give its entity, a list's `also` words
counting only beside its own; a list that `backs` a name, and a numeric `ranges` entry, only add
to an entity the field's own name signals: `M` and `F`, a latitude's six decimals.
"""

from __future__ import annotations

import decimal
import os
import re
from collections.abc import Iterable, Iterator, Sequence

from ..packs import load
from ..packs._pack import MOSTLY, SCORES, Folding, Pack, Range, Rule
from ...types import Field, Signal


__all__ = ["FieldNames"]

_SIBLING_SCORE = 0.2
_REMEMBERED_NAMES = 65536
_MEMOIZED_VALUES = 4
_NUMBERED_RE = re.compile(r"(\D+?)(\d+)")
_MIN_PIECE = 2
_MIN_TAIL = 3


class FieldNames:
    """Signals what a field holds from its name, its table's name and its siblings' names.

    `pack` is a shipped language code, or the path of a pack file. Raises `ValueError` for an
    unknown language or a malformed pack, naming the file and the rule.
    """

    def __init__(self, pack: str | os.PathLike[str] = "en") -> None:
        self._pack = load(pack)
        self._entities = frozenset(
            item.entity for item in (*self._pack.rules, *self._pack.values, *self._pack.ranges)
        )
        self._remembered: dict[tuple[str, str | None], tuple[Signal, ...]] = {}
        self._valued_signals: dict[tuple[tuple[str, ...], frozenset[str]], tuple[Signal, ...]] = {}
        self._spellings: dict[str, tuple[str, ...]] = {}

    def __getstate__(self) -> dict[str, object]:
        """Pickle the pack alone; the names and values a detector has seen stay behind."""

        return {**self.__dict__, "_remembered": {}, "_valued_signals": {}, "_spellings": {}}

    @property
    def name(self) -> str:
        """`names:` and the pack's language."""

        return f"names:{self._pack.language}"

    @property
    def entities(self) -> frozenset[str]:
        """Every entity a rule, a value list or a range of the pack signals."""

        return self._entities

    def assess(self, field: Field, siblings: Sequence[Field] = ()) -> list[Signal]:
        """Return the signals `field`'s name gives, then those its siblings' names and values add.

        A signal below zero is evidence against its entity. A sibling adds to an entity the
        field's own name already signals, once for each kind of sibling the pack lists for it; a
        sibling with the field's own path is skipped. Values drawn mostly from a value list signal
        its entity as strongly as a name; a list backing a name, or a range, adds to an entity the
        name signals as a sibling does. Raises `ValueError` for an empty path.
        """

        own = list(self._named(*_name_and_table(field)))
        held = {signal.entity for signal in own if signal.score > 0}

        if not held:
            for sibling in siblings:
                if not sibling.path:
                    _name_and_table(sibling)

            return own + self._valued(field, held)

        beside: set[str] = set()

        for sibling in siblings:
            if sibling.path != field.path:
                beside |= {s.entity for s in self._named(*_name_and_table(sibling)) if s.score > 0}
        added = [
            Signal(entity, _SIBLING_SCORE, self.name, f"sibling: {kind}")
            for entity in sorted(held)
            for kind in sorted(beside & self._pack.siblings.get(entity, frozenset()))
        ]

        return own + added + self._valued(field, held)

    def _valued(self, field: Field, held: set[str]) -> list[Signal]:
        if len(field.values) > _MEMOIZED_VALUES:
            return self._read_values(field, held)

        key = (tuple([str(v) for v in field.values if v is not None]), frozenset(held))
        found = self._valued_signals.get(key)

        if found is None:
            if len(self._valued_signals) >= _REMEMBERED_NAMES:
                self._valued_signals.clear()

            found = self._valued_signals[key] = tuple(self._read_values(field, held))

        return list(found)

    def _read_values(self, field: Field, held: set[str]) -> list[Signal]:
        worded = _worded(field.values, self._pack.fillers, self._pack.folding)
        present = tuple(worded)
        texts = frozenset(worded.values())
        listed = [
            Signal(
                item.entity,
                _SIBLING_SCORE if item.backs else SCORES["strong"],
                self.name,
                f"values: {item.entity} words",
            )
            for item in self._pack.values
            if (not item.backs or item.entity in held) and item.fits(texts, present)
        ]
        ranged = [
            Signal(item.entity, _SIBLING_SCORE, self.name, f"values: {item.low:g} to {item.high:g}")
            for item in self._pack.ranges
            if item.entity in held and _within(item, present)
        ]

        return listed + ranged

    def _named(self, name: str, table_name: str | None) -> tuple[Signal, ...]:
        key = (name, table_name)
        found = self._remembered.get(key)

        if found is None:
            if len(self._remembered) >= _REMEMBERED_NAMES:
                self._remembered.clear()

            found = self._remembered[key] = self._own(name, table_name)

        return found

    def _own(self, name: str, table_name: str | None) -> tuple[Signal, ...]:
        pack = self._pack
        written = pack.folding.tokens(name)
        spelled = self._spelled_out(written)
        table = _table_words(table_name, pack)
        heard, said = (written[::-1], spelled[::-1]) if pack.head_first else (written, spelled)
        readings = (heard, said, *_trimmed(said, pack), *_unprefixed(said, pack))
        _, found = max((self._ending(words, table) for words in readings), key=lambda m: m[0])

        for rule in pack.anywhere:
            if _contains(written, rule.tokens) or _contains(spelled, rule.tokens):
                found.setdefault(
                    rule.entity,
                    Signal(rule.entity, rule.score, self.name, rule.detail),
                )

        return tuple(found[entity] for entity in sorted(found))

    def _spelled_out(self, words: tuple[str, ...]) -> tuple[str, ...]:
        spelled: list[str] = []

        for word in words:
            if (spelling := self._spellings.get(word)) is None:
                if len(self._spellings) >= _REMEMBERED_NAMES:
                    self._spellings.clear()

                spelling = self._spellings[word] = _spelling(word, self._pack)

            spelled += spelling

        return tuple(spelled)

    def _ending(
        self,
        words: tuple[str, ...],
        table: tuple[str, ...],
    ) -> tuple[int, dict[str, Signal]]:
        for width in range(len(words), 0, -1):
            fitting = [r for r in self._pack.ending.get(words[-width:], ()) if r.fits(words, width)]

            if fitting:
                return width, {r.entity: self._signal(r, words, width, table) for r in fitting}

        return 0, {}

    def _signal(
        self,
        rule: Rule,
        words: tuple[str, ...],
        width: int,
        table: tuple[str, ...],
    ) -> Signal:
        head = words[-width - 1] if width < len(words) else None

        if head is not None and head in rule.not_after:
            return Signal(rule.entity, SCORES["lowers"], self.name, f"{rule.detail} after {head}")

        named = table[0 if self._pack.head_first else -1] if table else None

        if head is None and named and _singulars(named) & rule.not_in_table:
            detail = f"{rule.detail} in table {'_'.join(table)}"

            return Signal(rule.entity, SCORES["lowers"], self.name, detail)

        return Signal(rule.entity, rule.score, self.name, rule.detail)


def _name_and_table(field: Field) -> tuple[str, str | None]:
    if not field.path:
        message = "a field's path is empty; its last segment is the field's name"

        raise ValueError(message)

    return field.path[-1], field.path[-2] if len(field.path) > 1 else None


def _table_words(table_name: str | None, pack: Pack) -> tuple[str, ...]:
    if table_name is None:
        return ()

    return pack.folding.tokens(table_name.rpartition(".")[2] if pack.head_first else table_name)


def _contains(words: tuple[str, ...], run: tuple[str, ...]) -> bool:
    return f" {' '.join(run)} " in f" {' '.join(words)} "


def _spelling(word: str, pack: Pack) -> tuple[str, ...]:
    if word in pack.abbreviations or word in pack.words:
        return tuple(pack.abbreviations.get(word, (word,)))

    numbered = _NUMBERED_RE.fullmatch(word)
    base, number = numbered.groups() if numbered else (word, "")
    spelled = (
        pack.abbreviations.get(base)
        or _glued(base, pack)
        or (_compound(base, pack) if pack.compounds else None)
        or (base,)
    )

    return (*spelled, number) if number else tuple(spelled)


def _glued(word: str, pack: Pack) -> tuple[str, ...] | None:
    pieces = _pieces(word, pack.words)

    if pieces is None or len(pieces) < 2:
        return None

    heard = pieces[::-1] if pack.head_first else pieces

    if pieces in pack.parts or any(
        heard[cut:] in pack.ending and pack.holders.issuperset(heard[:cut])
        for cut in range(1, len(heard))
    ):
        return pieces

    return None


def _compound(word: str, pack: Pack) -> tuple[str, ...] | None:
    tails: list[str] = []

    while tail := next(
        (
            word[cut:]
            for cut in range(1, len(word) - _MIN_TAIL + 1)
            if word[cut:] in pack.words and cut >= _MIN_PIECE
        ),
        None,
    ):
        tails.insert(0, tail)
        word = word[: -len(tail)]

    return (word, *tails) if tails else None


def _pieces(word: str, words: frozenset[str]) -> tuple[str, ...] | None:
    fewest: dict[int, tuple[str, ...] | None] = {len(word): ()}

    for start in range(len(word) - 1, -1, -1):
        found = [
            (word[start:end], *rest)
            for end in range(len(word), start + _MIN_PIECE - 1, -1)
            if word[start:end] in words and (rest := fewest[end]) is not None
        ]
        fewest[start] = min(found, key=len, default=None)

    return fewest[0]


def _trimmed(words: tuple[str, ...], pack: Pack) -> Iterator[tuple[str, ...]]:
    while len(words) > 1 and (
        words[-1].isdigit() or (words[-1] in pack.qualifiers and words[-2] not in pack.holders)
    ):
        words = words[:-1]

        yield words


def _unprefixed(words: tuple[str, ...], pack: Pack) -> Iterator[tuple[str, ...]]:
    if (
        pack.head_first
        and len(words) > 1
        and (words[-1] in pack.holders or words[-1] not in pack.known)
    ):
        yield words[:-1]
        yield from _trimmed(words[:-1], pack)


def _worded(
    values: Iterable[object],
    fillers: frozenset[str],
    folding: Folding,
) -> dict[str, str]:
    return {
        text: wording
        for text in dict.fromkeys(str(v) for v in values if v is not None)
        if (wording := folding.wording(text)) and wording not in fillers
    }


def _within(item: Range, values: Sequence[str]) -> bool:
    numbers = [number for number in map(_number, values) if number is not None]

    if not numbers or len(numbers) < len(values):
        return False

    within = all(item.low <= value <= item.high for value, _ in numbers)
    precise = sum(decimals >= item.decimals for _, decimals in numbers)

    return within and precise > MOSTLY * len(numbers)


def _number(text: str) -> tuple[float, int] | None:
    try:
        number = decimal.Decimal(text.strip())
    except decimal.InvalidOperation:
        return None

    exponent = number.as_tuple().exponent

    if not isinstance(exponent, int):
        return None

    return float(number), max(0, -exponent)


def _singulars(word: str) -> frozenset[str]:
    forms = {word, word.removesuffix("s"), word.removesuffix("es")}

    if word.endswith("ies"):
        forms.add(word.removesuffix("ies") + "y")

    return frozenset(forms)
