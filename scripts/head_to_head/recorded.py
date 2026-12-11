"""The figures `compare.py` measured, kept as JSON in `docs/` for the accuracy page's sections."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


DOCS = Path(__file__).resolve().parents[2] / "docs"
HEAD_TO_HEAD = DOCS / "head-to-head.json"
PIIMB = DOCS / "piimb.json"


def load(path: Path) -> dict[str, Any]:
    """Return the figures recorded in `path`."""

    return json.loads(path.read_text(encoding="utf-8"))


def save(path: Path, data: dict[str, Any]) -> None:
    """Record `data` in `path`, one key per line."""

    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def save_charts(charts: dict[str, str]) -> None:
    """Write each chart's SVG at its path beside `docs/ACCURACY.md`."""

    for path, svg in charts.items():
        (DOCS / path).parent.mkdir(parents=True, exist_ok=True)
        (DOCS / path).write_text(svg, encoding="utf-8")
