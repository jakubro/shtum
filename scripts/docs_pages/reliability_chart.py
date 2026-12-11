"""The reliability diagram: each score bucket's precision and interval against its mean score."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import NamedTuple

from .chart import Axis, Series
from .figure import Figure, Key
from .plot import Plot


LEFT = 64
RIGHT = 24
TOP = 52
CALIBRATION = 250
GAP = 30
STRIP = 70
FOOTER = 50
WIDTH = 720
RADIUS_MIN = 4.0
RADIUS_MAX = 11.0
BAR_GAP = 2
BAR_MIN = 2
BAR_MAX = 24
LABEL_GAP = 28
WHISKER = 2
PRECISION = Series("bucket precision", 1, "circle", "solid")
COUNT = Series("verdicts", 2, "square", "solid")
IDEAL = "mean score equals precision"
SCORES = Axis("Mean score", 0.5, 1.0, (0.5, 0.6, 0.7, 0.8, 0.9, 1.0), places=1)
SHARES = Axis("Precision", 0.0, 1.0, (0.0, 0.2, 0.4, 0.6, 0.8, 1.0), places=1)


class Bucket(NamedTuple):
    """A score bucket: its score range, verdicts, precision with its interval, and mean score."""

    low: float
    high: float
    count: int
    precision: float
    low_precision: float
    high_precision: float
    mean: float


def reliability(title: str, buckets: Sequence[Bucket], error: float | None) -> str:
    """Return the diagram of `buckets`: precision by mean score, the diagonal, verdicts beneath."""

    height = TOP + CALIBRATION + GAP + STRIP + FOOTER
    width = WIDTH - LEFT - RIGHT
    figure = Figure(title, _description(buckets, error), height)
    figure.legend(
        [Key(PRECISION.name, "dot", PRECISION), Key(IDEAL, "guide"), Key(COUNT.name, "bar", COUNT)],
        LEFT,
    )
    top = max(bucket.count for bucket in buckets)
    counts = Axis("Verdicts", 1, 10 ** math.ceil(math.log10(top + 1)), _decades(top), log=True)
    plot = figure.plot(Plot(LEFT, TOP, width, CALIBRATION, SCORES, SHARES, x_labels=False))
    strip = figure.plot(Plot(LEFT, TOP + CALIBRATION + GAP, width, STRIP, SCORES, counts))
    figure.y_name(16, TOP + CALIBRATION / 2, "Precision, 95% Wilson interval")
    figure.y_name(16, TOP + CALIBRATION + GAP + STRIP / 2, "Verdicts (log)")
    figure.text(
        LEFT + width / 2,
        height - 10,
        "Mean score of the verdicts in the bucket",
        "axis-name",
        "middle",
    )
    plot.guide([(SCORES.low, SCORES.low), (1.0, 1.0)])

    places = [strip.px(bucket.mean) for bucket in buckets]
    labelled = -LABEL_GAP

    for index, bucket in enumerate(buckets):
        radius = RADIUS_MIN + (RADIUS_MAX - RADIUS_MIN) * math.sqrt(bucket.count / top)
        where = {"row": f"{bucket.low:.4f}-{bucket.high:.4f}"}
        tip = (
            f"Scores {bucket.low:.4f}-{bucket.high:.4f}: {bucket.count} verdicts, mean score "
            f"{bucket.mean:.3f}, precision {bucket.precision:.3f} "
            f"({bucket.low_precision:.2f}-{bucket.high_precision:.2f})"
        )
        plot.vbar(
            PRECISION,
            bucket.mean,
            bucket.low_precision,
            bucket.high_precision,
            WHISKER,
            tip,
            {
                **where,
                "panel": "interval",
                "x": f"{bucket.precision:.4f}",
                "low": f"{bucket.low_precision:.4f}",
                "high": f"{bucket.high_precision:.4f}",
            },
        )
        plot.dot(
            PRECISION,
            bucket.mean,
            bucket.precision,
            tip,
            {
                **where,
                "x": f"{bucket.mean:.4f}",
                "y": f"{bucket.precision:.4f}",
                "count": str(bucket.count),
            },
            radius=radius,
        )
        gaps = [
            abs(places[index] - places[near])
            for near in (index - 1, index + 1)
            if 0 <= near < len(places)
        ]
        thickness = max(BAR_MIN, min(BAR_MAX, min(gaps, default=BAR_MAX) - BAR_GAP))
        strip.vbar(
            COUNT,
            bucket.mean,
            1,
            bucket.count,
            thickness,
            tip,
            {**where, "x": str(bucket.count)},
        )

        if places[index] - labelled >= LABEL_GAP:
            strip.label(bucket.mean, bucket.count, f"{bucket.count:,}", dy=-4, anchor="middle")
            labelled = places[index]

    return figure.svg()


def _decades(top: int) -> tuple[float, ...]:
    return tuple(10**k for k in range(math.ceil(math.log10(top + 1)) + 1))


def _description(buckets: Sequence[Bucket], error: float | None) -> str:
    stated = "" if error is None else f" The expected calibration error is {error:.3f}."

    return (
        f"For each of {len(buckets)} score buckets of {sum(bucket.count for bucket in buckets)} verdicts, "
        "a dot at the mean score of its verdicts and the share of them that were right, with that "
        "share's 95% Wilson interval and sized by the verdicts it holds, against the line where the "
        f"two are equal, and the verdicts per bucket beneath.{stated}"
    )
