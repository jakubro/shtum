"""Token counts under cl100k_base, whose bytes per token tell random text from readable."""

from __future__ import annotations

import gzip
import re
from collections.abc import Mapping
from functools import cache, lru_cache
from importlib import resources
from typing import Any


__all__ = ["token_count", "token_ratio"]

# tiktoken's split pattern with `re`'s classes for \p{L} and \p{N}: exact on ASCII text.
_SPLIT_RE = re.compile(
    r"'(?i:[sdmt]|ll|ve|re)|(?:[^\r\n\w]|_)?+[^\W\d_]++|\d{1,3}+| ?(?:[^\s\w]|_)++[\r\n]*+"
    r"|\s++$|\s*[\r\n]|\s+(?!\S)|\s",
)
_UPSTREAM_PATTERN = (
    r"'(?i:[sdmt]|ll|ve|re)|[^\r\n\p{L}\p{N}]?+\p{L}++|\p{N}{1,3}+| ?[^\s\p{L}\p{N}]++[\r\n]*+"
    r"|\s++$|\s*[\r\n]|\s+(?!\S)|\s"
)
# `re`'s \s matches these four control characters and tiktoken's does not, so they keep text off it.
_SEPARATORS_RE = re.compile("[\x1c-\x1f]")
_SHORT = 20
_REMEMBERED = 1 << 16


def token_count(text: str) -> int:
    """The number of cl100k_base tokens in `text`, special tokens read as ordinary text."""

    if text.isascii() and (encoder := _encoder()) is not None and not _SEPARATORS_RE.search(text):
        return len(encoder.encode_ordinary(text))

    return sum(map(_piece_tokens, map(str.encode, _SPLIT_RE.findall(text))))


def token_ratio(text: str) -> float:
    """Bytes per token, as Betterleaks measures it; 0.0 for text with no token.

    A value under 20 bytes is measured without its line breaks.
    """

    if len(text.encode()) < _SHORT:
        text = text.replace("\r", "").replace("\n", "")

    tokens = token_count(text)

    return len(text.encode()) / tokens if tokens else 0.0


@cache
def _encoder() -> Any | None:
    try:
        import tiktoken
    except ImportError:
        return None

    return tiktoken.Encoding(
        "shtum_cl100k_base",
        pat_str=_UPSTREAM_PATTERN,
        mergeable_ranks=dict(_ranks()),
        special_tokens={},
    )


@lru_cache(maxsize=_REMEMBERED)
def _piece_tokens(piece: bytes) -> int:
    ranks = _ranks()

    return 1 if piece in ranks else _merged(piece, ranks)


def _merged(piece: bytes, ranks: Mapping[bytes, int]) -> int:
    parts = [piece[index : index + 1] for index in range(len(piece))]
    pairs = [ranks.get(parts[index] + parts[index + 1]) for index in range(len(parts) - 1)]

    while ranked := [(rank, index) for index, rank in enumerate(pairs) if rank is not None]:
        index = min(ranked)[1]
        parts[index : index + 2] = [parts[index] + parts[index + 1]]
        del pairs[index]

        if index:
            pairs[index - 1] = ranks.get(parts[index - 1] + parts[index])

        if index < len(pairs):
            pairs[index] = ranks.get(parts[index] + parts[index + 1])

    return len(parts)


@cache
def _ranks() -> Mapping[bytes, int]:
    data = gzip.decompress(resources.files(__name__).joinpath("cl100k_base.bin.gz").read_bytes())
    ranks: dict[bytes, int] = {}
    offset = 0

    while offset < len(data):
        size = data[offset]
        ranks[data[offset + 1 : offset + 1 + size]] = len(ranks)
        offset += 1 + size

    return ranks
