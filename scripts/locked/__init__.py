"""The packages uv.lock resolves shtum and its `all` extra to, and the version of each installed here."""

from __future__ import annotations

import re
import tomllib
from importlib.metadata import distributions
from pathlib import Path
from typing import Any


def packages(lock: Path) -> set[str]:
    """Return the name of every package `lock` resolves shtum and its `all` extra to."""

    entries: dict[str, list[dict[str, Any]]] = {}

    for entry in tomllib.loads(lock.read_text(encoding="utf-8"))["package"]:
        entries.setdefault(entry["name"], []).append(entry)

    seen: set[tuple[str, str]] = set()
    todo = [("shtum", ""), ("shtum", "all")]

    while todo:
        name, extra = todo.pop()

        if (name, extra) in seen:
            continue

        seen.add((name, extra))

        for entry in entries[name]:
            needs = (
                entry.get("optional-dependencies", {}).get(extra, [])
                if extra
                else entry.get("dependencies", [])
            )
            todo += [(need["name"], "") for need in needs]
            todo += [(need["name"], wanted) for need in needs for wanted in need.get("extra", [])]

    return {name for name, _ in seen}


def installed() -> dict[str, str]:
    """Return the version of every package installed here, by its name as uv.lock spells it."""

    return {_normalized(d.metadata["Name"]): d.version for d in distributions()}


def _normalized(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()
