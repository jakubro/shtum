"""The curve charts draw a curve through its knots and mark where it reaches the threshold."""

from __future__ import annotations

from collections.abc import Callable
from xml.etree import ElementTree

import pytest

from scripts.docs_pages import curve_charts


def crossing_drawn(read: Callable[[float], float], threshold: float) -> float | None:
    """The fused score where the sibling-walk chart marks the curve crossing the threshold, or None."""

    line = curve_charts.Line("ordinary", [(0.6, 1.0)], read, [], [])
    state = curve_charts.State("no siblings", 0.6, read(0.6), "none")
    svg = curve_charts.walk_chart("title", "person_name", [state], line, threshold)
    marks = [
        element.attrib
        for element in ElementTree.fromstring(svg).iter()
        if element.attrib.get("data-panel") == "crossing"
    ]

    return float(marks[0]["data-x"]) if marks else None


@pytest.mark.parametrize(
    ("read", "threshold", "expected"),
    [
        (lambda x: min(1.0, x / 0.6), 0.5, 0.3),
        (lambda x: min(1.0, x / 0.6), 0.9, 0.54),
        (lambda x: 0.0 if x < 0.4 else 1.0, 0.5, 0.4),
        (lambda x: 0.1, 0.5, None),
    ],
)
def test_the_crossing_is_the_fused_score_where_the_curve_reaches_the_threshold(
    read: Callable[[float], float],
    threshold: float,
    expected: float | None,
) -> None:
    assert crossing_drawn(read, threshold) == pytest.approx(expected, abs=1e-3)


def test_a_curve_is_drawn_through_every_knot_and_the_wider_knots_below_its_first() -> None:
    def read(x: float) -> float:
        return min(x, 0.5)

    xs = {x for x, _ in curve_charts.reading(read, own=[0.4, 0.6], wider=[0.1, 0.7], high=1.0)}

    assert {0.0, 0.1, 0.4, 0.6, 1.0} <= xs
    assert 0.7 not in xs
