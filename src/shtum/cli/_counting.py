"""An adjudicator that counts the fields put to it and the ones it left unanswered."""

from __future__ import annotations

from collections.abc import Sequence

from ..detectors import Adjudicator
from ..types import Field


__all__ = ["Counted"]


class Counted:
    """Wraps `adjudicator`, counting each field asked and each one that got no answer."""

    def __init__(self, adjudicator: Adjudicator) -> None:
        self.adjudicator = adjudicator
        self.asked = 0
        self.unanswered = 0

    @property
    def name(self) -> str:
        """The wrapped adjudicator's name."""

        return self.adjudicator.name

    @property
    def limit(self) -> int | None:
        """The wrapped adjudicator's limit."""

        return self.adjudicator.limit

    def settle(
        self,
        field: Field,
        siblings: Sequence[Field],
        candidates: Sequence[str],
    ) -> str | None:
        """Return the wrapped adjudicator's answer; an abstention or an `OSError` is unanswered."""

        self.asked += 1

        try:
            chosen = self.adjudicator.settle(field, siblings, candidates)
        except OSError:
            self.unanswered += 1

            raise

        if chosen is None:
            self.unanswered += 1

        return chosen
