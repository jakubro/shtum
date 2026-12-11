"""Calibration curves as small panels on shared axes, each knot marked, read as the package does."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import NamedTuple

from .chart import Axis, Point, Series
from .figure import Figure, Key
from .plot import Plot


COLUMNS = 4
LEFT = 40
PITCH = 170
PANEL_WIDTH = 148
PANEL_HEIGHT = 88
ROW = 138
TOP = 62
FOOTER = 40
TITLE_RISE = 8
RADIUS = 3.2
BELOW_FIRST = 8
ORDINARY = Series("ordinary verdicts", 1, "circle", "solid")
ADJUDICATED = Series("adjudicated verdicts", 2, "square", "dashed")
SERIES = {"ordinary": ORDINARY, "adjudicated": ADJUDICATED}


class Line(NamedTuple):
    """One curve of a panel: verdict family, knots, how it is read and the sets it was fitted on.

    `wider` holds the fused scores of the knots of the curves it falls back to.
    """

    verdicts: str
    knots: Sequence[Point]
    read: Callable[[float], float]
    wider: Sequence[float]
    fitted_on: Sequence[str]


class Panel(NamedTuple):
    """The curves of one entity, group or the pool, under one title."""

    title: str
    lines: Sequence[Line]


def reading(
    read: Callable[[float], float],
    own: Sequence[float],
    wider: Sequence[float],
    high: float,
) -> list[Point]:
    """Return the vertices of the line `read` draws over 0 to `high`, with a vertex at each knot.

    Below the first of the `own` knots the reading follows the line from zero or a wider curve,
    so the vertices there are the wider knots and a short even grid.
    """

    first = min(own)
    xs = {0.0, high, *own}
    xs |= {knot for knot in wider if 0 < knot < first}
    xs |= {first * step / BELOW_FIRST for step in range(1, BELOW_FIRST)}

    return [(x, read(x)) for x in sorted(xs) if x <= high]


def calibration_chart(panels: Sequence[Panel], threshold: float, title: str) -> str:
    """Return the panels as one figure: fused score to precision, the threshold drawn in each."""

    rows = math.ceil(len(panels) / COLUMNS)
    high = (
        math.ceil(max(x for panel in panels for line in panel.lines for x, _ in line.knots) * 10)
        / 10
    )
    x_axis = Axis("Fused score", 0, high, tuple(range(int(high) + 1)))
    y_axis = Axis("Precision", 0, 1, (0, threshold, 1), places=1)
    curves = [line for panel in panels for line in panel.lines]
    description = (
        f"{len(panels)} panels, one for the pool, each group and each entity, each plotting fused "
        f"score against precision from 0 to {high:g}. {len(curves)} curves with "
        f"{sum(len(line.knots) for line in curves)} knots in all; a dotted line marks the "
        f"verdict threshold of {threshold:g}."
    )
    figure = Figure(title, description, TOP + ROW * rows + FOOTER)

    figure.legend(
        [
            Key(ORDINARY.name, "line", ORDINARY),
            Key(ADJUDICATED.name, "line", ADJUDICATED),
            Key(f"verdict threshold {threshold:g}", "rule"),
        ],
        LEFT,
    )

    for index, panel in enumerate(panels):
        row, column = divmod(index, COLUMNS)
        left, top = LEFT + column * PITCH, TOP + row * ROW
        plot = figure.plot(
            Plot(left, top, PANEL_WIDTH, PANEL_HEIGHT, x_axis, y_axis, y_labels=column == 0),
        )
        tip = "; ".join(
            f"{line.verdicts}: {len(line.knots)} knots, fitted on {', '.join(line.fitted_on)}"
            for line in panel.lines
        )
        figure.text(left, top - TITLE_RISE, panel.title, "tick panel small", tip=tip)
        plot.rule(y=threshold)

        for line in panel.lines:
            series = SERIES[line.verdicts]
            plot.line(series, reading(line.read, [x for x, _ in line.knots], line.wider, high))

            for fused, precision in line.knots:
                plot.dot(
                    series,
                    fused,
                    precision,
                    f"{line.verdicts}, {panel.title}: fused score {fused:g} reads {precision:g}",
                    {
                        "panel": panel.title,
                        "x": f"{fused:.4f}",
                        "y": f"{precision:.4f}",
                    },
                    radius=RADIUS,
                )

    figure.text(
        LEFT + (3 * PITCH + PANEL_WIDTH) / 2,
        TOP + ROW * rows + FOOTER - 8,
        "Fused score",
        "axis-name",
        "middle",
    )
    figure.y_name(12, TOP + (ROW * rows) / 2, "Precision")

    return figure.svg()


KIND_SLOTS = {"name": 1, "sibling": 2, "values": 3}
NEUTRAL = Series("calibration curve", 0, "circle", "solid")
TOTAL = Series("fused score", 0, "square", "solid")
EXAMPLE_LEFT = 150
EXAMPLE_RIGHT = 70
EXAMPLE_CURVE_TOP = 44
EXAMPLE_CURVE_HEIGHT = 170
EXAMPLE_GAP = 16
EXAMPLE_ROW = 28
EXAMPLE_FOOTER = 52
WALK_LEFT = 56
WALK_LEGEND = 24
WALK_RIGHT = 24
WALK_TOP = 52
WALK_HEIGHT = 290
STATE_SERIES = (
    ("circle", 1),
    ("square", 2),
    ("diamond", 3),
)


class Contribution(NamedTuple):
    """One piece of evidence: its kind, what was read, its weight and amount and their product."""

    kind: str
    read: str
    weight: float
    amount: float
    contribution: float


class State(NamedTuple):
    """A bare column beside some siblings: its label, fused score, calibrated score and verdict."""

    label: str
    fused: float
    calibrated: float
    verdict: str


def example_chart(
    title: str,
    entity: str,
    pieces: Sequence[Contribution],
    fused: float,
    score: float,
    line: Line,
    threshold: float,
) -> str:
    """Return a column's contributions summing to its fused score, that score read off its curve."""

    high = math.ceil(fused * 1.15 / 0.25) * 0.25
    step = 0.25 if high <= 1.25 else 0.5
    ticks = tuple(step * k for k in range(int(high / step) + 1))
    x_axis = Axis("Fused score", 0, high, ticks, places=2 if high <= 1.25 else 1)
    y_axis = Axis("Precision", 0, 1, (0, threshold, 1), places=1)
    width = 720 - EXAMPLE_LEFT - EXAMPLE_RIGHT
    rows = len(pieces) + 1
    bars_top = EXAMPLE_CURVE_TOP + EXAMPLE_CURVE_HEIGHT + EXAMPLE_GAP
    height = bars_top + EXAMPLE_ROW * rows + EXAMPLE_FOOTER
    curve = replace(NEUTRAL, name=f"{entity} curve")
    figure = Figure(
        title,
        f"{len(pieces)} contributions add up to a fused score of {fused:g}, which the {entity} "
        f"curve reads as a precision of {score:g}.",
        height,
    )
    keys = [Key(piece.kind, "bar", _kind_series(piece.kind)) for piece in pieces]
    figure.legend(
        [
            *({key.label: key for key in keys}.values()),
            Key("fused score", "bar", TOTAL),
            Key(curve.name, "line", curve),
            Key(f"threshold {threshold:g}", "rule"),
        ],
        24,
    )

    top = figure.plot(
        Plot(
            EXAMPLE_LEFT,
            EXAMPLE_CURVE_TOP,
            width,
            EXAMPLE_CURVE_HEIGHT,
            x_axis,
            y_axis,
            x_labels=False,
            small=False,
        ),
    )
    top.rule(y=threshold)
    top.line(curve, reading(line.read, [x for x, _ in line.knots], line.wider, high))

    for knot, precision in line.knots:
        if knot <= high:
            top.dot(
                curve,
                knot,
                precision,
                f"{entity} curve: fused score {knot:g} reads {precision:g}",
                {"panel": "curve", "x": f"{knot:.4f}", "y": f"{precision:.4f}"},
                radius=RADIUS,
            )

    top.guide([(fused, 0), (fused, score), (0, score)])
    top.dot(
        replace(NEUTRAL, name="calibrated score", marker="diamond"),
        fused,
        score,
        f"fused score {fused:g} reads a calibrated score of {score:g}",
        {"panel": "read", "x": f"{fused:.4f}", "y": f"{score:.4f}"},
        radius=6,
    )
    top.label(0, score, f"{score:g}", dx=8, dy=-8)

    centres = tuple(rows - index - 0.5 for index in range(rows))
    bars = figure.plot(
        Plot(
            EXAMPLE_LEFT,
            bars_top,
            width,
            EXAMPLE_ROW * rows,
            x_axis,
            Axis("", 0, rows, centres),
            y_labels=False,
            small=False,
        ),
    )
    start = 0.0

    for index, piece in enumerate(pieces):
        end = round(start + piece.contribution, 4)
        label = f"{piece.kind}: {piece.weight:g} x {piece.amount:g}"
        bars.row_label(centres[index], label)
        bars.bar(
            _kind_series(piece.kind),
            start,
            end,
            centres[index],
            EXAMPLE_ROW - 10,
            f"{piece.read}: weight {piece.weight:g} times amount {piece.amount:g} adds {piece.contribution:g}",
            {
                "panel": "contribution",
                "row": label,
                "x": f"{piece.contribution:.4f}",
                "low": f"{start:.4f}",
                "high": f"{end:.4f}",
            },
        )
        bars.label(end, centres[index], f"+{piece.contribution:g}", dx=6)
        start = end

    bars.row_label(centres[-1], "fused score")
    bars.bar(
        TOTAL,
        0,
        fused,
        centres[-1],
        EXAMPLE_ROW - 10,
        f"the contributions add up to a fused score of {fused:g}",
        {
            "panel": "total",
            "row": "fused score",
            "x": f"{fused:.4f}",
            "low": "0.0000",
            "high": f"{fused:.4f}",
        },
    )
    bars.label(fused, centres[-1], f"{fused:g}", dx=6)
    bars.guide([(fused, rows), (fused, centres[-1] + 0.35)])
    figure.text(EXAMPLE_LEFT + width / 2, height - 10, "Fused score", "axis-name", "middle")
    figure.y_name(14, EXAMPLE_CURVE_TOP + EXAMPLE_CURVE_HEIGHT / 2, "Precision")

    return figure.svg()


