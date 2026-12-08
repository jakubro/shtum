"""Read an upstream rule filter into the checks a value scanner can evaluate."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field


_SECRET = r'finding\["secret"\]'
_ENTROPY_RE = re.compile(rf"(?:filter\.)?entropy\({_SECRET}\)\s*(<=|<)\s*([0-9.]+)")
_TOKEN_RATIO_RE = re.compile(rf"(?:filter\.)?tokenRatio\({_SECRET}\)\s*>=\s*([0-9.]+)")
_TOKEN_EFFICIENCY_RE = re.compile(rf"(?:filter\.)?failsTokenEfficiency\({_SECRET}\)")
_LIST_RE = re.compile(
    rf"(!?)(?:filter\.)?(matchesAny|containsAny)\(({_SECRET}|attributes\[\"path\"\]),\s*\[(.*)\]\)",
    re.DOTALL,
)
_ITEM_RE = re.compile(r'\s*(?:`([^`]*)`|"((?:[^"\\]|\\.)*)")\s*(?:,|$)', re.DOTALL)


@dataclass
class Checks:
    """The checks a filter ports and what it dropped.

    Entropy and token-ratio bounds, and stop and require lists.
    """

    min_entropy: float | None = None
    min_entropy_exclusive: bool = False
    max_token_ratio: float | None = None
    stop_patterns: list[str] = field(default_factory=list)
    stop_words: list[str] = field(default_factory=list)
    require_patterns: list[str] = field(default_factory=list)
    require_words: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)


def read_filter(expression: str) -> Checks | str:
    """Return the checks `expression` ports, or the reason it is not one the reader evaluates."""

    # A filter discards a finding when any `||` clause holds; each clause is ported or dropped.
    checks = Checks()

    for clause in filter(None, (part.strip() for part in _clauses(expression.strip()))):
        if entropy := _ENTROPY_RE.fullmatch(clause):
            if checks.min_entropy is not None:
                return "filter compares entropy twice"

            checks.min_entropy = float(entropy.group(2))
            checks.min_entropy_exclusive = entropy.group(1) == "<="
        elif ratio := _TOKEN_RATIO_RE.fullmatch(clause):
            if checks.max_token_ratio is not None:
                return "filter compares the token ratio twice"

            checks.max_token_ratio = float(ratio.group(1))
        elif _TOKEN_EFFICIENCY_RE.fullmatch(clause):
            checks.dropped.append("token efficiency")
        elif listed := _LIST_RE.fullmatch(clause):
            negated, function, subject, items = listed.groups()
            values = _items(items)

            if values is None:
                return "filter lists values the converter cannot read"

            if subject != _SECRET.replace("\\", ""):
                checks.dropped.append("file path")
            elif function == "matchesAny":
                (checks.require_patterns if negated else checks.stop_patterns).extend(values)
            else:
                (checks.require_words if negated else checks.stop_words).extend(
                    v.lower() for v in values
                )
        else:
            return "filter uses expressions the converter does not evaluate"

    return checks


def beyond_stop_lists(checks: Checks) -> bool:
    """Whether `checks` holds anything but stop patterns and stop words."""

    return bool(
        checks.min_entropy is not None
        or checks.max_token_ratio is not None
        or checks.require_patterns
        or checks.require_words
        or checks.dropped,
    )


def _clauses(expression: str) -> list[str]:
    if expression.startswith("(") and _closing(expression, 0) == len(expression) - 1:
        return _clauses(expression[1:-1].strip())

    parts, depth, quote, start = [], 0, "", 0

    for index, char in enumerate(expression):
        if quote:
            quote = "" if char == quote and expression[index - 1 : index] != "\\" else quote
        elif char in '`"':
            quote = char
        elif char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1
        elif expression.startswith("||", index) and depth == 0:
            parts.append(expression[start:index])
            start = index + 2

    return [*parts, expression[start:]]


def _closing(expression: str, opening: int) -> int:
    depth, quote = 0, ""

    for index in range(opening, len(expression)):
        char = expression[index]

        if quote:
            quote = "" if char == quote and expression[index - 1 : index] != "\\" else quote
        elif char in '`"':
            quote = char
        elif char in "([":
            depth += 1
        elif char in ")]":
            depth -= 1

            if depth == 0:
                return index

    return -1


def _items(text: str) -> list[str] | None:
    values, position = [], 0
    text = text.strip()

    while position < len(text):
        item = _ITEM_RE.match(text, position)

        if item is None:
            return None

        raw, quoted = item.groups()
        values.append(raw if raw is not None else json.loads(f'"{quoted}"'))
        position = item.end()

    return values
