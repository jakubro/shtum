"""Names attached to values anywhere in text: SQL inserts, quoted pairs, lines and inline pairs."""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from itertools import accumulate


__all__ = ["Pair", "pairs"]

_KEY = r"[A-Za-z_][\w.-]{0,63}+"
_QUOTED = r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\''
_LINE_RE = re.compile(
    r"^(?P<indent>[ \t]*)(?:[-*>]+[ \t]+|\d+(?:\.\d+)*\.?[ \t]+)?(?:export[ \t]+)?\**[ \t]*"
    r"(?P<key>[A-Za-z][\w.-]*+(?:[ \t][A-Za-z][\w.-]*+){0,4}|" + _KEY + r")[ \t]*\**[ \t]*"
    r"(?P<separator>:|=)(?![:=/])[ \t]*\**[ \t]*",
    re.MULTILINE,
)
_LINE_SHAPE_RE = re.compile(r"[\w \t*>.-]*[:=]")
_QUOTED_PAIR_RE = re.compile(
    r"(?P<key>" + _QUOTED + r")\s*:\s*"
    r"(?P<value>" + _QUOTED + r"|-?\d[\d.eE+-]*\b|true\b|false\b|null\b|None\b|True\b|False\b)",
)
_INLINE_RE = re.compile(
    r"(?<![\w.$-])(?P<key>" + _KEY + r")[ \t]*(?P<separator>=|:)[ \t]*"
    r"(?P<value>" + _QUOTED + r"|[^\s,;&\"'<>(){}\[\]]+)",
)
_INSERT_RE = re.compile(
    r"\bINSERT\s+INTO\s+(?P<table>[\w.\"`\[\]]+)\s*\((?P<columns>[^()]*)\)\s*VALUES\s*",
    re.IGNORECASE,
)
_INSERT_GATE_RE = re.compile(r"INSERT\s+INTO")
_SQL_VALUE_RE = re.compile(r"'(?:[^']|'')*'|[^,()'\s][^,()']*")
_QUOTED_PAIR_GATE_RE = re.compile(r"[\"']\s*:")
_BRACE_RE = re.compile(_QUOTED + r"|[{}]")
_OPENING_KEY_RE = re.compile(r"(" + _QUOTED + r")\s*:\s*$")
_MID_LINE = 60
_KEY_WINDOW = 256
_QUOTES = "\"'"
_REMEMBERED = 1 << 14


@dataclass(frozen=True)
class Pair:
    """A name attached to a value in text: the value spans `start` to `end`, quotes left out.

    `parent` is the path of names around it, such as a YAML parent key or an SQL table; pairs
    sharing a `block` are siblings, as the columns of one table are.
    """

    key: str
    start: int
    end: int
    parent: tuple[str, ...]
    block: int


def pairs(text: str) -> list[Pair]:
    """Every name attached to a value in `text`: SQL inserts, quoted pairs, lines and inline pairs.

    A value two readings share is read once, by the first: an SQL insert, then a quoted key, then a
    line, then a pair inside a line.
    """

    if ":" not in text and "=" not in text and "VALUES" not in text.upper():
        return []

    found: list[Pair] = []

    for reading in (_inserts, _quoted, _lines):
        if not found:
            found = list(reading(text))
            continue

        spans = sorted((pair.start, pair.end) for pair in found)
        starts = [start for start, _ in spans]
        reach = list(accumulate((end for _, end in spans), max))
        found += [
            pair
            for pair in reading(text)
            if not (place := bisect_right(starts, pair.start)) or reach[place - 1] < pair.end
        ]

    return found


def _inserts(text: str) -> Iterator[Pair]:
    # Past ASCII, characters such as U+0131 match `INSERT` case-insensitively too.
    if text.isascii() and not _INSERT_GATE_RE.search(text.upper()):
        return

    for statement in _INSERT_RE.finditer(text):
        table = _unquoted_name(statement.group("table").split(".")[-1])
        columns = [_unquoted_name(column) for column in statement.group("columns").split(",")]
        position = statement.end()

        while position < len(text) and text[position] == "(":
            row, position = _row(text, position + 1)
            block = row[0][0] if row else position

            for column, (start, end) in zip(columns, row, strict=False):
                yield Pair(column, start, end, (table,), block)

            separator = re.compile(r"\s*,\s*").match(text, position)

            if separator is None:
                break

            position = separator.end()


