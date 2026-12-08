"""Mask a value so a report never prints it: its excerpt, and the text a finding is cut from."""

from __future__ import annotations

from collections.abc import Sequence

from ..scanner import Scanner


_EXCERPT = 4
_ELLIPSIS = "\u2026"


def masked(value: str, decoded: Sequence[str] = ()) -> str:
    """Return the start of `value` and its length, never the value."""

    kept = printable(value[: min(_EXCERPT, len(value) // 4)])
    encodings = "".join(f", {encoding}" for encoding in decoded)

    return f"{kept}{_ELLIPSIS}({len(value)} chars{encodings})"


def printable(text: str) -> str:
    """Return `text` with each character that does not print replaced by `?`."""

    return "".join(char if char.isprintable() else "?" for char in text)


def redacted(scanner: Scanner, text: str) -> str:
    """Return `text` with each finding of `scanner` masked."""

    for finding in sorted(scanner.scan(text), key=lambda found: found.start, reverse=True):
        text = (
            text[: finding.start] + masked(text[finding.start : finding.end]) + text[finding.end :]
        )

    return text
