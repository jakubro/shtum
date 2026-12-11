"""The figures the PIIMB section is written from: each configuration's scores, their English average and intervals."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from scripts.datasets.piimb import ENGLISH_TASKS, MAPA, TASKS
from tests.eval._masking import masking_scores
from .bootstrap import AVERAGE, LEVEL, METRICS, RESAMPLES, SEED, intervals
from .rows import Counts
from .sentences import CONFIGURATIONS, Sentences, totals


def record(sentences: Sentences, provenance: Mapping[str, Any]) -> dict[str, Any]:
    """Return what the section is written from: the date, the data's revision and licence, each task, its scores and their intervals."""

    held = provenance["tasks"]
    counts = {
        name: {task: totals(each) for task, each in tasks.items()}
        for name, tasks in sentences.items()
    }

    return {
        "measured_on": datetime.now(UTC).date().isoformat(),
        "revision": provenance["revision"],
        "license": provenance["license"],
        "dropped": dict(provenance["dropped"][MAPA]),
        "tasks": {
            task: {**held[task], "support": counts["Default install"][task]["support"]}
            for task in TASKS
        },
        "scores": {name: _scores(counts[name]) for name in CONFIGURATIONS},
        "bootstrap": {"resamples": RESAMPLES, "level": LEVEL, "seed": SEED},
        "intervals": {
            name: {
                task: {m: list(bounds) for m, bounds in each.items()}
                for task, each in tasks.items()
            }
            for name, tasks in intervals(sentences).items()
        },
    }


def _scores(counts: Mapping[str, Counts]) -> dict[str, dict[str, float]]:
    scores = {task: masking_scores(held) for task, held in counts.items()}
    scores[AVERAGE] = {
        metric: sum(scores[task][metric] for task in ENGLISH_TASKS) / len(ENGLISH_TASKS)
        for metric in METRICS
    }

    return scores
