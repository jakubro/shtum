"""The functions a Betterleaks filter may call, as Python callables under the names it writes."""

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

    if len(analyzed.encode()) < 20:
        analyzed = analyzed.replace("\n", "").replace("\r", "")

    tokens = token_count(analyzed)

    if not tokens:
        return False

    if _holds_word(analyzed, 5):
        return True

    short = len(analyzed.encode()) < 12 and _holds_word(analyzed, 4)

    return len(analyzed.encode()) / tokens >= (2.1 if short else 2.5)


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
