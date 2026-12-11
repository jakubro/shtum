"""The precision-recall plane: marks placed by precision and recall, equal F-score curves behind."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import NamedTuple

from scripts.accuracy_report.precision import ratio, wilson
from .chart import (
    LEGEND_CHARACTER,
    LEGEND_GAP,
    LEGEND_SWATCH,
    LEGEND_Y,
    MARKER_RADIUS,
    Axis,
    Series,
    unit,
)
from .figure import Figure, Key
from .forest_chart import INTERVAL, NEUTRAL, Cell
from .plot import Plot


Box = tuple[float, float, float, float]
LEFT = 64
TOP = 52
WIDTH = 600
HEIGHT = 340
FOOTER = 52
RIGHT = 56
RADIUS_MIN = 4.0
RADIUS_MAX = 14.0
LABEL_CHARACTER = 6.0
LABEL_HEIGHT = 12
THICKNESS = 2
LEGEND_ROW = 18
STYLE = (
    "\n.halo{paint-order:stroke;stroke:var(--surface);stroke-width:3px;stroke-linejoin:round}"
    "\n.leader{fill:none;stroke:var(--ink-2);stroke-width:.75}"
)
RINGS = 5
RING_STEP = 14
DIRECTIONS = (
    (1.0, 0.0, "start"),
    (-1.0, 0.0, "end"),
    (0.0, -1.0, "middle"),
    (0.0, 1.0, "middle"),
    (0.7, -0.7, "start"),
    (-0.7, -0.7, "end"),
    (0.7, 0.7, "start"),
    (-0.7, 0.7, "end"),
)
LEVELS = (0.2, 0.4, 0.6, 0.8)
STEP = 0.005
MARGIN = 0.03


class Range(NamedTuple):
    """The lower and upper bound of a share's interval."""

    low: float
    high: float


class Mark(NamedTuple):
    """One mark on the plane: its label, precision and recall, series, tooltip and how it is drawn.

    A mark with no precision or no recall has no place on an axis and is listed beneath the plane.
    A range, where given, is drawn as a whisker through the mark. `size` scales its area where it
    is more than 0.
    """

    label: str
    precision: float | None
    recall: float | None
    series: Series
    tip: str
    hollow: bool = False
    size: int = 0
    labelled: bool = True
    precision_range: Range | None = None
    recall_range: Range | None = None


class Placed(NamedTuple):
    """A mark with the recall and precision it is placed at."""

    mark: Mark
    recall: float
    precision: float


class Link(NamedTuple):
    """A dashed line joining two marks of one subject, such as a tool before and after a change."""

    start: str
    end: str


class Merge(NamedTuple):
    """Two marks drawn as one under `label`, at the first's place, where their dots would overlap."""

    first: str
    second: str
    label: str


