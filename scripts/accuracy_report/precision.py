"""Score precision: a Wilson interval, reliability buckets and the calibration error."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from itertools import pairwise


Counts = Mapping[str, int]
BUCKETS = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
MIN_BUCKET = 20
RISE_TOLERANCE = 0.1
ENTITY_TOLERANCE = 0.2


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


def reliability(
    scored: Sequence[tuple[str, float, bool]],
) -> list[tuple[float, float, int, float, dict[str, float], float]]:
    """Per score bucket: bounds, verdicts, precision, entity precision where enough, mean score."""

    rows = []

    for low, high in pairwise(BUCKETS):
        held = [s for s in scored if low <= s[1] < high or (high == BUCKETS[-1] and s[1] == high)]

        if not held:
            continue

        per_entity: dict[str, list[bool]] = defaultdict(list)

        for entity, _, correct in held:
            per_entity[entity].append(correct)

        entities = {
            e: sum(v) / len(v) for e, v in sorted(per_entity.items()) if len(v) >= MIN_BUCKET
        }
        precision = sum(c for *_, c in held) / len(held)
        rows.append(
            (low, high, len(held), precision, entities, sum(s for _, s, _ in held) / len(held)),
        )

    return rows


def calibration_error(
    rows: Sequence[tuple[float, float, int, float, dict[str, float], float]],
) -> float:
    """The expected calibration error: verdict-weighted mean of |precision - mean score| per row."""

    total = sum(row[2] for row in rows)

    return sum(count * abs(precision - mean) for _, _, count, precision, _, mean in rows) / total


def ratio(correct: int, total: int) -> str:
    """Return `correct` over `total` with its Wilson interval, or `-` when `total` is 0."""

    if not total:
        return "-"

    low, high = wilson(correct, total)

    return f"{correct / total:.3f} ({low:.2f}-{high:.2f})"
