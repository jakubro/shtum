"""The functions a Betterleaks filter may call but its regex and confidence ones, as callables."""

from __future__ import annotations

import gzip
import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from functools import cache
from importlib import resources
from typing import Any

from .._tokenizer import token_count


__all__ = ["FUNCTIONS"]

_JOINED_BELOW = 20
_LONG_WORD = 5
_SHORT_BELOW = 12
_SHORT_WORD = 4
_SHORT_RATIO = 2.1
_RATIO = 2.5


def _contains_any(text: str, terms: Sequence[str]) -> bool:
    lowered = text.lower()

    return any(term in lowered for term in _lowered(tuple(terms)))


@cache
def _lowered(terms: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(term.lower() for term in terms)


def _entropy(text: str) -> float:
    data = text.encode()

    return -sum(n / len(data) * math.log2(n / len(data)) for n in Counter(data).values())


def _fails_token_efficiency(secret: str) -> bool:
    analyzed = secret

    if len(analyzed.encode()) < _JOINED_BELOW:
        analyzed = analyzed.replace("\n", "").replace("\r", "")

    tokens = token_count(analyzed)

    if not tokens:
        return False

    if _holds_word(analyzed, _LONG_WORD):
        return True

    short = len(analyzed.encode()) < _SHORT_BELOW and _holds_word(analyzed, _SHORT_WORD)

    return len(analyzed.encode()) / tokens >= (_SHORT_RATIO if short else _RATIO)


def _token_ratio(secret: str) -> float:
    tokens = token_count(secret)

    return len(secret.encode()) / tokens if tokens else 0.0


def _holds_word(text: str, shortest: int) -> bool:
    words, longest = _words()
    lowered = text.lower()

    return any(
        lowered[start : start + size] in words
        for start in range(len(lowered) - shortest + 1)
        for size in range(shortest, min(longest, len(lowered) - start) + 1)
    )


@cache
def _words() -> tuple[frozenset[str], int]:
    data = resources.files("shtum.detectors.rules").joinpath("corpus", "words.txt.gz").read_bytes()
    words = frozenset(filter(None, gzip.decompress(data).decode("utf-8").split("\n")))

    return words, max(map(len, words))


FUNCTIONS: Mapping[str, Callable[..., Any]] = {
    "len": len,
    "max": max,
    "min": min,
    "split": lambda text, separator: tuple(text.split(separator)),
    "join": lambda items, separator: separator.join(items),
    "entropy": _entropy,
    "containsAny": _contains_any,
    "filter.containsAny": _contains_any,
    "filter.entropy": _entropy,
    "filter.failsTokenEfficiency": _fails_token_efficiency,
    "filter.tokenRatio": _token_ratio,
}
