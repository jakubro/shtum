"""The detector and adjudicator contracts a scanner takes, and the detectors needing no extra."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from .credentials import Credentials
from .formats import Formats
from .names import FieldNames
from .people import PersonNames
from .randomness import Randomness
from .rules import Rules
from ..types import Field, Finding, Signal


__all__ = [
    "Adjudicator",
    "Credentials",
    "FieldDetector",
    "FieldNames",
    "Formats",
    "PersonNames",
    "Randomness",
    "Rules",
    "ValueDetector",
]


@runtime_checkable
class Adjudicator(Protocol):
    """Settles a field whose evidence points two ways, asked only about such fields."""

    @property
    def name(self) -> str:
        """The name its signals carry into a verdict's support."""

        ...

    @property
    def limit(self) -> int | None:
        """The most fields one `classify` call asks about; None for no limit."""

        ...

    def settle(
        self,
        field: Field,
        siblings: Sequence[Field],
        candidates: Sequence[str],
    ) -> str | None:
        """Return which of `candidates` `field` holds, `none` if it holds none, or None to abstain.

        Any answer but None shows in the verdict's support. Raises `OSError` when the model it asks
        cannot be reached.
        """

        ...


@runtime_checkable
class ValueDetector(Protocol):
    """Finds sensitive spans in strings."""

    @property
    def name(self) -> str:
        """The detector's name, unique among the detectors one scanner runs."""

        ...

    @property
    def entities(self) -> frozenset[str]:
        """Every entity the detector's findings may carry."""

        ...

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Return the findings in each text, one list per text, in order."""

        ...


@runtime_checkable
class FieldDetector(Protocol):
    """Concludes what a whole field holds, from the field and the fields beside it."""

    @property
    def name(self) -> str:
        """The detector's name, unique among the detectors one scanner runs."""

        ...

    @property
    def entities(self) -> frozenset[str]:
        """Every entity the detector's signals may carry."""

        ...

    def assess(self, field: Field, siblings: Sequence[Field]) -> list[Signal]:
        """Return the signals about `field`; `siblings` are the other fields sharing its parent."""

        ...
