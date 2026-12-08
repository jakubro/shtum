"""Strings generated from a regular expression, so a rule's test example is never written down."""

from __future__ import annotations

import importlib
import random
import re
import string
from typing import Any


# The stdlib's own regex parser; typeshed describes it only under its deprecated `sre_parse` name.
constants = importlib.import_module("re._constants")
parser = importlib.import_module("re._parser")
PRINTABLE = [chr(code) for code in range(33, 127)]
CATEGORIES = {
    constants.CATEGORY_DIGIT: string.digits,
    constants.CATEGORY_NOT_DIGIT: string.ascii_letters,
    constants.CATEGORY_WORD: string.ascii_letters + string.digits + "_",
    constants.CATEGORY_NOT_WORD: " ",
    constants.CATEGORY_SPACE: " ",
    constants.CATEGORY_NOT_SPACE: string.ascii_letters + string.digits,
}
EXTRA_REPEATS = 8


def example(pattern: str, rng: random.Random) -> str:
    """One string `pattern` may match, drawn from printable ASCII; anchors are not honoured."""

    return _generate(parser.parse(pattern, re.ASCII), rng)


def _generate(tree: Any, rng: random.Random) -> str:
    out = []

    for op, value in tree:
        if op is constants.LITERAL:
            out.append(chr(value))
        elif op is constants.NOT_LITERAL:
            out.append(rng.choice([char for char in PRINTABLE if char != chr(value)]))
        elif op is constants.ANY:
            out.append(rng.choice([*PRINTABLE, " "]))
        elif op is constants.IN:
            out.append(rng.choice(_members(value)))
        elif op in {constants.MAX_REPEAT, constants.MIN_REPEAT}:
            low, high, item = value
            high = min(high, low + EXTRA_REPEATS)
            out.extend(_generate(item, rng) for _ in range(rng.randint(low, high)))
        elif op is constants.SUBPATTERN:
            out.append(_generate(value[3], rng))
        elif op is constants.BRANCH:
            out.append(_generate(rng.choice(value[1]), rng))
        elif op is not constants.AT:
            message = f"no generator for {op}"

            raise ValueError(message)

    return "".join(out)


def _members(items: list[tuple[Any, Any]]) -> list[str]:
    members: set[str] = set()
    negated = False

    for op, value in items:
        if op is constants.NEGATE:
            negated = True
        elif op is constants.LITERAL:
            members.add(chr(value))
        elif op is constants.RANGE:
            members.update(chr(code) for code in range(value[0], min(value[1], 126) + 1))
        elif op is constants.CATEGORY:
            members.update(CATEGORIES[value])
        else:
            message = f"no generator for {op} in a class"

            raise ValueError(message)

    return sorted(set(PRINTABLE) - members) if negated else sorted(members)
