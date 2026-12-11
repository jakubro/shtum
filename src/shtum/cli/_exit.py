"""The exit codes of `shtum`: an item counts, nothing counts, the run failed."""

from __future__ import annotations


__all__ = ["CLEAN", "FAILED", "FOUND"]

FOUND, CLEAN, FAILED = 1, 0, 2
