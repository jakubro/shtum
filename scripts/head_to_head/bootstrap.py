"""Percentile bootstrap intervals for PIIMB's scores, by resampling each task's sentences."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from scripts.datasets.piimb import ENGLISH_TASKS, TASKS
from tests.eval._masking import masking_scores


RESAMPLES = 10_000
LEVEL = 0.95
SEED = 20261209
AVERAGE = "English average"
METRICS = ("precision", "recall", "f1", "f2", "fpr")
_KEYS = ("support", "predicted", "correct", "text")
_BATCH = 20


def intervals(
    sentences: Mapping[str, Mapping[str, Sequence[Sequence[int]]]],
) -> dict[str, dict[str, dict[str, tuple[float, float]]]]:
    """Return each configuration's interval for every metric of every task and of the English average.

    `sentences` holds, per configuration and task, each sentence's `support`, `predicted`, `correct` and `text`
    counts, the same sentences in each configuration. A task's sentences are drawn with replacement `RESAMPLES`
    times from `numpy.random.default_rng` seeded by the task's child of `SeedSequence(SEED)`, in `TASKS` order,
    the same draw for every configuration, and a score is read off each draw as PIIMB scores a task. The English
    average of a draw is the mean of its four English tasks. An interval holds the `LEVEL` of the draws between
    their percentiles.
    """

    import numpy as np

    children = np.random.SeedSequence(SEED).spawn(len(TASKS))
    configurations = list(sentences)
    drawn: dict[str, dict[str, dict[str, np.ndarray]]] = {
        name: {task: {m: np.empty(RESAMPLES) for m in METRICS} for task in TASKS}
        for name in configurations
    }

    for child, task in zip(children, TASKS, strict=True):
        arrays = [np.asarray(sentences[name][task], dtype=np.int64) for name in configurations]
        rng = np.random.default_rng(child)
        count = len(arrays[0])

        for start in range(0, RESAMPLES, _BATCH):
            picked = rng.integers(0, count, size=(min(_BATCH, RESAMPLES - start), count))

            for name, array in zip(configurations, arrays, strict=True):
                for offset, row in enumerate(array[picked].sum(axis=1)):
                    scores = masking_scores(dict(zip(_KEYS, map(int, row), strict=True)))

                    for metric in METRICS:
                        drawn[name][task][metric][start + offset] = scores[metric]

    low, high = (1 - LEVEL) / 2, 1 - (1 - LEVEL) / 2
    result: dict[str, dict[str, dict[str, tuple[float, float]]]] = {}

    for name in configurations:
        result[name] = {
            task: {m: _bounds(drawn[name][task][m], low, high) for m in METRICS} for task in TASKS
        }
        result[name][AVERAGE] = {
            m: _bounds(np.mean([drawn[name][task][m] for task in ENGLISH_TASKS], axis=0), low, high)
            for m in METRICS
        }

    return result


def _bounds(draws: Any, low: float, high: float) -> tuple[float, float]:
    import numpy as np

    lower, upper = np.quantile(draws, [low, high])

    return float(lower), float(upper)
