"""The syntax of a Betterleaks filter: its source split into tokens and read into a syntax tree."""

from __future__ import annotations

import json
import re
from typing import Any


__all__ = ["Parser", "tokenize"]

_TOKEN_RE = re.compile(
    r"\s+|//[^\n]*|/\*.*?\*/"
    r"|(?P<raw>`[^`]*`)"
    r'|(?P<string>"(?:[^"\\]|\\.)*")'
    r"|(?P<number>\d+(?:\.\d+)?)"
    r"|(?P<name>[A-Za-z_]\w*)"
    r"|(?P<op>&&|\|\||==|!=|<=|>=|[!<>+\-()\[\],;:?.=])",
    re.DOTALL,
)
_LEVELS = (("||",), ("&&",), ("==", "!=", "<", "<=", ">", ">="), ("+", "-"))


def tokenize(source: str) -> list[tuple[str, Any]]:
    """Return `source` as tokens ending in an `end` token; raise `ValueError` on unreadable text."""

    tokens: list[tuple[str, Any]] = []
    position = 0

    while position < len(source):
        match = _TOKEN_RE.match(source, position)

        if match is None:
            message = f"filter: unreadable at {source[position : position + 20]!r}"

            raise ValueError(message)

        position = match.end()
        kind, text = match.lastgroup, match.group()

        if kind == "raw":
            tokens.append(("string", text[1:-1]))
        elif kind == "string":
            tokens.append(("string", _string(text)))
        elif kind == "number":
            tokens.append(("number", float(text) if "." in text else int(text)))
        elif kind is not None:
            tokens.append((kind, text))

    return [*tokens, ("end", None)]


class Parser:
    """Reads a filter's tokens into the syntax tree `parse` checks and evaluates."""

    def __init__(self, tokens: list[tuple[str, Any]]) -> None:
        self.tokens = tokens
        self.position = 0

    def peek(self) -> tuple[str, Any]:
        """The next token, left in place."""

        return self.tokens[self.position]

    def take(self) -> tuple[str, Any]:
        """The next token, consumed."""

        token = self.tokens[self.position]
        self.position += 1

        return token

    def expect(self, kind: str, value: object = None) -> Any:
        """Consume a token of `kind` and `value` and return its value, or raise `ValueError`."""

        token = self.take()

        if token[0] != kind or (value is not None and token[1] != value):
            message = f"filter: expected {value or kind}, found {token[1]!r}"

            raise ValueError(message)

        return token[1]

    def expression(self) -> Any:
        """Consume one expression and return its syntax tree."""

        condition = self._binary(0)

        if not self._accept("?"):
            return condition

        chosen = self.expression()
        self.expect("op", ":")

        return ("?", condition, chosen, self.expression())

    def _accept(self, *values: str) -> str | None:
        token = self.peek()

        if token[0] == "op" and token[1] in values:
            self.take()

            return token[1]

        return None

    def _binary(self, level: int) -> Any:
        if level == len(_LEVELS):
            return self._unary()

        node = self._binary(level + 1)

        while operator := self._accept(*_LEVELS[level]):
            node = (operator, node, self._binary(level + 1))

        return node

    def _unary(self) -> Any:
        if self._accept("!"):
            return ("!", self._unary())

        if self._accept("-"):
            return ("neg", self._unary())

        return self._postfix()

    def _postfix(self) -> Any:
        node = self._primary()

        while True:
            if self._accept("("):
                node = ("call", node, tuple(self._items(")")))
            elif self._accept("["):
                node = self._index(node)
            elif self._accept("."):
                node = ("member", node, self.expect("name"))
            else:
                return node

    def _index(self, node: Any) -> Any:
        low = None if self.peek() == ("op", ":") else self.expression()

        if not self._accept(":"):
            self.expect("op", "]")

            return ("index", node, low)

        high = None if self.peek() == ("op", "]") else self.expression()
        self.expect("op", "]")

        return ("slice", node, low, high)

    def _items(self, closing: str) -> list[Any]:
        items = []

        while not self._accept(closing):
            items.append(self.expression())

            if not self._accept(","):
                self.expect("op", closing)
                break

        return items

    def _primary(self) -> Any:
        kind, value = self.take()

        if kind in ("string", "number"):
            return ("value", value)

        if (kind, value) in (("name", "true"), ("name", "false")):
            return ("value", value == "true")

        if kind == "name":
            return ("name", value)

        if (kind, value) == ("op", "("):
            node = self.expression()
            self.expect("op", ")")

            return node

        if (kind, value) == ("op", "["):
            items = self._items("]")

            if all(item[0] == "value" for item in items):
                return ("value", tuple(item[1] for item in items))

            return ("list", tuple(items))

        message = f"filter: unexpected {value!r}"

        raise ValueError(message)


def _string(literal: str) -> str:
    try:
        return json.loads(literal)
    except ValueError as error:
        message = f"filter: string {literal!r} holds an escape the language here does not read"

        raise ValueError(message) from error
