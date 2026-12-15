"""The head-to-head section states each paired test's result and marks supported differences."""

from __future__ import annotations

from xml.etree import ElementTree

import pytest

from scripts.head_to_head.figures import record
from scripts.head_to_head.paired import paired_tests
from scripts.head_to_head.rows import COMPARED, SHTUM, STRUCTURED
from scripts.head_to_head.section import charts, section


COUNTS = {
    "tab": {"support": 10, "predicted": 10, "exact": 5, "overlap": 8},
    "secrets-bench": {"support": 10, "found": 9, "alike": 10, "flagged": 0},
}
FIELDS = {"support": 20, "predicted": 18, "correct": 15}
SHTUM_RIGHT = [True] * 10 + [False] * 2 + [True] * 8
WORSE = [False] * 10 + [True] * 2 + [True] * 8


def drawn_texts(svg: str) -> set[str]:
    """The text of every text element the chart draws."""

    return {
        element.text or ""
        for element in ElementTree.fromstring(svg).iter("{http://www.w3.org/2000/svg}text")
    }


@pytest.mark.parametrize(
    ("dataset", "outcomes", "row", "starred", "plain"),
    [
        (
            "uci",
            {"right": {SHTUM: SHTUM_RIGHT, STRUCTURED: WORSE}},
            f"| {STRUCTURED} | 20 | 10 | 2 | 0.039 | 0.039 | shtum | yes |",
            f"{STRUCTURED} *",
            f"{SHTUM} *",
        ),
        (
            "tab",
            {
                "exact": {SHTUM: SHTUM_RIGHT, STRUCTURED: SHTUM_RIGHT},
                "overlap": {SHTUM: [False] * 20, STRUCTURED: [True] * 20},
            },
            f"| {STRUCTURED}, overlap | 20 | 0 | 20 | 1.91e-06 | 3.81e-06 | {STRUCTURED} | yes |",
            f"{STRUCTURED}, overlap *",
            f"{STRUCTURED} *",
        ),
    ],
)
def test_a_paired_test_is_a_row_beneath_its_datasets_counts_and_a_supported_difference_is_written_on_its_chart(
    dataset: str,
    outcomes: dict[str, dict[str, list[bool]]],
    row: str,
    starred: str,
    plain: str,
) -> None:
    tables = {
        name: [(SHTUM, COUNTS.get(name, FIELDS)), (STRUCTURED, COUNTS.get(name, FIELDS))]
        for name in COMPARED
    }
    data = record(tables, {"tool": "1.0"}, paired_tests({dataset: outcomes}))

    texts = drawn_texts(charts(data)[f"accuracy/head-to-head-{dataset}.svg"])

    assert row in "\n".join(section(data))
    assert starred in texts
    assert plain not in texts
    assert SHTUM in texts
