"""A pack's `[addresses]` table: street formats and postcodes expanded from lists and patterns."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from functools import cache

from ._pack import Addresses
from ._validation import UNSUPPORTED_RE, as_type, need, require, word_lists


__all__ = ["address_formats"]

_ADDRESS_KEYS = frozenset(
    {"streets", "locality", "postcodes", "precheck", "postcode_precheck", "lists", "patterns"},
)
_PLACEHOLDER_RE = re.compile(r"(?<!\\[pP])\{([A-Za-z_][A-Za-z0-9_]*)(?::([A-Za-z]+))?\}")
_NAMED_GROUP_RE = re.compile(r"\(\?P?<([A-Za-z_]\w*)>")
_TYPE_GROUP = "type"
_EVERY_TEXT = ""


def address_formats(where: str, item: object) -> Addresses:
    """Return the `[addresses]` table `item` as compiled street and postcode patterns."""

    spec = as_type(where, item, dict, "`addresses` must be a table")
    require(where, spec, _ADDRESS_KEYS, frozenset({"streets"}))
    lists = {
        name: tuple(words)
        for name, words in word_lists(where, "lists", spec.get("lists", {})).items()
    }
    patterns = as_type(where, spec.get("patterns", {}), dict, "`patterns` must be a table")

    for name, pattern in patterns.items():
        need(f"{where}: patterns", name, isinstance(pattern, str) and pattern, "a regex")

    if clash := sorted(
        (set(lists) & set(patterns)) | ((set(lists) | set(patterns)) & set(_BUILT_IN)),
    ):
        message = f"{where}: {clash[0]!r} names two things; a list, a pattern and a built-in differ"

        raise ValueError(message)

    streets = spec["streets"]
    valid = isinstance(streets, list) and streets and all(isinstance(s, str) and s for s in streets)
    need(where, "streets", valid, "a non-empty list of regexes")
    names = spec.get("postcodes", [])
    valid = isinstance(names, list) and all(isinstance(name, str) for name in names)
    need(where, "postcodes", valid, "a list of pattern names")

    for name in names:
        if name not in patterns:
            message = f"{where}: postcodes: {name!r} names no pattern under [addresses.patterns]"

            raise ValueError(message)

    expand = _Expansion(where, lists, patterns)
    locality = spec.get("locality")
    need(where, "locality", locality is None or isinstance(locality, str), "a regex")
    prechecks = {key: spec.get(key, _EVERY_TEXT) for key in ("precheck", "postcode_precheck")}

    for key, precheck in prechecks.items():
        need(where, key, isinstance(precheck, str), "an RE2 regex")

    return Addresses(
        streets=tuple(
            expand.compiled(f"streets[{index}]", street, typed=True)
            for index, street in enumerate(streets)
        ),
        locality=None if locality is None else expand.compiled("locality", locality),
        postcode=(
            expand.compiled("postcodes", "|".join(f"{{{name}}}" for name in names))
            if names
            else None
        ),
        precheck=expand.precheck("precheck", prechecks["precheck"]),
        postcode_precheck=expand.precheck("postcode_precheck", prechecks["postcode_precheck"]),
    )


class _Expansion:
    def __init__(
        self,
        where: str,
        lists: Mapping[str, tuple[str, ...]],
        patterns: Mapping[str, str],
    ) -> None:
        self._where = where
        self._lists = lists
        self._patterns = patterns

    def compiled(self, key: str, template: str, *, typed: bool = False) -> re.Pattern[str]:
        expanded = self._expand(key, template, ())
        groups = _NAMED_GROUP_RE.findall(expanded)

        if any(group != _TYPE_GROUP for group in groups) or groups.count(_TYPE_GROUP) > typed:
            message = f"{self._where}: {key}: a named group may only be `(?P<type>...)`, once, in a street"

            raise ValueError(message)

        try:
            return re.compile(expanded)
        except re.error as error:
            message = f"{self._where}: {key}: not a regex ({error})"

            raise ValueError(message) from error

    def precheck(self, key: str, template: str) -> str:
        def listed(match: re.Match[str]) -> str:
            name, modifier = match.groups()

            if name not in self._lists:
                message = f"{self._where}: {key}: {{{name}}} names no list; a precheck reads lists"

                raise ValueError(message)

            return _alternation(self._lists[name], upper=modifier == "upper", nested=False)

        self._supported(key, template)

        return _PLACEHOLDER_RE.sub(listed, template)

    def _expand(self, key: str, template: str, within: tuple[str, ...]) -> str:
        self._supported(key, template)

        def replaced(match: re.Match[str]) -> str:
            name, modifier = match.groups()

            if modifier not in (None, "upper") or (modifier and name not in self._lists):
                message = f"{self._where}: {key}: `:{modifier}` follows only a list, as `:upper`"

                raise ValueError(message)

            if name in _BUILT_IN:
                return _BUILT_IN[name]()

            if name in self._lists:
                return _alternation(self._lists[name], upper=modifier == "upper")

            if name not in self._patterns:
                message = f"{self._where}: {key}: {{{name}}} names no list, pattern or built-in"

                raise ValueError(message)

            if name in within:
                message = f"{self._where}: {key}: pattern {name!r} refers to itself"

                raise ValueError(message)

            return f"(?:{self._expand(name, self._patterns[name], (*within, name))})"

        return _PLACEHOLDER_RE.sub(replaced, template)

    def _supported(self, key: str, template: str) -> None:
        if found := UNSUPPORTED_RE.search(template):
            message = (
                f"{self._where}: {key}: {found.group()!r} is outside RE2 syntax: "
                "no lookaround, backreference or conditional"
            )

            raise ValueError(message)


def _alternation(words: Sequence[str], *, upper: bool, nested: bool = True) -> str:
    spelled = set(words) | ({word.upper() for word in words} if upper else set())
    ordered = sorted(spelled, key=lambda w: (-len(w), w))

    if not nested:
        return "(?:" + "|".join(map(re.escape, ordered)) + ")"

    return "(?:" + _trie(ordered) + ")"


def _trie(words: Sequence[str]) -> str:
    groups: dict[str, list[str]] = {}

    for word in words:
        groups.setdefault(word[:1], []).append(word[1:])

    return "|".join(
        re.escape(char) if rests == [""] else f"{re.escape(char)}(?:{_trie(rests)})"
        for char, rests in groups.items()
    )


@cache
def _letters(test: str) -> str:
    runs: list[list[int]] = []

    for code in range(0x110000):
        char = chr(code)

        if char.isalpha() and getattr(char, test)():
            if runs and runs[-1][1] == code - 1:
                runs[-1][1] = code
            else:
                runs.append([code, code])

    return (
        "["
        + "".join(
            re.escape(chr(first))
            if first == last
            else f"{re.escape(chr(first))}-{re.escape(chr(last))}"
            for first, last in runs
        )
        + "]"
    )


_BUILT_IN = {
    "upper": lambda: _letters("isupper"),
    "lower": lambda: _letters("islower"),
}
