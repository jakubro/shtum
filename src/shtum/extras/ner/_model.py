"""The default NER model: its pinned files and labels from `ner.toml`, and where it is kept."""

from __future__ import annotations

import os
import tomllib
from importlib import resources
from pathlib import Path


__all__ = ["COMMAND", "FILES", "LABELS", "MODEL", "default_directory"]

_SPEC = tomllib.loads(
    resources.files("shtum.extras").joinpath("ner.toml").read_text(encoding="utf-8"),
)
MODEL = _SPEC["model"]
LABELS: dict[str, str] = _SPEC["labels"]
FILES: list[dict[str, object]] = _SPEC["files"]
COMMAND = "python -m shtum.extras.ner"


def default_directory() -> Path:
    cache = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"

    return Path(cache) / "shtum" / "models" / str(MODEL["name"])