def _row(text: str, position: int) -> tuple[list[tuple[int, int]], int]:
    values: list[tuple[int, int]] = []

    while position < len(text):
        while position < len(text) and text[position] in " \t\n,":
            position += 1

        if position >= len(text) or text[position] == ")":
            return values, position + 1

        match = _SQL_VALUE_RE.match(text, position)

        if match is None:
            return values, position

        start, end = match.span()
        written = match.group().rstrip()
        end = start + len(written)

        if written.startswith("'"):
            start, end = start + 1, end - 1

        values.append((start, end))
        position = match.end()

    return values, position


def _quoted(text: str) -> Iterator[Pair]:
    if not _QUOTED_PAIR_GATE_RE.search(text):
        return

    braces = _BRACE_RE.finditer(text) if "{" in text else iter(())
    brace = next(braces, None)
    stack: list[tuple[int, tuple[str, ...]]] = []

    for match in _QUOTED_PAIR_RE.finditer(text):
        while brace is not None and brace.start() < match.start():
            if brace.group() == "{":
                key = _OPENING_KEY_RE.search(
                    text,
                    max(0, brace.start() - _KEY_WINDOW),
                    brace.start(),
                )
                parent = stack[-1][1] if stack else ()
                stack.append((brace.start(), (*parent, key.group(1)[1:-1]) if key else parent))
            elif brace.group() == "}" and stack:
                stack.pop()

            brace = next(braces, None)

        opened, parent = stack[-1] if stack else (-1, ())
        start, end = _unquoted_span(match, "value")

        yield Pair(match.group("key")[1:-1], start, end, parent, opened)


def _lines(text: str) -> Iterator[Pair]:
    parents: list[tuple[int, str]] = []
    block, previous, position = 0, -2, 0

    for number, line in enumerate(text.split("\n")):
        if ":" not in line and "=" not in line:
            position += len(line) + 1
            continue

        match, inline = _read(line)

        if match is None and not inline:
            position += len(line) + 1
            continue

        block = position if previous != number - 1 else block
        previous = number

        if match is None:
            yield from (Pair(k, position + s, position + e, (), block) for k, s, e in inline)
            position += len(line) + 1
            continue

        indent = len(match.group("indent").expandtabs())

        while parents and parents[-1][0] >= indent:
            parents.pop()

        parent = tuple(name for _, name in parents)
        key, value = match.group("key"), line[match.end() :].rstrip(" \t")

        if match.group("separator") == ":" and not value:
            parents.append((indent, key))
        elif match.group("separator") == "=" and len(inline) > 1 and not _quoted_value(value):
            yield from (Pair(k, position + s, position + e, parent, block) for k, s, e in inline)
        else:
            start = position + match.end()
            start, end = _trimmed(text, start, start + len(value))

            if end > start:
                yield Pair(key, start, end, parent, block)

        position += len(line) + 1


@lru_cache(maxsize=_REMEMBERED)
def _read(line: str) -> tuple[re.Match[str] | None, tuple[tuple[str, int, int], ...]]:
    # `_LINE_SHAPE_RE` holds every character `_LINE_RE` reads before its separator: widen both.
    return _LINE_RE.match(line) if _LINE_SHAPE_RE.match(line) else None, tuple(_inline(line))


def _inline(line: str) -> Iterator[tuple[str, int, int]]:
    for match in _INLINE_RE.finditer(line):
        start, end = _unquoted_span(match, "value")

        if match.group("separator") == ":" and end - start > _MID_LINE:
            continue

        yield match.group("key"), start, end


def _quoted_value(value: str) -> bool:
    return len(value) >= 2 and value[0] in _QUOTES and value[-1] == value[0]


def _trimmed(text: str, start: int, end: int) -> tuple[int, int]:
    while end > start and text[end - 1] in ",;":
        end -= 1

    if _quoted_value(text[start:end]):
        return start + 1, end - 1

    while end > start and text[end - 1] == ".":
        end -= 1

    return start, end


def _unquoted_span(match: re.Match[str], group: str) -> tuple[int, int]:
    start, end = match.span(group)

    return (start + 1, end - 1) if match.group(group)[:1] in _QUOTES else (start, end)


def _unquoted_name(name: str) -> str:
    return name.strip().strip('"`[]')
