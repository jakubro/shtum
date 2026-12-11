"""Score precision, recall and F1: Wilson intervals, reliability buckets, the threshold curve."""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Mapping, Sequence
from itertools import groupby
from operator import itemgetter
from typing import NamedTuple


Counts = Mapping[str, int]
Scored = Sequence[tuple[str, float, bool]]
BUCKETS = 10
MIN_BUCKET = 20
RISE_TOLERANCE = 0.1
ENTITY_TOLERANCE = 0.2
MAX_INTERVAL = 0.2
RESAMPLES = 2000
SEED = 0
THRESHOLDS = tuple(round(0.5 + 0.05 * step, 2) for step in range(11))


class Reliability(NamedTuple):
    """A score bucket: score bounds, verdicts, precision and its interval, entities, mean score.

    `entities` maps each entity with `MIN_BUCKET` verdicts or more in the bucket to its precision.
    """

    low: float
    high: float
    count: int
    precision: float
    interval: tuple[float, float]
    entities: dict[str, float]
    mean: float


class Cut(NamedTuple):
    """The verdicts scoring at least a threshold: how many, how many right, the labelled total."""

    threshold: float
    predicted: int
    correct: int
    support: int


def wilson(correct: int, total: int) -> tuple[float, float]:
    """The 95% Wilson score interval of `correct` out of `total`."""

    if not total:
        return (math.nan, math.nan)

    z = 1.959964
    share = correct / total
    centre = (share + z * z / (2 * total)) / (1 + z * z / total)
    half = (
        z
        * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total))
        / (1 + z * z / total)
    )

    return (max(0.0, centre - half), min(1.0, centre + half))


def reliability(scored: Scored) -> list[Reliability]:
    """Per near-equal-size bucket: range, verdicts, precision, interval, entities, mean score.

    A pool is cut into `BUCKETS` buckets, or fewer where it holds fewer than `MIN_BUCKET` verdicts
    per bucket or fewer distinct scores. Verdicts with one score stay in one bucket; of the cuts at
    changes of score, those giving the least sum of squared differences between each bucket's size
    and the pool's size over the bucket count are taken.
    """

    rows = []

    for held in _buckets(scored):
        per_entity: dict[str, list[bool]] = defaultdict(list)

        for entity, _, correct in held:
            per_entity[entity].append(correct)

        entities = {
            e: sum(v) / len(v) for e, v in sorted(per_entity.items()) if len(v) >= MIN_BUCKET
        }
        right = sum(c for *_, c in held)
        rows.append(
            Reliability(
                held[0][1],
                held[-1][1],
                len(held),
                right / len(held),
                wilson(right, len(held)),
                entities,
                sum(s for _, s, _ in held) / len(held),
            ),
        )

    return rows


def rise_checked(rows: Sequence[Reliability]) -> list[Reliability]:
    """The buckets a rise of precision is read from: enough verdicts, a narrow enough interval."""

    return [
        row
        for row in rows
        if row.count >= MIN_BUCKET and row.interval[1] - row.interval[0] <= MAX_INTERVAL
    ]


def calibration_error(rows: Sequence[Reliability]) -> float:
    """The expected calibration error: verdict-weighted mean of |precision - mean score| per row."""

    total = sum(row.count for row in rows)

    return sum(row.count * abs(row.precision - row.mean) for row in rows) / total


def calibration_interval(scored: Scored) -> tuple[float, float]:
    """The calibration error's 95% percentile bootstrap interval, buckets re-cut per resample.

    `RESAMPLES` resamples of the pool's size are drawn with replacement under the seed `SEED`.
    """

    rng = random.Random(SEED)
    size = len(scored)
    errors = []

    for _ in range(RESAMPLES):
        drawn = [scored[int(rng.random() * size)] for _ in range(size)]
        groups = _buckets(drawn)
        errors.append(
            sum(
                len(held) * abs(sum(c for *_, c in held) / len(held) - _mean_score(held))
                for held in groups
            )
            / size,
        )

    errors.sort()

    return (errors[int(0.025 * RESAMPLES)], errors[int(0.975 * RESAMPLES) - 1])


def threshold_curve(scored: Scored, support: int) -> list[Cut]:
    """Per threshold of `THRESHOLDS`: verdicts at or above it, those right, `support` labelled."""

    return [
        Cut(
            threshold,
            sum(s >= threshold for _, s, _ in scored),
            sum(c for _, s, c in scored if s >= threshold),
            support,
        )
        for threshold in THRESHOLDS
    ]


def f1_scores(counts: Mapping[str, Counts]) -> tuple[float, float]:
    """Micro F1 over the summed counts of every entity, and macro F1, the mean F1 per entity."""

    def f1(correct: int, predicted: int, support: int) -> float:
        return 2 * correct / (predicted + support)

    total = {
        key: sum(held[key] for held in counts.values())
        for key in ("correct", "predicted", "support")
    }
    each = [f1(held["correct"], held["predicted"], held["support"]) for held in counts.values()]

    return (f1(**total), sum(each) / len(each))


def ratio(correct: int, total: int) -> str:
    """Return `correct` over `total` with its Wilson interval, or `-` when `total` is 0."""

    if not total:
        return "-"

    low, high = wilson(correct, total)

    return f"{correct / total:.3f} ({low:.2f}-{high:.2f})"


def _buckets(scored: Scored) -> list[list[tuple[str, float, bool]]]:
    ties = [list(held) for _, held in groupby(sorted(scored, key=itemgetter(1)), key=itemgetter(1))]
    size, distinct = len(scored), len(ties)
    wanted = max(1, min(BUCKETS, size // MIN_BUCKET, distinct))
    share = size / wanted
    before = [0]

    for held in ties:
        before.append(before[-1] + len(held))

    cost = [[math.inf] * (distinct + 1) for _ in range(wanted + 1)]
    start = [[0] * (distinct + 1) for _ in range(wanted + 1)]
    cost[0][0] = 0.0

    for bucket in range(1, wanted + 1):
        for end in range(bucket, distinct - wanted + bucket + 1):
            for first in range(bucket - 1, end):
                spent = cost[bucket - 1][first] + (before[end] - before[first] - share) ** 2

                if spent < cost[bucket][end]:
                    cost[bucket][end], start[bucket][end] = spent, first

    buckets, end = [], distinct

    for bucket in range(wanted, 0, -1):
        first = start[bucket][end]
        buckets.append([verdict for held in ties[first:end] for verdict in held])
        end = first

    return buckets[::-1]


def _mean_score(held: Sequence[tuple[str, float, bool]]) -> float:
    return sum(s for _, s, _ in held) / len(held)
