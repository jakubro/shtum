"""Distinct texts held in polars or pyarrow, asked which hold a pattern or a keyword."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterable, Sequence
from functools import cache
from typing import Any


__all__ = ["ENGINES", "Column", "candidates"]

ENGINES = frozenset({"polars", "pyarrow"})

# The only characters whose lower case holds an ASCII letter, as `str.lower` writes them.
_LOWERED_TO_ASCII = {"\u0130": "i\u0307", "\u212a": "k"}
_RE2_SPECIAL = frozenset("\\.+*?()|[]{}^$")


class Column:
    """Distinct texts in `engine`, polars or pyarrow, already imported; keywords match as lowered."""

    def __init__(self, texts: Sequence[str], engine: str) -> None:
        self.texts = tuple(texts)
        self.engine = engine
        self._module = sys.modules[engine]

        if engine == "polars":
            self._native = self._module.Series(self.texts, dtype=self._module.String)
            self._refused: tuple[type[Exception], ...] = (self._module.exceptions.ComputeError,)
        else:
            self._compute: Any = importlib.import_module("pyarrow.compute")
            self._native = self._module.array(self.texts, self._module.large_string())
            self._refused = (self._module.ArrowInvalid,)

    def search(self, pattern: str, rows: Sequence[int] | None = None) -> list[int] | None:
        r"""The rows, of `rows` or of every text, whose text `pattern` matches; None if refused.

        `\p{Nd}` outside a class matches every decimal digit Python's `\d` does, though the engine's
        own Unicode tables may lack some.
        """

        held = self._native if rows is None else self._take(rows)
        pattern = pattern.replace(r"\p{Nd}", _digits())

        try:
            if self.engine == "polars":
                matched = held.str.contains(pattern).to_list()
            else:
                matched = self._compute.match_substring_regex(held, pattern).to_pylist()
        except self._refused:
            return None

        return [
            row for row, hit in zip(rows or range(len(self.texts)), matched, strict=True) if hit
        ]

    def keywords(self, keywords: Iterable[str]) -> dict[str, list[int]] | None:
        """Each ASCII keyword a lowered text holds, with its rows; None if the engine cannot tell."""

        if self.engine != "polars":
            return None

        pl = self._module
        found = (
            pl.DataFrame(
                {
                    "row": pl.int_range(len(self.texts), eager=True),
                    "keyword": self._lowered().str.extract_many(
                        sorted(set(keywords)),
                        ascii_case_insensitive=True,
                        overlapping=True,
                    ),
                },
            )
            .explode("keyword")
            .drop_nulls()
            .with_columns(pl.col("keyword").str.to_lowercase())
            .unique()
            .group_by("keyword")
            .agg(pl.col("row").sort())
        )

        return dict(found.iter_rows())

    def holding(self, keywords: Iterable[str]) -> list[int]:
        """The rows whose lowered text holds any ASCII `keywords`, for pyarrow; all if refused."""

        alternation = "|".join(_re2_literal(keyword) for keyword in sorted(set(keywords)))

        try:
            held = self._compute.match_substring_regex(self._lowered(), alternation).to_pylist()
        except self._refused:
            return list(range(len(self.texts)))

        return [row for row, hit in enumerate(held) if hit]

    def _take(self, rows: Sequence[int]) -> Any:
        if self.engine == "polars":
            return self._native.gather(rows)

        return self._compute.take(self._native, self._module.array(rows, self._module.int64()))

    def _lowered(self) -> Any:
        if self.engine == "polars":
            return self._native.str.replace_many(
                list(_LOWERED_TO_ASCII),
                list(_LOWERED_TO_ASCII.values()),
            )

        lowered = self._native

        for char, lower in _LOWERED_TO_ASCII.items():
            lowered = self._compute.replace_substring(lowered, char, lower)

        return self._compute.ascii_lower(lowered)


def candidates(column: Column, patterns: Sequence[str]) -> dict[int, list[int]]:
    """Each row some of `patterns` match, with their indices in order; a refused one matches all."""

    held: dict[int, list[int]] = {}

    for index, pattern in enumerate(patterns):
        matched = column.search(pattern)

        for row in range(len(column.texts)) if matched is None else matched:
            held.setdefault(row, []).append(index)

    return held


@cache
def _digits() -> str:
    runs: list[list[int]] = []

    for code in range(sys.maxunicode + 1):
        if chr(code).isdecimal():
            if runs and runs[-1][1] == code - 1:
                runs[-1][1] = code
            else:
                runs.append([code, code])

    return "[" + "".join(f"{chr(first)}-{chr(last)}" for first, last in runs) + "]"


def _re2_literal(text: str) -> str:
    return "".join(f"\\{char}" if char in _RE2_SPECIAL else char for char in text)
