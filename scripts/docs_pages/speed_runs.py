"""The saved runs of `scripts/speed.py`: where they are kept and how the speed page groups them."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


RUNS = Path(__file__).with_name("speed_runs.json")
BASE = "shtum, base install"
EXTRA = "shtum, `speed` extra"
ROUNDS = 5
PAUSE = 60.0


def load() -> dict[str, Any]:
    """Return the saved measurement: its conditions, corpora, configurations and every run."""

    return json.loads(RUNS.read_text(encoding="utf-8"))


def by_configuration(data: dict[str, Any], corpus: str) -> dict[str, list[dict[str, Any]]]:
    """Return every run on `corpus` of each configuration id, in configuration order."""

    return {
        configuration["id"]: [
            run
            for run in data["runs"]
            if run["corpus"] == corpus and run["configuration"] == configuration["id"]
        ]
        for configuration in data["configurations"]
    }


def by_workers(data: dict[str, Any], corpus: str) -> dict[int, list[dict[str, Any]]]:
    """Return every run of the base install on `corpus` by worker count, fewest workers first."""

    runs = by_configuration(data, corpus)
    counts = {
        configuration["workers"]: runs[configuration["id"]]
        for configuration in data["configurations"]
        if configuration["tool"] == BASE
    }

    return dict(sorted(counts.items()))


def label(configuration: dict[str, Any]) -> str:
    """Return the configuration's name as a row label: the tool and its setting."""

    tool = {BASE: "shtum", EXTRA: "shtum speed extra"}.get(
        configuration["tool"],
        configuration["tool"],
    )

    return f"{tool}, {configuration['setting']}"
