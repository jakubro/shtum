"""shtum - find sensitive data in values, and classify named fields of structured data."""

from __future__ import annotations

from .detectors import Adjudicator, FieldDetector, ValueDetector
from .scanner import Scanner
from .taxonomy import Taxonomy
from .types import Field, FieldVerdict, Finding, Leak, Signal, Support


__all__ = [
    "Adjudicator",
    "Field",
    "FieldDetector",
    "FieldVerdict",
    "Finding",
    "Leak",
    "Scanner",
    "Signal",
    "Support",
    "Taxonomy",
    "ValueDetector",
]

__version__ = "0.1.0"
