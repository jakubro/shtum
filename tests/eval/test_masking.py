"""PIIMB's masking scores are counted in merged characters and scored as the benchmark does."""

from __future__ import annotations

import pytest

from ._masking import masking_counts, masking_scores


@pytest.mark.parametrize(
    ("expected", "masked", "lengths", "counts", "scores"),
    [
        (
            [[(0, 5)]],
            [[(0, 5)]],
            [100],
            (5, 5, 5),
            {"precision": 1.0, "recall": 1.0, "f1": 1.0, "f2": 1.0, "fpr": 0.0},
        ),
        (
            [[]],
            [[]],
            [100],
            (0, 0, 0),
            {"precision": 0.0, "recall": 0.0, "f1": 0.0, "f2": 0.0, "fpr": 0.0},
        ),
        (
            [[]],
            [[(0, 10)]],
            [100],
            (0, 10, 0),
            {"precision": 0.0, "recall": 0.0, "f1": 0.0, "f2": 0.0, "fpr": 0.1},
        ),
        (
            [[(0, 10)]],
            [[(5, 15)]],
            [100],
            (10, 10, 5),
            {"precision": 0.5, "recall": 0.5, "f1": 0.5, "f2": 0.5, "fpr": 5 / 90},
        ),
        (
            [[(0, 20)]],
            [[(5, 10)]],
            [100],
            (20, 5, 5),
            {"precision": 1.0, "recall": 0.25, "f1": 0.4, "f2": 5 / 17, "fpr": 0.0},
        ),
        (
            [[(5, 10)]],
            [[(0, 20)]],
            [100],
            (5, 20, 5),
            {"precision": 0.25, "recall": 1.0, "f1": 0.4, "f2": 0.625, "fpr": 15 / 95},
        ),
        (
            [[(0, 5)]],
            [[(10, 15)]],
            [100],
            (5, 5, 0),
            {"precision": 0.0, "recall": 0.0, "f1": 0.0, "f2": 0.0, "fpr": 5 / 95},
        ),
        (
            [[(0, 10)], [(0, 10)]],
            [[(0, 10)], [(0, 5)]],
            [100, 100],
            (20, 15, 15),
            {"precision": 1.0, "recall": 0.75, "f1": 6 / 7, "f2": 15 / 19, "fpr": 0.0},
        ),
        (
            [[(0, 8), (5, 10)]],
            [[(0, 10)]],
            [100],
            (10, 10, 10),
            {"precision": 1.0, "recall": 1.0, "f1": 1.0, "f2": 1.0, "fpr": 0.0},
        ),
        (
            [[(0, 10)]],
            [[(0, 7), (5, 10)]],
            [100],
            (10, 10, 10),
            {"precision": 1.0, "recall": 1.0, "f1": 1.0, "f2": 1.0, "fpr": 0.0},
        ),
        (
            [[(0, 5), (10, 15)]],
            [[(0, 5)]],
            [100],
            (10, 5, 5),
            {"precision": 1.0, "recall": 0.5, "f1": 2 / 3, "f2": 5 / 9, "fpr": 0.0},
        ),
        (
            [[(0, 100)]],
            [[(0, 100)]],
            [100],
            (100, 100, 100),
            {"precision": 1.0, "recall": 1.0, "f1": 1.0, "f2": 1.0, "fpr": 0.0},
        ),
    ],
    ids=[
        "an exact mask",
        "nothing to mask, nothing masked",
        "masking where nothing was to be masked",
        "a partial overlap",
        "a mask inside the span",
        "a mask around the span",
        "a mask beside the span",
        "documents counted together, not averaged",
        "overlapping spans to mask counted once",
        "overlapping masks counted once",
        "two spans to mask, one masked",
        "a text that is all personal data",
    ],
)
def test_characters_are_counted_after_merging_and_scored_as_the_benchmark_scores_them(
    expected: list[list[tuple[int, int]]],
    masked: list[list[tuple[int, int]]],
    lengths: list[int],
    counts: tuple[int, int, int],
    scores: dict[str, float],
) -> None:
    found = masking_counts(expected, masked, ["x" * length for length in lengths])

    assert (found["support"], found["predicted"], found["correct"]) == counts
    assert found["text"] == sum(lengths)
    assert masking_scores(found) == pytest.approx(scores)
