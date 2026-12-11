"""Wilson intervals of a few counts, as the accuracy page reports them and draws them."""

from __future__ import annotations

from fractions import Fraction

from scripts.accuracy_report.precision import wilson
from .chart import Axis, Chart, Series
from .tables import table


COUNTS = ((2, 2), (20, 20), (200, 200), (18, 20), (180, 200), (900, 1000))
CHART = "how-it-works/accuracy-intervals.svg"
TITLE = "The 95% Wilson interval narrows as the count grows"
SERIES = (
    Series("Precision 1.0", 1, "circle", "solid"),
    Series("Precision 0.9", 2, "square", "dashed"),
)
STEPS_PER_DECADE = 24
DODGE = 6.0


def intervals() -> str:
    """Return the chart of `COUNTS` and, folded beneath it, the table of its figures."""

    rows = []

    for correct, total in COUNTS:
        low, high = wilson(correct, total)
        rows.append((str(correct), str(total), f"{correct / total:.3f} ({low:.2f}-{high:.2f})"))

    lines = [
        f"![{TITLE}]({CHART.rpartition('/')[2]})",
        "",
        "<details>",
        "<summary>The figures the chart draws</summary>",
        "",
        table(["Correct", "Predicted", "Precision, with its interval"], rows),
        "",
        "</details>",
    ]

    return "\n".join(lines)


def chart() -> str:
    """Return the SVG of the 95% Wilson interval of each `COUNTS` precision as the count grows."""

    drawn = Chart(
        TITLE,
        _description(),
        Axis("Predicted, as a count (log scale)", 1, 1000, (1, 10, 100, 1000), log=True),
        Axis("Precision", 0.3, 1.0, (0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0), places=1),
        SERIES,
        "95% Wilson interval",
    )

    for index, (series, share) in enumerate(zip(SERIES, _shares(), strict=True)):
        curve = [(n, *wilson(round(share * n), n)) for n in _counts(share)]
        drawn.band(series, curve)
        drawn.line(series, [(curve[0][0], share), (curve[-1][0], share)])

        for correct, total in COUNTS:
            if correct / total == share:
                low, high = wilson(correct, total)
                tip = f"{series.name}: {correct} of {total}, {correct / total:.3f} ({low:.2f}-{high:.2f})"
                drawn.marker(series, total, share, low, high, tip, DODGE * (2 * index - 1))

        drawn.label(share, series.name)

    return drawn.svg()


def _shares() -> list[float]:
    return sorted({correct / total for correct, total in COUNTS}, reverse=True)


def _description() -> str:
    correct, total = COUNTS[0]
    low, _ = wilson(correct, total)

    return (
        "The 95% Wilson interval of a precision of 1.0 and of 0.9 as the number of predictions "
        f"grows from 1 to 1,000, on a logarithmic axis. Both intervals narrow, and {correct} correct "
        f"of {total} predicted has a lower bound of {low:.2f}."
    )


def _counts(share: float) -> list[int]:
    step = Fraction(share).limit_denominator(100).denominator
    decades = 3 * STEPS_PER_DECADE

    return sorted(
        {
            max(step, 2, step * round(10 ** (index / STEPS_PER_DECADE) / step))
            for index in range(decades + 1)
        },
    )
