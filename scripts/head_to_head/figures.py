"""The figures the head-to-head section is written from."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from .rows import Rows


def record(
    tables: Mapping[str, Rows],
    pins: Mapping[str, str],
    paired: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Return the section's figures: the date, the tools' pins, each dataset's rows and its paired tests."""

    return {
        "measured_on": datetime.now(UTC).date().isoformat(),
        "pins": dict(pins),
        "tables": {
            name: [{"scanner": label, "counts": dict(counts)} for label, counts in rows]
            for name, rows in tables.items()
        },
        "paired": [dict(test) for test in paired],
    }
