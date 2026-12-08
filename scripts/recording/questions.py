"""A stand-in adjudicator that remembers each question put to it."""

from __future__ import annotations

from collections.abc import Sequence

from shtum import Field


Question = tuple[Field, tuple[str, ...], tuple[str, ...]]


class Questions:
    """Remembers each field put to it, with its siblings and candidates, and abstains."""

    name = "llm"
    limit = None

    def __init__(self) -> None:
        self.asked: dict[Question, tuple[Field, list[Field], tuple[str, ...]]] = {}

    def settle(self, field: Field, siblings: Sequence[Field], candidates: Sequence[str]) -> None:
        """Record the question, which the field, its siblings' names and the candidates make."""

        key = (field, tuple(sibling.path[-1] for sibling in siblings), tuple(candidates))
        self.asked[key] = (field, list(siblings), tuple(candidates))