def plane(
    title: str,
    marks: Sequence[Mark],
    beta: int,
    *,
    links: Sequence[Link] = (),
    merges: Sequence[Merge] = (),
    keys: Sequence[Key] | None = None,
    size_name: str = "",
) -> str:
    """Return the plane of `marks` with curves of equal F-beta, each range a whisker on its mark."""

    placed = [
        Placed(mark, mark.recall, mark.precision)
        for mark in marks
        if mark.precision is not None and mark.recall is not None
    ]
    unplaced = [mark for mark in marks if mark.precision is None or mark.recall is None]
    x_axis = _axis("Recall", [_low(spot.recall, spot.mark.recall_range) for spot in placed])
    y_axis = _axis(
        "Precision",
        [_low(spot.precision, spot.mark.precision_range) for spot in placed],
    )
    placed, merged = _merged(placed, merges, x_axis, y_axis)
    kept = [mark for mark in marks if mark.label not in merged]
    notes = [_unplaced(mark) for mark in unplaced]
    ranged = any(spot.mark.precision_range or spot.mark.recall_range for spot in placed)
    rows = _rows(keys if keys is not None else _keys(kept, ranged, size_name))
    top = TOP + LEGEND_ROW * (len(rows) - 1)
    height = top + HEIGHT + FOOTER + 14 * len(notes)
    figure = Figure(title, _description(len(placed), len(unplaced), beta), height, style=STYLE)

    for number, row in enumerate(rows):
        figure.legend(row, 8, LEGEND_Y + LEGEND_ROW * number)

    plot = figure.plot(Plot(LEFT, top, WIDTH, HEIGHT, x_axis, y_axis, small=False))
    figure.text(LEFT + WIDTH / 2, top + HEIGHT + 34, "Recall", "axis-name", "middle")
    figure.y_name(16, top + HEIGHT / 2, "Precision")
    largest = max((spot.mark.size for spot in placed), default=0)
    boxes: list[Box] = []

    for level in LEVELS:
        for run in _runs(beta, level, x_axis, y_axis):
            plot.guide(run)

        if end := _end(beta, level, x_axis, y_axis):
            label = f"F{beta} {level:g}"
            figure.text(plot.px(end[0]) - 4, plot.py(end[1]) - 4, label, "tick small", "end")

    ends = {spot.mark.label: spot for spot in placed}

    for link in links:
        if link.start in ends and link.end in ends:
            plot.guide(
                [(ends[name].recall, ends[name].precision) for name in (link.start, link.end)],
            )

    for spot in sorted(placed, key=lambda s: -s.mark.size):
        mark = spot.mark
        radius = _radius(mark.size, largest)
        where = {"row": mark.label}

        if mark.recall_range:
            plot.bar(
                mark.series,
                mark.recall_range.low,
                mark.recall_range.high,
                spot.precision,
                THICKNESS,
                mark.tip,
                {
                    **where,
                    "panel": "recall",
                    "x": f"{spot.recall:.4f}",
                    "low": f"{mark.recall_range.low:.4f}",
                    "high": f"{mark.recall_range.high:.4f}",
                },
            )

        if mark.precision_range:
            plot.vbar(
                mark.series,
                spot.recall,
                mark.precision_range.low,
                mark.precision_range.high,
                THICKNESS,
                mark.tip,
                {
                    **where,
                    "panel": "precision",
                    "x": f"{spot.precision:.4f}",
                    "low": f"{mark.precision_range.low:.4f}",
                    "high": f"{mark.precision_range.high:.4f}",
                },
            )

        plot.dot(
            mark.series,
            spot.recall,
            spot.precision,
            mark.tip,
            {**where, "x": f"{spot.recall:.4f}", "y": f"{spot.precision:.4f}"},
            radius=radius,
            hollow=mark.hollow,
        )
        x, y = plot.px(spot.recall), plot.py(spot.precision)
        boxes.append((x - radius, y - radius, x + radius, y + radius))

    for spot in sorted((s for s in placed if s.mark.labelled), key=lambda s: -s.mark.size):
        mark = spot.mark
        x, y = plot.px(spot.recall), plot.py(spot.precision)
        radius = _radius(mark.size, largest)
        at = _spot(plot, mark.label, x, y, radius, boxes)
        figure.text(at.x, at.y, mark.label, "direct small halo", at.anchor)
        boxes.append(at.box)

        if at.ring:
            figure.leader(*_leader(at, x, y, radius))

    for number, note in enumerate(notes):
        figure.text(LEFT, top + HEIGHT + FOOTER - 6 + 14 * number, note, "tick small")

    return figure.svg()


def counted(
    label: str,
    precision: Cell,
    recall: Cell,
    series: Series,
    *,
    hollow: bool = False,
    size: int = 0,
    labelled: bool = True,
    intervals: bool = False,
) -> Mark:
    """Return the mark of a precision and recall from counts, with 95% Wilson intervals if asked."""

    p = precision.correct / precision.total if precision.total else None
    r = recall.correct / recall.total if recall.total else None
    tip = (
        f"{label}: precision {ratio(precision.correct, precision.total)}, "
        f"recall {ratio(recall.correct, recall.total)}"
    )

    return Mark(
        label,
        p,
        r,
        series,
        tip,
        hollow,
        size,
        labelled,
        Range(*wilson(precision.correct, precision.total)) if intervals and p is not None else None,
        Range(*wilson(recall.correct, recall.total)) if intervals and r is not None else None,
    )


def _axis(name: str, shares: Sequence[float]) -> Axis:
    low = max(0.0, math.floor((min(shares, default=0.0) - MARGIN) * 10) / 10)

    if 1 - low < 0.3:
        low = 0.7

    step = 0.1 if 1 - low <= 0.5 else 0.2
    count = round((1 - low) / step)

    return Axis(name, low, 1.0, tuple(round(low + step * k, 2) for k in range(count + 1)), places=1)


def _low(share: float | None, range_: Range | None) -> float:
    return range_.low if range_ else share or 0.0


def _radius(size: int, largest: int) -> float:
    if not size:
        return MARKER_RADIUS

    return RADIUS_MIN + (RADIUS_MAX - RADIUS_MIN) * math.sqrt(size / largest)


def _runs(beta: int, level: float, x: Axis, y: Axis) -> list[list[tuple[float, float]]]:
    runs: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = []
    squared = beta * beta
    steps = round((1 - x.low) / STEP)

    for step in range(steps + 1):
        recall = x.low + STEP * step
        denominator = (1 + squared) * recall - level * squared

        if denominator > 0 and y.low <= (precision := level * recall / denominator) <= 1:
            current.append((recall, precision))
        elif current:
            runs.append(current)
            current = []

    if current:
        runs.append(current)

    return [run for run in runs if len(run) > 1]


