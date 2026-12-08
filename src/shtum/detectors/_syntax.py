"""What a pattern's syntax guarantees of every match: how it opens, what it holds, which lines."""

from __future__ import annotations

import importlib
import re
from functools import cache
from typing import Any, TypeAlias


__all__ = ["line_local", "openings", "required_pair"]

_Summary: TypeAlias = tuple[bool, frozenset[str | None], frozenset[str | None], frozenset[str]]

_PARSER: Any = importlib.import_module("re._parser")
_OPS: Any = importlib.import_module("re._constants")
_OPENINGS = 64
_OPENING_WIDTH = 8
_ZERO_WIDTH = (_OPS.AT, _OPS.ASSERT, _OPS.ASSERT_NOT)
_REPEATS = (_OPS.MAX_REPEAT, _OPS.MIN_REPEAT, _OPS.POSSESSIVE_REPEAT)
_NEWLINE = ord("\n")
_UPPER = "A"
_DIGIT = "0"
_NEWLINE_CATEGORIES = (
    _OPS.CATEGORY_SPACE,
    _OPS.CATEGORY_NOT_DIGIT,
    _OPS.CATEGORY_NOT_WORD,
    _OPS.CATEGORY_LINEBREAK,
)


@cache
def openings(pattern: re.Pattern[str]) -> tuple[str, ...] | None:
    """Return the lower-case openings, one of which starts every match, or None when unknown."""

    parsed = _PARSER.parse(pattern.pattern, pattern.flags)
    found = _openings(list(parsed)) if parsed.getwidth()[0] else None

    if found is None:
        return None

    starts = {opening[:_OPENING_WIDTH] for opening, _ in found}

    return None if "" in starts else tuple(sorted(starts))


def line_local(pattern: re.Pattern[str]) -> bool:
    """Whether no match, lookarounds included, reads a line break or anchors at the end."""

    return _line_local(list(_PARSER.parse(pattern.pattern, pattern.flags)), pattern.flags)


def required_pair(pattern: re.Pattern[str]) -> str | None:
    """Return two classes (`A` for A-Z, `0` for a digit) side by side in every match, or None."""

    flags = pattern.flags
    _, _, _, pairs = _summary(list(_PARSER.parse(pattern.pattern, flags)), flags)

    return min(pairs, default=None)


def _openings(items: list[tuple[Any, Any]]) -> list[tuple[str, bool]] | None:
    # Each opening, lowered, and whether the items read whole: an incomplete one stops growing.
    found = [("", True)]

    for op, av in items:
        if not any(whole for _, whole in found):
            break

        if op in _ZERO_WIDTH:
            continue

        if op is _OPS.SUBPATTERN:
            inner = _openings(list(av[-1]))
        elif op is _OPS.BRANCH:
            branches = [_openings(list(branch)) for branch in av[1]]
            inner = None if None in branches else [o for b in branches if b for o in b]
        elif op is _OPS.LITERAL:
            inner = [(chr(av).lower(), True)]
        elif op is _OPS.IN and all(kind is _OPS.LITERAL for kind, _ in av):
            inner = [(char, True) for char in sorted({chr(code).lower() for _, code in av})]
        else:
            inner = [("", False)]

        if inner is None:
            return None

        found = [
            (opening + more, whole and complete) if whole else (opening, False)
            for opening, whole in found
            for more, complete in (inner if whole else [("", False)])
        ]

        if len(found) > _OPENINGS:
            return None

    return found


