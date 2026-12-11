"""Provider keys and tokens a secret-rule corpus finds, the vendored Betterleaks one by default."""

from __future__ import annotations

import math
import os
import re
import tomllib
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from functools import cache, cached_property
from importlib import resources
from itertools import accumulate
from pathlib import Path
from typing import Any, TypeAlias

from ._dialects import compile_pattern, engine_pattern
from ._filters import Context, Program, parse
from .._engines import Column
from .._syntax import openings
from .._tokenizer import token_ratio
from ...taxonomy import Taxonomy
from ...types import Finding


__all__ = ["Rules"]

CONFIDENCE = {"high": 0.9, "medium": 0.7, "low": 0.5}
SPECIFICITY = 100

_Trie: TypeAlias = dict[str, "_Trie"]
_Corpus: TypeAlias = tuple[str, tuple[re.Pattern[str], ...], tuple[str, ...], tuple["_Rule", ...]]


@dataclass(frozen=True)
class _Rule:
    id: str
    entity: str
    regex: str
    keywords: tuple[str, ...]
    score: float
    secret_group: int
    specificity: int
    min_entropy: float | None
    min_entropy_exclusive: bool
    max_token_ratio: float | None
    stop_patterns: tuple[re.Pattern[str], ...]
    stop_words: tuple[str, ...]
    require_patterns: tuple[re.Pattern[str], ...]
    require_words: tuple[str, ...]
    filter: str | None
    generic: bool

    @cached_property
    def pattern(self) -> re.Pattern[str]:
        return compile_pattern(self.regex)

    @cached_property
    def program(self) -> Program | None:
        return None if self.filter is None else parse(self.filter, compile_pattern)


@dataclass(frozen=True)
class _Match:
    rule: _Rule
    start: int
    end: int
    score: float


