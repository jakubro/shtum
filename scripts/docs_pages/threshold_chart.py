"""The threshold curve: precision and recall, each with its interval, as the threshold rises."""

from __future__ import annotations

from collections.abc import Sequence

from scripts.accuracy_report.precision import Cut, wilson
from .chart import Axis, Series
from .figure import Figure, Key
from .plot import Plot


LEFT = 64
RIGHT = 24
TOP = 52
PLOT = 280
FOOTER = 50
WIDTH = 720
WHISKER = 2
SHIPPED = 0.5
PRECISION = Series("Precision", 1, "circle", "solid")
RECALL = Series("Recall", 2, "square", "dashed")
THRESHOLDS = Axis("Verdict threshold", 0.45, 1.0, (0.5, 0.6, 0.7, 0.8, 0.9, 1.0), places=1)
SHARES = Axis("Share", 0.0, 1.0, (0.0, 0.2, 0.4, 0.6, 0.8, 1.0), places=1)


def threshold(title: str, cuts: Sequence[Cut]) -> str:
    """Return `cuts`' curve: precision and recall per threshold, with 95% Wilson intervals."""

    height = TOP + PLOT + FOOTER
    width = WIDTH - LEFT - RIGHT
    figure = Figure(title, _description(cuts), height)
    figure.legend(
        [
            Key(PRECISION.name, "line", PRECISION),
            Key(RECALL.name, "line", RECALL),
            Key(f"shipped threshold {SHIPPED}", "rule"),
        ],
        LEFT,
    )
    plot = figure.plot(Plot(LEFT, TOP, width, PLOT, THRESHOLDS, SHARES))
    figure.y_name(16, TOP + PLOT / 2, "Share, 95% Wilson interval")
    figure.text(
        LEFT + width / 2,
        height - 10,
        "Verdict threshold: only verdicts scoring at least this are kept",
        "axis-name",
        "middle",
    )
    plot.rule(x=SHIPPED)
    plot.label(SHIPPED, 0.03, f"shipped {SHIPPED}", dx=4, dy=-2)
    for series, panel, total in (
        (PRECISION, "precision", lambda cut: cut.predicted),
        (RECALL, "recall", lambda cut: cut.support),
    ):
        held = [cut for cut in cuts if total(cut)]
        plot.line(series, [(cut.threshold, cut.correct / total(cut)) for cut in held])

        for cut in held:
            share = cut.correct / total(cut)
            low, high = wilson(cut.correct, total(cut))
            tip = (
                f"{series.name} at threshold {cut.threshold:.2f}: {cut.correct} of {total(cut)}, "
                f"{share:.3f} ({low:.2f}-{high:.2f})"
            )
            where = {"row": f"{cut.threshold:.2f}", "panel": panel}
            plot.vbar(
                series,
                cut.threshold,
                low,
                high,
                WHISKER,
                tip,
                {**where, "x": f"{share:.4f}", "low": f"{low:.4f}", "high": f"{high:.4f}"},
            )
            plot.dot(
                series,
                cut.threshold,
                share,
                tip,
                {**where, "x": f"{cut.threshold:.2f}", "y": f"{share:.4f}"},
            )

    return figure.svg()


def _description(cuts: Sequence[Cut]) -> str:
    return (
        f"Precision and recall of the verdicts scoring at least each of {len(cuts)} thresholds from "
        f"{cuts[0].threshold:g} to {cuts[-1].threshold:g}, each with its 95% Wilson interval, the "
        f"shipped threshold {SHIPPED} marked."
    )