def _line_local(items: list[tuple[Any, Any]], flags: int) -> bool:
    for op, av in items:
        if op is _OPS.LITERAL:
            local = av != _NEWLINE
        elif op is _OPS.NOT_LITERAL:
            local = av == _NEWLINE
        elif op is _OPS.ANY:
            local = not flags & re.DOTALL
        elif op is _OPS.IN:
            local = not _holds_newline(av)
        elif op in _REPEATS:
            local = _line_local(list(av[2]), flags)
        elif op is _OPS.SUBPATTERN:
            local = _line_local(list(av[3]), (flags | av[1]) & ~av[2])
        elif op is _OPS.BRANCH:
            local = all(_line_local(list(branch), flags) for branch in av[1])
        elif op in (_OPS.ASSERT, _OPS.ASSERT_NOT):
            local = _line_local(list(av[1]), flags)
        elif op is _OPS.AT:
            local = av not in (_OPS.AT_END, _OPS.AT_END_STRING) or (
                av is _OPS.AT_END and bool(flags & re.MULTILINE)
            )
        else:
            local = False

        if not local:
            return False

    return True


def _holds_newline(items: list[tuple[Any, Any]]) -> bool:
    negated = held = False

    for kind, value in items:
        if kind is _OPS.NEGATE:
            negated = True
        elif kind is _OPS.LITERAL:
            held = held or value == _NEWLINE
        elif kind is _OPS.RANGE:
            held = held or value[0] <= _NEWLINE <= value[1]
        elif kind is _OPS.CATEGORY:
            held = held or value in _NEWLINE_CATEGORIES
        else:
            return True

    return held != negated


def _summary(items: list[tuple[Any, Any]], flags: int) -> _Summary:
    # Whether a match may be empty, the classes it may start and end with, the pairs it must hold.
    summary: _Summary = (True, frozenset(), frozenset(), frozenset())

    for op, av in items:
        summary = _joined(summary, _item(op, av, flags))

    return summary


def _item(op: Any, av: Any, flags: int) -> _Summary:
    if op in _ZERO_WIDTH:
        return (True, frozenset(), frozenset(), frozenset())

    if op is _OPS.SUBPATTERN:
        return _summary(list(av[3]), (flags | av[1]) & ~av[2])

    if op is _OPS.BRANCH:
        branches = [_summary(list(branch), flags) for branch in av[1]]

        return (
            any(empty for empty, _, _, _ in branches),
            frozenset().union(*(firsts for _, firsts, _, _ in branches)),
            frozenset().union(*(lasts for _, _, lasts, _ in branches)),
            frozenset.intersection(*(pairs for _, _, _, pairs in branches)),
        )

    if op in _REPEATS:
        low, _, body = av
        empty, firsts, lasts, pairs = _summary(list(body), flags)

        if not low:
            return (True, firsts, lasts, frozenset())

        twice = _joined((empty, firsts, lasts, pairs), (empty, firsts, lasts, pairs))

        return (empty, firsts, lasts, twice[3] if low > 1 else pairs)

    single = frozenset({_class(op, av, flags)})

    return (False, single, single, frozenset())


def _joined(left: _Summary, right: _Summary) -> _Summary:
    left_empty, left_firsts, left_lasts, left_pairs = left
    right_empty, right_firsts, right_lasts, right_pairs = right
    pairs = left_pairs | right_pairs

    if not (left_empty or right_empty) and len(left_lasts) == len(right_firsts) == 1:
        (last,), (first,) = left_lasts, right_firsts

        if last and first:
            pairs |= {last + first}

    return (
        left_empty and right_empty,
        left_firsts | (right_firsts if left_empty else frozenset()),
        right_lasts | (left_lasts if right_empty else frozenset()),
        pairs,
    )


def _class(op: Any, av: Any, flags: int) -> str | None:
    if op is _OPS.LITERAL:
        members = [(av, av)]
    elif op is _OPS.IN and all(kind in (_OPS.LITERAL, _OPS.RANGE) for kind, _ in av):
        members = [(value, value) if kind is _OPS.LITERAL else value for kind, value in av]
    elif op is _OPS.IN and av == [(_OPS.CATEGORY, _OPS.CATEGORY_DIGIT)]:
        return _DIGIT
    else:
        return None

    if all(ord("0") <= low and high <= ord("9") for low, high in members):
        return _DIGIT

    upper = all(ord("A") <= low and high <= ord("Z") for low, high in members)

    return _UPPER if upper and not flags & re.IGNORECASE else None