def _end(beta: int, level: float, x: Axis, y: Axis) -> tuple[float, float] | None:
    runs = _runs(beta, level, x, y)

    return runs[-1][-1] if runs else None


def _keys(marks: Sequence[Mark], intervals: bool, size_name: str) -> list[Key]:
    seen: dict[tuple[str, bool], Key] = {}

    for mark in marks:
        seen.setdefault(
            (mark.series.name, mark.hollow),
            Key(mark.series.name, "dot", mark.series, mark.hollow),
        )

    keys = list(seen.values()) if len(seen) > 1 else []

    if size_name:
        keys.append(Key(size_name, "dot", NEUTRAL))

    if intervals:
        keys.append(Key(INTERVAL, "line", NEUTRAL))

    return keys


def _merged(
    placed: Sequence[Placed],
    merges: Sequence[Merge],
    x: Axis,
    y: Axis,
) -> tuple[list[Placed], set[str]]:
    largest = max((spot.mark.size for spot in placed), default=0)
    spots = {spot.mark.label: spot for spot in placed}
    merged: set[str] = set()

    for merge in merges:
        first, second = spots.get(merge.first), spots.get(merge.second)

        if first and second and _touching(first, second, x, y, largest):
            tip = f"{first.mark.tip}; {second.mark.tip}"
            spots[merge.first] = first._replace(
                mark=first.mark._replace(label=merge.label, tip=tip),
            )
            merged.add(merge.second)

    return [spots[spot.mark.label] for spot in placed if spot.mark.label not in merged], merged


def _touching(a: Placed, b: Placed, x: Axis, y: Axis, largest: int) -> bool:
    gap = math.hypot(
        WIDTH * (unit(x, a.recall) - unit(x, b.recall)),
        HEIGHT * (unit(y, a.precision) - unit(y, b.precision)),
    )

    return gap < _radius(a.mark.size, largest) + _radius(b.mark.size, largest)


def _rows(keys: Sequence[Key]) -> list[list[Key]]:
    rows: list[list[Key]] = [[]]
    used = 8.0

    for key in keys:
        width = LEGEND_SWATCH + 8 + LEGEND_CHARACTER * len(key.label) + LEGEND_GAP

        if rows[-1] and used + width > 720 - RIGHT:
            rows.append([])
            used = 8.0

        rows[-1].append(key)
        used += width

    return rows


def _unplaced(mark: Mark) -> str:
    reason = "nothing predicted" if mark.precision is None else "nothing labelled"

    return f"Not placed, {reason}: {mark.label}"


def _description(placed: int, unplaced: int, beta: int) -> str:
    return (
        f"{placed} marks placed by recall across and precision up, with curves of equal F{beta} at "
        f"{', '.join(f'{level:g}' for level in LEVELS)} behind them; {unplaced} with no precision or recall "
        "to place are listed beneath."
    )


class Spot(NamedTuple):
    """Where a label is written: its anchor, the box it covers and how far it sits from its mark."""

    x: float
    y: float
    anchor: str
    box: Box
    ring: int


def _spot(plot: Plot, text: str, x: float, y: float, radius: float, taken: Sequence[Box]) -> Spot:
    width = LABEL_CHARACTER * len(text)
    best: tuple[float, Spot] | None = None

    for ring in range(RINGS):
        gap = radius + 4 + RING_STEP * ring

        for dx, dy, anchor in DIRECTIONS:
            ox = x + dx * gap
            centre = y + dy * gap + dy * LABEL_HEIGHT / 2
            left = {"start": ox, "end": ox - width, "middle": ox - width / 2}[anchor]
            box = (left, centre - LABEL_HEIGHT / 2, left + width, centre + LABEL_HEIGHT / 2)
            inside = (
                plot.left <= box[0]
                and box[2] <= plot.left + plot.width + RIGHT
                and plot.top <= box[1]
                and box[3] <= plot.top + plot.height
            )
            overlap = sum(_overlap(box, other) for other in taken) + (0 if inside else 10_000)
            spot = Spot(ox, centre + LABEL_HEIGHT / 2 - 2, anchor, box, ring)

            if best is None or overlap < best[0]:
                best = (overlap, spot)

            if not overlap:
                return spot

    assert best is not None

    return best[1]


def _leader(
    spot: Spot,
    x: float,
    y: float,
    radius: float,
) -> tuple[tuple[float, float], tuple[float, float]]:
    left, top, right, bottom = spot.box
    end = (min(max(x, left), right), min(max(y, top), bottom))
    length = math.hypot(end[0] - x, end[1] - y) or 1.0
    start = (x + (end[0] - x) / length * radius, y + (end[1] - y) / length * radius)

    return start, end


def _overlap(a: Box, b: Box) -> float:
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])

    return width * height if width > 0 and height > 0 else 0.0
