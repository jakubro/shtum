"""The accuracy charts draw their tables' counts: shares with intervals, none for a zero total."""

from __future__ import annotations

from xml.etree import ElementTree

import pytest

from scripts.accuracy_report.precision import Cut, Reliability
from scripts.docs_pages import accuracy_charts
from scripts.docs_pages.chart import Series
from scripts.docs_pages.folded import Drawn, fold
from scripts.docs_pages.forest_chart import Cell
from scripts.docs_pages.plane_chart import Merge, counted, plane


def marks(svg: str) -> list[dict[str, str]]:
    """Each element of the chart that carries plotted values, as its `data-*` attributes."""

    root = ElementTree.fromstring(svg)

    return [
        {
            key.removeprefix("data-"): value
            for key, value in element.attrib.items()
            if key.startswith("data-")
        }
        for element in root.iter()
        if "data-series" in element.attrib
    ]


def texts(svg: str) -> list[str]:
    """The text of every text element the chart draws, in order."""

    return [
        element.text or ""
        for element in ElementTree.fromstring(svg).iter("{http://www.w3.org/2000/svg}text")
    ]


def test_an_entity_is_drawn_at_its_share_with_its_interval_and_a_missing_share_is_written_none() -> (
    None
):
    items = [
        ("seen", {"support": 20, "predicted": 20, "correct": 18}),
        ("unseen", {"support": 5, "predicted": 0, "correct": 0}),
    ]

    drawn = marks(accuracy_charts.entities("a-set", items).svg)
    precision = [m for m in drawn if m["panel"] == "Precision"]
    dot = next(m for m in precision if m["row"] == "seen (20)" and "correct" in m)
    interval = next(m for m in precision if m["row"] == "seen (20)" and "low" in m)

    assert float(dot["x"]) == pytest.approx(0.9)
    assert (round(float(interval["low"]), 2), round(float(interval["high"]), 2)) == (0.70, 0.97)
    assert not [m for m in precision if m["row"] == "unseen (5)"]
    assert "none predicted" in texts(accuracy_charts.entities("a-set", items).svg)


def test_a_mark_with_nothing_predicted_is_listed_beneath_the_plane_not_placed() -> None:
    series = Series("tool", 1, "circle", "solid")
    shown = counted("seen", Cell(9, 10), Cell(9, 20), series)
    silent = counted("silent", Cell(0, 0), Cell(0, 20), series)

    svg = plane("Two tools", [shown, silent], 1)

    assert [m["row"] for m in marks(svg)] == ["seen"]
    assert "Not placed, nothing predicted: silent" in texts(svg)


@pytest.mark.parametrize(
    ("other", "rows"),
    [
        (Cell(90, 100), ["seen and other"]),
        (Cell(30, 100), ["seen", "other"]),
    ],
)
def test_two_marks_are_drawn_as_one_under_the_merged_label_only_where_their_dots_overlap(
    other: Cell,
    rows: list[str],
) -> None:
    series = Series("tool", 1, "circle", "solid")
    seen = counted("seen", Cell(90, 100), Cell(90, 100), series)
    near_or_far = counted("other", other, other, series)

    svg = plane(
        "Two tools",
        [seen, near_or_far],
        1,
        merges=[Merge("seen", "other", "seen and other")],
    )

    assert [m["row"] for m in marks(svg)] == rows


def test_a_reliability_bucket_is_drawn_at_its_mean_score_and_precision_with_its_verdict_count() -> (
    None
):
    rows = [
        Reliability(0.5, 0.6, 38, 0.737, (0.58, 0.85), {}, 0.568),
        Reliability(0.9, 1.0, 1425, 0.95, (0.94, 0.96), {}, 0.972),
    ]

    drawn = marks(accuracy_charts.reliable("A pool", rows, 0.023).svg)
    dots = [m for m in drawn if "count" in m]
    whiskers = [m for m in drawn if m.get("panel") == "interval"]
    strip = [m for m in drawn if "count" not in m and "panel" not in m]

    assert [(float(m["x"]), float(m["y"]), int(m["count"])) for m in dots] == [
        (0.568, 0.737, 38),
        (0.972, 0.95, 1425),
    ]
    assert [(float(m["low"]), float(m["high"])) for m in whiskers] == [(0.58, 0.85), (0.94, 0.96)]
    assert [int(m["x"]) for m in strip] == [38, 1425]


def test_a_threshold_is_drawn_at_its_precision_and_recall_and_no_precision_where_nothing_is_kept() -> (
    None
):
    cuts = [Cut(0.5, 100, 80, 200), Cut(0.9, 50, 49, 200), Cut(1.0, 0, 0, 200)]

    drawn = marks(accuracy_charts.thresholds("A pool", cuts).svg)
    dots = [m for m in drawn if "y" in m]
    by_panel = {
        panel: [(float(m["x"]), float(m["y"])) for m in dots if m["series"] == panel.capitalize()]
        for panel in ("precision", "recall")
    }

    assert by_panel == {
        "precision": [(0.5, 0.8), (0.9, 0.98)],
        "recall": [(0.5, 0.4), (0.9, 0.245), (1.0, 0.0)],
    }
    assert {m["panel"] for m in drawn if "panel" in m} == {"precision", "recall"}


def test_a_chart_is_kept_by_its_path_and_two_charts_never_share_one() -> None:
    charts: dict[str, str] = {}

    lines = fold(charts, "first", Drawn("A title", "<svg/>"), ["| a |", "|---|"])

    assert lines[0] == "![A title](accuracy/first.svg)"
    assert charts == {"accuracy/first.svg": "<svg/>"}

    with pytest.raises(ValueError, match=r"accuracy/first\.svg"):
        fold(charts, "first", Drawn("Again", "<svg/>"), [])
