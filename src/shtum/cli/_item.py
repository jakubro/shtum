"""One item of the report: where a finding or a field verdict sits, what it is and how it stands."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Item:
    """One finding or field verdict of the report."""

    path: str
    entity: str
    score: float
    field: str | None = None
    line: int | None = None
    column: int | None = None
    excerpt: str | None = None
    accepted: bool = False
    named: bool = False
    values: int | None = None
    special_use: str | None = None

    @property
    def counted(self) -> bool:
        return not self.accepted and self.special_use is None


def status(item: Item) -> str:
    """Return how the item stands: `accepted`, `reported` or `counted`."""

    if item.accepted:
        return "accepted"

    return "counted" if item.special_use is None else "reported"


def in_values(count: int) -> str:
    """Return how many distinct values hold an item, as `in 3 values`."""

    return f"in {count} value" + ("s" if count > 1 else "")
