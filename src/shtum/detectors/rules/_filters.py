"""Betterleaks' rule filters: a small expression language, parsed once and run on each match.

A filter is a program of `let` bindings ending in one expression; when the expression holds, the
match is discarded. The language covers what the vendored corpus's filters use, and
`filter.setConfidence` sets the match's confidence. A function reading regular expressions takes
them as literals, compiled when the filter is parsed.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from ._filter_functions import FUNCTIONS
from ._filter_syntax import Parser, tokenize


__all__ = ["CONFIDENCES", "Context", "Program", "parse"]

CONFIDENCES = frozenset({"low", "medium", "high"})
_REGEX_FUNCTIONS = frozenset({"matchesAny", "filter.matchesAny", "filter.findMatch"})


@dataclass(frozen=True)
class Context:
    """One match as a filter reads it: the scanned text, the whole match's span and its secret."""

    text: str
    start: int
    end: int
    secret: str

    def finding(self) -> dict[str, object]:
        """The `finding` a filter indexes; offsets count code points of `text`."""

        before = self.text[: self.start]
        line_start = max(before.rfind("\n"), before.rfind("\r")) + 1
        ends = [
            i for i in (self.text.find("\n", self.end), self.text.find("\r", self.end)) if i >= 0
        ]
        line_end = min(ends, default=len(self.text))

        return {
            "secret": self.secret,
            "match": self.text[self.start : self.end].strip("\n"),
            "line": self.text[line_start:line_end],
            "fragment_raw": self.text,
            "match_start_idx": self.start,
            "match_end_idx": self.end,
            "match_line_start_idx": line_start,
            "match_line_end_idx": line_end,
        }


@dataclass(frozen=True)
class Program:
    """A parsed filter and the regular expressions it holds, compiled."""

    source: str
    bindings: tuple[tuple[str, Any], ...]
    body: Any
    regexes: Mapping[tuple[str, ...], re.Pattern[str]]

    def discards(self, context: Context) -> tuple[bool, str | None]:
        """Whether the filter discards the match, and the confidence it set, if any."""

        state = _State(self, {"finding": context.finding(), "attributes": {"path": ""}})

        for name, node in self.bindings:
            state.names[name] = state.evaluate(node)

        return bool(state.evaluate(self.body)), state.confidence


def parse(source: str, compile_pattern: Callable[[str], re.Pattern[str]]) -> Program:
    """Parse a filter, compiling each list of regular expressions with `compile_pattern`.

    Raises `ValueError` naming what the language here does not read.
    """

    parser = Parser(tokenize(source))
    bindings = []
    regexes: dict[tuple[str, ...], re.Pattern[str]] = {}
    known = {"finding", "attributes"}

    while parser.peek() == ("name", "let"):
        parser.take()
        name = parser.expect("name")
        parser.expect("op", "=")
        node = parser.expression()
        parser.expect("op", ";")
        _check(node, known, regexes, compile_pattern)
        bindings.append((name, node))
        known.add(name)

    body = parser.expression()
    parser.expect("end")
    _check(body, known, regexes, compile_pattern)

    return Program(source, tuple(bindings), body, regexes)


class _State:
    def __init__(self, program: Program, names: dict[str, Any]) -> None:
        self.program = program
        self.names = names
        self.confidence: str | None = None

    def evaluate(self, node: Any) -> Any:
        kind = node[0]

        if kind == "value":
            return node[1]

        if kind == "name":
            return self.names[node[1]]

        if kind == "list":
            return tuple(self.evaluate(item) for item in node[1])

        if kind == "?":
            return self.evaluate(node[2] if self.evaluate(node[1]) else node[3])

        if kind == "&&":
            return bool(self.evaluate(node[1])) and bool(self.evaluate(node[2]))

        if kind == "||":
            return bool(self.evaluate(node[1])) or bool(self.evaluate(node[2]))

        if kind == "!":
            return not self.evaluate(node[1])

        if kind == "neg":
            return -self.evaluate(node[1])

        if kind == "index":
            return self.evaluate(node[1])[self.evaluate(node[2])]

        if kind == "slice":
            held = self.evaluate(node[1])
            low = 0 if node[2] is None else self.evaluate(node[2])

            return held[low : len(held) if node[3] is None else self.evaluate(node[3])]

        if kind == "call":
            return self.call(_callee(node[1]), [self.evaluate(argument) for argument in node[2]])

        return _OPERATORS[kind](self.evaluate(node[1]), self.evaluate(node[2]))

    def call(self, name: str, arguments: list[Any]) -> Any:
        if name == "filter.setConfidence":
            self.confidence = _confidence(*arguments)

            return self.confidence

        if name.removeprefix("filter.") == "matchesAny":
            text, patterns = arguments

            return self.program.regexes[tuple(patterns)].search(text) is not None

        if name == "filter.findMatch":
            text, pattern = arguments
            found = self.program.regexes[(pattern,)].search(text)

            return "" if found is None else found.group()

        return FUNCTIONS[name](*arguments)


def _check(
    node: Any,
    known: set[str],
    regexes: dict[tuple[str, ...], re.Pattern[str]],
    compile_pattern: Callable[[str], re.Pattern[str]],
) -> None:
    kind = node[0]

    if kind == "value":
        return

    if kind == "name":
        if node[1] not in known:
            message = f"filter: no name {node[1]!r} is bound"

            raise ValueError(message)

        return

    if kind == "member":
        message = "filter: a member is read only as a function of `filter`"

        raise ValueError(message)

    if kind == "call":
        name = _callee(node[1])

        if name not in _KNOWN:
            message = f"filter: no function {name!r} in the language here"

            raise ValueError(message)

        if name in _REGEX_FUNCTIONS:
            patterns = node[2][1] if len(node[2]) == 2 else None

            if patterns is None or patterns[0] != "value":
                message = f"filter: {name} takes its regular expressions as a literal"

                raise ValueError(message)

            listed = patterns[1] if isinstance(patterns[1], tuple) else (patterns[1],)
            regexes[listed] = compile_pattern("|".join(f"(?:{p})" for p in listed))

        children = node[2]
    elif kind == "list":
        children = node[1]
    else:
        children = tuple(part for part in node[1:] if part is not None)

    for child in children:
        _check(child, known, regexes, compile_pattern)


def _callee(node: Any) -> str:
    if node[0] == "name":
        return node[1]

    if node[0] == "member" and node[1] == ("name", "filter"):
        return f"filter.{node[2]}"

    return "?"


def _confidence(value: str) -> str:
    if value not in CONFIDENCES:
        message = f"filter: confidence {value!r} is none of {sorted(CONFIDENCES)}"

        raise ValueError(message)

    return value


_KNOWN = frozenset({*FUNCTIONS, *_REGEX_FUNCTIONS, "filter.setConfidence"})
_OPERATORS: Mapping[str, Callable[[Any, Any], Any]] = {
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
    "<": lambda a, b: a < b,
    "<=": lambda a, b: a <= b,
    ">": lambda a, b: a > b,
    ">=": lambda a, b: a >= b,
    "+": lambda a, b: a + b,
    "-": lambda a, b: a - b,
}
