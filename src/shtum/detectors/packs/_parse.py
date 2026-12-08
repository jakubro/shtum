"""A pack file as TOML text: parsed into a `Pack`, or refused naming the file and the key."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Mapping, Sequence

from ._addresses import address_formats
from ._pack import SCORES, Folding, Listed, Pack, Range, Rule
from ._validation import UNSUPPORTED_RE, as_type, need, require, word_lists
from ._words import name_tokens


__all__ = ["parse"]

_POSITIONS = frozenset({"end", "whole", "end-of-longer", "anywhere"})
_PACK_KEYS = frozenset(
    {
        "language",
        "strip_accents",
        "folds",
        "compounds",
        "head_first",
        "heads",
        "siblings",
        "rules",
        "abbreviations",
        "holders",
        "qualifiers",
        "fillers",
        "values",
        "ranges",
        "addresses",
    },
)
_VALUES_KEYS = frozenset({"entity", "source", "words", "patterns", "also", "backs"})
_RANGE_KEYS = frozenset({"entity", "low", "high", "decimals"})
_RULE_KEYS = frozenset({"entity", "tier", "tokens", "position", "not_after", "not_in_table"})
_COMPLEMENTARY = frozenset({"whole", "end-of-longer"})


def parse(text: str, source: str) -> Pack:
    """Return the pack `text` holds; raise `ValueError` naming `source` and the key if malformed."""

    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        message = f"{source}: not a TOML pack ({error})"

        raise ValueError(message) from error

    require(source, data, _PACK_KEYS, frozenset({"language", "rules"}))
    language = data["language"]
    need(source, "language", isinstance(language, str) and language, "a non-empty string")
    folding = _folding(source, data)
    heads = {
        name: frozenset(folding.fold(_single(f"{source}: heads.{name}", word)) for word in words)
        for name, words in word_lists(source, "heads", data.get("heads", {})).items()
    }
    need(source, "rules", isinstance(data["rules"], list) and data["rules"], "a list of tables")
    rules = tuple(
        rule
        for index, spec in enumerate(data["rules"])
        for rule in _rules(f"{source}: rules[{index}]", spec, heads, folding)
    )
    _refuse_repeats(source, rules)
    siblings = {
        entity: frozenset(kinds)
        for entity, kinds in word_lists(source, "siblings", data.get("siblings", {})).items()
    }
    signalled = {rule.entity for rule in rules}

    for entity, kinds in sorted(siblings.items()):
        if missing := sorted(({entity} | kinds) - signalled):
            message = f"{source}: siblings: {missing[0]!r} is signalled by no rule"

            raise ValueError(message)

    compounds = as_type(
        source,
        data.get("compounds", False),
        bool,
        "`compounds` must be true or false",
    )
    head_first = as_type(
        source,
        data.get("head_first", False),
        bool,
        "`head_first` must be true or false",
    )
    ending: dict[tuple[str, ...], tuple[Rule, ...]] = {}

    for rule in rules:
        run = rule.tokens[::-1] if head_first else rule.tokens
        ending[run] = (*ending.get(run, ()), rule)

    holders = _words(source, "holders", data.get("holders", []), folding)
    qualifiers = _words(source, "qualifiers", data.get("qualifiers", []), folding)
    abbreviations = _abbreviations(source, data.get("abbreviations", {}), folding)
    words = frozenset(word for run in ending for word in run) | holders

    return Pack(
        language=language,
        folding=folding,
        compounds=compounds,
        head_first=head_first,
        rules=rules,
        ending=ending,
        anywhere=tuple(rule for rule in rules if rule.position == "anywhere"),
        siblings=siblings,
        abbreviations=abbreviations,
        holders=holders,
        qualifiers=qualifiers,
        words=words,
        known=words | qualifiers | set(abbreviations) | frozenset().union(*heads.values()),
        parts=frozenset(
            run[start:end]
            for run in {rule.tokens for rule in rules}
            for start in range(len(run))
            for end in range(start + 2, len(run) + 1)
        ),
        fillers=frozenset(
            map(
                folding.wording,
                word_lists(source, "fillers", {"fillers": data.get("fillers", [])})["fillers"],
            ),
        ),
        values=tuple(
            _listed(f"{source}: values[{index}]", spec, signalled, folding)
            for index, spec in enumerate(_tables(source, "values", data.get("values", [])))
        ),
        ranges=tuple(
            _range(f"{source}: ranges[{index}]", spec, signalled)
            for index, spec in enumerate(_tables(source, "ranges", data.get("ranges", [])))
        ),
        addresses=(
            address_formats(f"{source}: addresses", data["addresses"])
            if "addresses" in data
            else None
        ),
    )


def _folding(source: str, data: Mapping[str, object]) -> Folding:
    strip_accents = as_type(
        source,
        data.get("strip_accents", False),
        bool,
        "`strip_accents` must be true or false",
    )
    requirement = "`folds` must be a list of [spelling, reading] pairs of strings"
    folds = []

    for pair in as_type(source, data.get("folds", []), list, requirement):
        match pair:
            case [str(spelled), str(read)] if spelled:
                folds.append((spelled.casefold(), read.casefold()))
            case _:
                message = f"{source}: {requirement}"

                raise ValueError(message)

    return Folding(strip_accents, tuple(folds))


def _tables(source: str, key: str, item: object) -> list[object]:
    return as_type(source, item, list, f"`{key}` must be a list of tables")


def _listed(where: str, item: object, signalled: set[str], folding: Folding) -> Listed:
    spec = as_type(where, item, dict, "each value list must be a table")
    require(where, spec, _VALUES_KEYS, frozenset({"entity", "source"}))
    entity, source, backs = spec["entity"], spec["source"], spec.get("backs", False)
    need(where, "entity", isinstance(entity, str) and entity, "a non-empty string")
    need(where, "source", isinstance(source, str) and source, "a non-empty string")
    need(where, "backs", isinstance(backs, bool), "true or false")
    words, also = (
        frozenset(map(folding.wording, word_lists(where, key, {key: spec.get(key, [])})[key]))
        for key in ("words", "also")
    )
    patterns = tuple(
        _value_pattern(f"{where}: patterns[{index}]", pattern)
        for index, pattern in enumerate(
            word_lists(where, "patterns", {"patterns": spec.get("patterns", [])})["patterns"],
        )
    )
    need(where, "words", (words or patterns) and "" not in words, "a non-empty list of words")
    need(where, "also", "" not in also, "a list of words")

    if backs:
        _signalled(where, entity, signalled)

    return Listed(entity, words, also, backs, patterns)


def _value_pattern(where: str, pattern: str) -> re.Pattern[str]:
    if found := UNSUPPORTED_RE.search(pattern):
        message = (
            f"{where}: {found.group()!r} is outside RE2 syntax: "
            "no lookaround, backreference or conditional"
        )

        raise ValueError(message)

    try:
        return re.compile(pattern)
    except re.error as error:
        message = f"{where}: not a regex ({error})"

        raise ValueError(message) from error


def _range(where: str, item: object, signalled: set[str]) -> Range:
    spec = as_type(where, item, dict, "each range must be a table")
    require(where, spec, _RANGE_KEYS, _RANGE_KEYS)
    entity, low, high, decimals = (spec[key] for key in ("entity", "low", "high", "decimals"))
    need(where, "entity", isinstance(entity, str) and entity, "a non-empty string")

    for key in ("low", "high"):
        need(
            where,
            key,
            isinstance(spec[key], int | float) and not isinstance(spec[key], bool),
            "a number",
        )

    need(where, "high", low < high, "a number above `low`")
    whole = isinstance(decimals, int) and not isinstance(decimals, bool) and decimals >= 0
    need(where, "decimals", whole, "a whole number of zero or more")

    _signalled(where, entity, signalled)

    return Range(entity, float(low), float(high), decimals)


def _signalled(where: str, entity: str, signalled: set[str]) -> None:
    if entity not in signalled:
        message = f"{where}: {entity!r} is signalled by no rule"

        raise ValueError(message)


def _rules(
    where: str,
    item: object,
    heads: Mapping[str, frozenset[str]],
    folding: Folding,
) -> list[Rule]:
    spec = as_type(where, item, dict, "each rule must be a table")
    require(where, spec, _RULE_KEYS, frozenset({"entity", "tier", "tokens"}))
    entity, tier, tokens = spec["entity"], spec["tier"], spec["tokens"]
    position = spec.get("position", "end")
    need(where, "entity", isinstance(entity, str) and entity, "a non-empty string")
    need(where, "tier", tier in SCORES, f"one of {sorted(SCORES)}")
    need(where, "position", position in _POSITIONS, f"one of {sorted(_POSITIONS)}")
    strings = isinstance(tokens, list) and tokens and all(isinstance(t, str) for t in tokens)
    need(where, "tokens", strings, "a non-empty list of strings")
    vetoes = {
        key: _heads(where, key, spec.get(key), heads) for key in ("not_after", "not_in_table")
    }
    runs = [folding.tokens(token) for token in tokens]
    vetoed = [key for key in ("not_after", "not_in_table") if key in spec]

    if position == "anywhere" and vetoed:
        message = f"{where}: `{vetoed[0]}` applies to a run at the end of a name, not anywhere"

        raise ValueError(message)

    if position == "whole" and "not_after" in spec:
        message = f"{where}: `not_after` applies to a word before the run, which a whole name lacks"

        raise ValueError(message)

    if position == "end-of-longer" and "not_in_table" in spec:
        message = f"{where}: `not_in_table` applies to a bare name, which end-of-longer never is"

        raise ValueError(message)

    if () in runs:
        message = (
            f"{where}: `tokens` holds {tokens[runs.index(())]!r}, which has no letters or digits"
        )

        raise ValueError(message)

    return [
        Rule(entity, SCORES[tier], run, position, vetoes["not_after"], vetoes["not_in_table"])
        for run in runs
    ]


def _heads(
    where: str,
    key: str,
    value: object,
    heads: Mapping[str, frozenset[str]],
) -> frozenset[str]:
    if value is None:
        return frozenset()

    if not isinstance(value, str) or value not in heads:
        message = f"{where}: `{key}` must name a list under [heads]: {sorted(heads)}"

        raise ValueError(message)

    return heads[value]


def _abbreviations(source: str, item: object, folding: Folding) -> dict[str, tuple[str, ...]]:
    where = f"{source}: abbreviations"
    spelled = {}

    for short, full in as_type(source, item, dict, "`abbreviations` must be a table").items():
        words = folding.tokens(full) if isinstance(full, str) else ()
        need(where, short, words, "a string of one word or more")
        spelled[folding.fold(_one(where, short))] = words

    return spelled


def _words(source: str, key: str, item: object, folding: Folding) -> frozenset[str]:
    words = word_lists(source, key, {key: item})[key]

    return frozenset(folding.fold(_one(f"{source}: {key}", word)) for word in words)


def _one(where: str, word: str) -> str:
    tokens = name_tokens(word)

    if len(tokens) != 1:
        message = f"{where}: {word!r} is not one word"

        raise ValueError(message)

    return tokens[0]


def _single(where: str, word: str) -> str:
    tokens = name_tokens(word)

    if len(tokens) != 1:
        message = f"{where}: {word!r} is not one word; a head is the single token before a match"

        raise ValueError(message)

    return tokens[0]


def _refuse_repeats(source: str, rules: Sequence[Rule]) -> None:
    seen: dict[tuple[str, tuple[str, ...]], set[str]] = {}

    for rule in rules:
        positions = seen.setdefault((rule.entity, rule.tokens), set())

        if positions and (
            rule.position in positions or not positions | {rule.position} <= _COMPLEMENTARY
        ):
            message = f"{source}: {'_'.join(rule.tokens)!r} is listed twice for {rule.entity!r}"

            raise ValueError(message)

        positions.add(rule.position)