class Rules:
    """Finds provider keys and tokens with the rules of a secret-rule corpus.

    `corpus` is the path of a corpus file in the shape `scripts/convert_rules.py` writes; None reads
    the vendored Betterleaks corpus. A rule runs only on text holding one of its keywords, and its
    finding spans the secret part of the match. A match whose secret fails the rule's entropy floor,
    token-ratio ceiling, stop lists or required lists is dropped, as is one inside a match of a
    more specific rule; a rule carrying a filter program drops what it discards, and the confidence
    the program sets scores the match. A match of a generic rule is dropped wherever a match of a
    rule that is not generic overlaps it. Each finding names its rule as `<corpus>:<rule id>`.
    Overlapping matches of several rules are one finding over their union, under the nearest group
    their entities share, naming every rule; rules whose entities share no group are reported apart.
    `taxonomy` must know every rule's entity.
    """

    def __init__(
        self,
        corpus: str | os.PathLike[str] | None = None,
        *,
        taxonomy: Taxonomy | None = None,
    ) -> None:
        name, stop_patterns, stop_words, rules = (
            _vendored() if corpus is None else _load(Path(corpus).read_text(encoding="utf-8"))
        )
        known = Taxonomy() if taxonomy is None else taxonomy
        self._name = name
        self._chains = {rule.entity: (rule.entity, *known.ancestors(rule.entity)) for rule in rules}
        self._stop_patterns = stop_patterns
        self._stop_words = stop_words
        self._rules = rules
        self._by_keyword: dict[str, list[int]] = {}
        self._always = tuple(i for i, rule in enumerate(self._rules) if not rule.keywords)

        for index, rule in enumerate(self._rules):
            for keyword in rule.keywords:
                self._by_keyword.setdefault(keyword, []).append(index)

        self._keyword_res = _keyword_patterns(self._by_keyword)
        self._prefixes = {
            keyword: tuple(prefix for prefix in accumulate(keyword) if prefix in self._by_keyword)
            for keyword in self._by_keyword
        }
        self._entities = frozenset(group for chain in self._chains.values() for group in chain)
        self._engine_patterns: dict[str, tuple[str | None, ...]] = {}

    @property
    def name(self) -> str:
        """The corpus's name in lower case: `betterleaks` for the vendored one."""

        return self._name

    @property
    def entities(self) -> frozenset[str]:
        """Every rule's entity and the groups above it, under which a shared match is reported."""

        return self._entities

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Return the secrets the rules find in each text, one list per text, in order."""

        return [self._findings(text, self._candidates(text)) for text in texts]

    def _detect_in(self, column: Column) -> list[list[Finding]]:
        texts = column.texts
        gated = self._gated(column)
        if column.engine not in self._engine_patterns:
            self._engine_patterns[column.engine] = tuple(
                engine_pattern(rule.regex, column.engine) for rule in self._rules
            )

        patterns = self._engine_patterns[column.engine]
        candidates: dict[int, list[int]] = {}

        for index, rows in sorted(gated.items()):
            ordered = sorted(rows)
            pattern = patterns[index]
            matched = None if pattern is None else column.search(pattern, ordered)

            for row in ordered if matched is None else matched:
                candidates.setdefault(row, []).append(index)

        results: list[list[Finding]] = [[] for _ in texts]

        for row, indices in candidates.items():
            results[row] = self._findings(texts[row], indices)

        return results

    def _gated(self, column: Column) -> dict[int, set[int]]:
        texts = column.texts
        gated = {index: set(range(len(texts))) for index in self._always}

        keywords = [keyword for keyword in self._by_keyword if keyword]

        if not keywords:
            return gated

        ascii_only = all(keyword.isascii() for keyword in keywords)
        held = column.keywords(keywords) if ascii_only else None

        if held is not None:
            for keyword, rows in held.items():
                for index in self._by_keyword[keyword]:
                    gated.setdefault(index, set()).update(rows)

            return gated

        for row in column.holding(keywords) if ascii_only else range(len(texts)):
            for index in self._candidates(texts[row]):
                gated.setdefault(index, set()).add(row)

        return gated

    def _findings(self, text: str, candidates: Sequence[int]) -> list[Finding]:
        lowered = text.lower() if candidates else ""
        lowered = lowered if len(lowered) == len(text) else None
        matches = [
            match
            for index in candidates
            for match in self._matches(self._rules[index], text, lowered)
        ]
        kept = [m for m in matches if not any(_suppresses(other, m) for other in matches)]
        kept = [m for m in kept if not (m.rule.generic and any(_outranks(o, m) for o in kept))]
        claims: list[list[_Match]] = []

        for match in sorted(kept, key=lambda m: (m.start, m.end)):
            if claims and match.start < max(claimed.end for claimed in claims[-1]):
                claims[-1].append(match)
            else:
                claims.append([match])

        return [finding for claim in claims for finding in self._claimed(claim)]

    def _claimed(self, claim: list[_Match]) -> list[Finding]:
        shared = self._shared({match.rule.entity for match in claim})

        if shared is None:
            return [self._finding(match.rule.entity, [match]) for match in claim]

        return [self._finding(shared, claim)]

    def _finding(self, entity: str, claim: list[_Match]) -> Finding:
        return Finding(
            entity,
            min(match.start for match in claim),
            max(match.end for match in claim),
            max(match.score for match in claim),
            f"{self._name}:{'|'.join(sorted({match.rule.id for match in claim}))}",
        )

    def _candidates(self, text: str) -> list[int]:
        if not self._keyword_res:
            return list(self._always)

        lowered = text.lower()
        found = {
            k
            for first, pattern in self._keyword_res
            if first in lowered
            for rest in pattern.findall(lowered)
            for k in self._prefixes[first + rest]
        }

        return sorted({*self._always, *(i for keyword in found for i in self._by_keyword[keyword])})

    def _matches(self, rule: _Rule, text: str, lowered: str | None) -> Iterator[_Match]:
        for match in _found(rule.pattern, text, lowered):
            group = rule.secret_group or next(
                (index for index, value in enumerate(match.groups(), 1) if value),
                0,
            )
            secret = match.group(group)

            if not secret or not self._passes(rule, secret):
                continue

            if rule.program is None:
                yield _Match(rule, *match.span(group), rule.score)
                continue

            context = Context(text, match.start(), match.end(), secret)
            discarded, confidence = rule.program.discards(context)

            if not discarded:
                score = rule.score if confidence is None else CONFIDENCE[confidence]
                yield _Match(rule, *match.span(group), score)

    def _passes(self, rule: _Rule, secret: str) -> bool:
        lowered = secret.lower()

        if any(p.search(secret) for p in (*self._stop_patterns, *rule.stop_patterns)):
            return False

        if any(word in lowered for word in (*self._stop_words, *rule.stop_words)):
            return False

        if rule.require_patterns and not any(p.search(secret) for p in rule.require_patterns):
            return False

        if rule.require_words and not any(word in lowered for word in rule.require_words):
            return False

        if rule.max_token_ratio is not None and token_ratio(secret) >= rule.max_token_ratio:
            return False

        if rule.min_entropy is None:
            return True

        entropy = _entropy(secret)

        return (
            entropy > rule.min_entropy
            if rule.min_entropy_exclusive
            else entropy >= rule.min_entropy
        )

    def _shared(self, entities: set[str]) -> str | None:
        chains = [self._chains[entity] for entity in sorted(entities)]

        return next(
            (group for group in chains[0] if all(group in chain for chain in chains[1:])),
            None,
        )


@cache
def _vendored() -> _Corpus:
    # The vendored rules are known to compile, so each compiles when a text first holds a keyword.
    return _load(
        resources.files(__name__).joinpath("corpus", "rules.toml").read_text(encoding="utf-8"),
        checked=True,
    )


def _load(text: str, *, checked: bool = False) -> _Corpus:
    data = tomllib.loads(text)
    global_filter = data.get("filter", {})
    rules = tuple(_rule(spec) for spec in data["rules"])

    if not checked:
        for rule in rules:
            _ = rule.pattern, rule.program

    return (
        str(data["source"]["name"]).lower(),
        tuple(compile_pattern(pattern) for pattern in global_filter.get("stop_patterns", ())),
        tuple(word.lower() for word in global_filter.get("stop_words", ())),
        rules,
    )


def _rule(spec: Mapping[str, Any]) -> _Rule:
    return _Rule(
        id=str(spec["id"]),
        entity=str(spec["entity"]),
        regex=str(spec["regex"]),
        keywords=tuple(keyword.lower() for keyword in spec.get("keywords", ())),
        score=float(spec["score"]),
        secret_group=int(spec.get("secret_group", 0)),
        specificity=int(spec.get("specificity", SPECIFICITY)),
        min_entropy=spec.get("min_entropy"),
        min_entropy_exclusive=bool(spec.get("min_entropy_exclusive")),
        max_token_ratio=spec.get("max_token_ratio"),
        stop_patterns=tuple(compile_pattern(p) for p in spec.get("stop_patterns", ())),
        stop_words=tuple(spec.get("stop_words", ())),
        require_patterns=tuple(compile_pattern(p) for p in spec.get("require_patterns", ())),
        require_words=tuple(spec.get("require_words", ())),
        filter=str(spec["filter"]) if "filter" in spec else None,
        generic=bool(spec.get("generic")),
    )


def _keyword_patterns(keywords: Iterable[str]) -> tuple[tuple[str, re.Pattern[str]], ...]:
    tries: dict[str, _Trie] = {}

    for keyword in filter(None, keywords):
        node = tries.setdefault(keyword[0], {})

        for char in keyword[1:]:
            node = node.setdefault(char, {})

        node[""] = {}

    # One trie per first character: a scan skips to it, where a single trie is tried everywhere.
    return tuple(
        (first, re.compile(f"{re.escape(first)}(?=({_alternation(trie)}))"))
        for first, trie in sorted(tries.items())
    )


def _alternation(node: _Trie) -> str:
    branches = [re.escape(char) + _alternation(child) for char, child in node.items() if char]

    if not branches:
        return ""

    body = f"(?:{'|'.join(branches)})"

    return f"(?:{body})?" if "" in node else body


def _outranks(other: _Match, match: _Match) -> bool:
    return not other.rule.generic and other.start < match.end and match.start < other.end


def _suppresses(other: _Match, match: _Match) -> bool:
    return (
        other.rule.specificity > match.rule.specificity
        and other.start <= match.start
        and match.end <= other.end
    )


def _entropy(secret: str) -> float:
    data = secret.encode()
    counts = Counter(data)

    return -sum(n / len(data) * math.log2(n / len(data)) for n in counts.values())


def _found(pattern: re.Pattern[str], text: str, lowered: str | None) -> Iterator[re.Match[str]]:
    # As finditer: a match starts where one of the pattern's openings stands in the lowered text.
    starts = openings(pattern)

    if starts is None or lowered is None:
        yield from pattern.finditer(text)
        return

    reached = 0

    for position in sorted({at for start in starts for at in _occurrences(lowered, start)}):
        if position >= reached and (match := pattern.match(text, position)) is not None:
            reached = match.end()

            yield match


def _occurrences(text: str, word: str) -> Iterator[int]:
    at = text.find(word)

    while at >= 0:
        yield at

        at = text.find(word, at + 1)
