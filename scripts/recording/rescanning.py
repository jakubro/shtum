"""A scanner that scans the same texts once however many times it classifies them."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from shtum import Finding, Scanner


class Rescanning(Scanner):
    """A scanner that scans the same texts once however many times it classifies them."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._scanned: dict[tuple[str | None, ...], dict[str, list[Finding]]] = {}

    def _merged(self, texts: Sequence[str | None], engine: str | None) -> dict[str, list[Finding]]:
        key = tuple(texts)

        if key not in self._scanned:
            self._scanned[key] = super()._merged(texts, engine)

        return self._scanned[key]