def walk_chart(
    title: str,
    entity: str,
    states: Sequence[State],
    line: Line,
    threshold: float,
) -> str:
    """Return a column's scores per added sibling on its curve, and its `threshold` crossing."""

    high = math.ceil(max(state.fused for state in states) * 1.5 / 0.25) * 0.25
    x_axis = Axis(
        "Fused score",
        0,
        high,
        tuple(0.25 * k for k in range(int(high / 0.25) + 1)),
        places=2,
    )
    y_axis = Axis("Precision", 0, 1, (0, 0.25, threshold, 0.75, 1), places=2)
    crossing = _crossing(line.read, threshold, high)
    height = WALK_TOP + WALK_HEIGHT + 52
    curve = replace(NEUTRAL, name=f"{entity} curve")
    figure = Figure(
        title,
        f"The {entity} curve, with the scores of the column as siblings are added: "
        + ", ".join(
            f"{state.label} fused {state.fused:g} reads {state.calibrated:g}" for state in states
        )
        + (
            f". The curve reaches the threshold of {threshold:g} at a fused score of {crossing:.4f}."
            if crossing is not None
            else f". The curve stays below the threshold of {threshold:g} over this range."
        ),
        height,
    )
    if len(states) > len(STATE_SERIES):
        raise ValueError(f"the palette tells {len(STATE_SERIES)} states apart, got {len(states)}")

    series = [
        Series(state.label, slot, marker, "solid")
        for state, (marker, slot) in zip(states, STATE_SERIES, strict=False)
    ]
    figure.legend(
        [
            Key(curve.name, "line", curve),
            *(Key(s.name, "dot", s) for s in series),
            Key(f"threshold {threshold:g}", "rule"),
        ],
        WALK_LEGEND,
    )
    plot = figure.plot(
        Plot(
            WALK_LEFT,
            WALK_TOP,
            720 - WALK_LEFT - WALK_RIGHT,
            WALK_HEIGHT,
            x_axis,
            y_axis,
            small=False,
        ),
    )
    plot.rule(y=threshold)
    plot.line(curve, reading(line.read, [x for x, _ in line.knots], line.wider, high))

    if crossing is not None:
        plot.guide([(crossing, 0), (crossing, threshold)])
        plot.dot(
            replace(NEUTRAL, name="threshold crossing", marker="diamond"),
            crossing,
            threshold,
            f"the curve reaches {threshold:g} at a fused score of {crossing:.4f}",
            {"panel": "crossing", "x": f"{crossing:.4f}", "y": f"{threshold:.4f}"},
            radius=5,
            hollow=True,
        )
        plot.label(crossing, 0.04, f"crosses {threshold:g} at {crossing:.4f}", dx=8, dy=0)

    for state, mark in zip(states, series, strict=True):
        plot.dot(
            mark,
            state.fused,
            state.calibrated,
            f"{state.label}: fused score {state.fused:g} reads {state.calibrated:g}, verdict {state.verdict}",
            {
                "panel": "state",
                "x": f"{state.fused:.4f}",
                "y": f"{state.calibrated:.4f}",
                "verdict": state.verdict,
            },
            radius=6,
        )
        plot.label(
            state.fused,
            state.calibrated,
            f"{state.calibrated:g}",
            dx=-10,
            dy=-8,
            anchor="end",
        )

    figure.text(
        WALK_LEFT + (720 - WALK_LEFT - WALK_RIGHT) / 2,
        height - 10,
        "Fused score",
        "axis-name",
        "middle",
    )
    figure.y_name(14, WALK_TOP + WALK_HEIGHT / 2, "Precision")

    return figure.svg()


def _kind_series(kind: str) -> Series:
    return Series(kind, KIND_SLOTS[kind], "square", "solid")


def _crossing(read: Callable[[float], float], threshold: float, high: float) -> float | None:
    if read(high) < threshold:
        return None

    low = 0.0

    for _ in range(40):
        middle = (low + high) / 2
        low, high = (low, middle) if read(middle) >= threshold else (middle, high)

    return high
