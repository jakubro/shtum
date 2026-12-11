"""The speed charts mark every saved run, its median, the speedup over one worker and the spread."""

from __future__ import annotations

from typing import Any
from xml.etree import ElementTree

import pytest

from scripts.docs_pages import speed_charts


CONFIGURATIONS: list[dict[str, Any]] = [
    {"id": "shtum-1", "tool": "shtum, base install", "setting": "1 worker", "workers": 1},
    {"id": "shtum-2", "tool": "shtum, base install", "setting": "2 workers", "workers": 2},
    {"id": "shtum-4", "tool": "shtum, base install", "setting": "4 workers", "workers": 4},
    {"id": "shtum-extra-8", "tool": "shtum, `speed` extra", "setting": "8 workers", "workers": 8},
    {"id": "scanner", "tool": "scanner 1.0", "setting": "8 threads", "workers": None},
]
CORPORA = [
    {"name": "code-repo", "tag": "1.0", "kind": "source code"},
    {"name": "data-repo", "tag": "2.0", "kind": "data files"},
]
SECONDS = {
    "code-repo": {
        "shtum-1": [12.0, 10.0, 14.0],
        "shtum-2": [6.0, 7.0, 5.0],
        "shtum-4": [4.0, 3.0, 5.0],
        "shtum-extra-8": [2.0, 2.0, 2.0],
        "scanner": [1.0, 4.5, 0.5],
    },
    "data-repo": {
        "shtum-1": [20.0, 24.0, 22.0],
        "shtum-2": [18.0, 12.0, 14.0],
        "shtum-4": [11.0, 13.0, 12.0],
        "shtum-extra-8": [12.0, 12.0, 12.0],
        "scanner": [4.0, 4.0, 4.0],
    },
}
CPU = {
    "code-repo": {
        "shtum-1": [11.0, 12.0, 13.0],
        "shtum-2": [14.0, 15.0, 16.0],
        "shtum-4": [18.0, 19.0, 20.0],
        "shtum-extra-8": [30.0, 30.0, 30.0],
        "scanner": [3.0, 3.0, 3.0],
    },
    "data-repo": {
        "shtum-1": [21.0, 22.0, 23.0],
        "shtum-2": [24.0, 26.0, 28.0],
        "shtum-4": [31.0, 32.0, 33.0],
        "shtum-extra-8": [40.0, 40.0, 40.0],
        "scanner": [5.0, 5.0, 5.0],
    },
}
DATA: dict[str, Any] = {
    "conditions": {"usable_cpus": 2, "rounds": 3},
    "corpora": CORPORA,
    "configurations": CONFIGURATIONS,
    "runs": [
        {
            "corpus": corpus["name"],
            "configuration": configuration["id"],
            "round": number,
            "seconds": SECONDS[corpus["name"]][configuration["id"]][number - 1],
            "cpu_seconds": CPU[corpus["name"]][configuration["id"]][number - 1],
            "load": 1.0,
        }
        for number in (1, 2, 3)
        for configuration in CONFIGURATIONS
        for corpus in CORPORA
    ],
}


def marks(svg: str, **wanted: str) -> list[dict[str, str]]:
    """The attributes of every chart element whose data attributes hold all the wanted values."""

    return [
        element.attrib
        for element in ElementTree.fromstring(svg).iter()
        if all(element.attrib.get(f"data-{key}") == value for key, value in wanted.items())
    ]


@pytest.mark.parametrize(
    ("corpus", "panel", "role", "expected"),
    [
        (
            "code-repo",
            "wall",
            "run",
            [(1, 12), (1, 10), (1, 14), (2, 6), (2, 7), (2, 5), (4, 4), (4, 3), (4, 5)],
        ),
        (
            "data-repo",
            "wall",
            "run",
            [(1, 20), (1, 24), (1, 22), (2, 18), (2, 12), (2, 14), (4, 11), (4, 13), (4, 12)],
        ),
        ("code-repo", "wall", "median", [(1, 12), (2, 6), (4, 4)]),
        ("data-repo", "wall", "median", [(1, 22), (2, 14), (4, 12)]),
        (
            "data-repo",
            "speedup",
            "run",
            [
                (1, 22 / 20),
                (1, 22 / 24),
                (1, 1.0),
                (2, 22 / 18),
                (2, 22 / 12),
                (2, 22 / 14),
                (4, 2.0),
                (4, 22 / 13),
                (4, 22 / 12),
            ],
        ),
        ("code-repo", "speedup", "median", [(1, 1.0), (2, 2.0), (4, 3.0)]),
        ("data-repo", "speedup", "median", [(1, 1.0), (2, 22 / 14), (4, 22 / 12)]),
        ("code-repo", "cpu", "median", [(1, 12), (2, 15), (4, 19)]),
        ("data-repo", "cpu", "median", [(1, 22), (2, 26), (4, 32)]),
    ],
)
def test_the_scaling_chart_marks_every_run_of_the_base_install_on_each_corpus_apart(
    corpus: str,
    panel: str,
    role: str,
    expected: list[tuple[int, float]],
) -> None:
    drawn = marks(speed_charts.scaling_figure(DATA), corpus=corpus, panel=panel, role=role)
    found = sorted((int(mark["data-x"]), float(mark["data-y"])) for mark in drawn)

    assert [x for x, _ in found] == [x for x, _ in sorted(expected)]
    assert [y for _, y in found] == pytest.approx([y for _, y in sorted(expected)], abs=1e-4)


def test_the_runs_chart_marks_every_run_of_each_corpus_its_median_and_its_spread_from_it() -> None:
    svg = speed_charts.runs_figure(DATA)
    walls = [
        mark
        for series in ("shtum run", "scanner run")
        for mark in marks(svg, panel="seconds", series=series)
    ]
    spread = {
        (mark["data-corpus"], mark["data-row"], mark["data-round"]): float(mark["data-x"])
        for series in ("shtum run", "scanner run")
        for mark in marks(svg, panel="spread", series=series)
    }
    medians = {
        (mark["data-corpus"], mark["data-row"]): float(mark["data-x"])
        for mark in marks(svg, panel="seconds", series="median")
    }

    assert len(walls) == 30
    assert medians["code-repo", "shtum, 1 worker"] == pytest.approx(12.0)
    assert medians["data-repo", "shtum, 1 worker"] == pytest.approx(22.0)
    assert medians["data-repo", "scanner 1.0, 8 threads"] == pytest.approx(4.0)
    assert spread["code-repo", "shtum, 1 worker", "2"] == pytest.approx(-100 / 6, abs=1e-3)
    assert spread["data-repo", "shtum, 1 worker", "1"] == pytest.approx(-100 / 11, abs=1e-3)
    assert spread["data-repo", "scanner 1.0, 8 threads", "3"] == pytest.approx(0.0, abs=1e-3)
    assert spread["code-repo", "scanner 1.0, 8 threads", "2"] == pytest.approx(350.0, abs=1e-3)
