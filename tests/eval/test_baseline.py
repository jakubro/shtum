"""The gate: no recorded score falls, and nothing the baseline holds goes unmeasured."""

from __future__ import annotations

import pytest

from ._harness import Measured, compare, measure, read_baseline


pytestmark = pytest.mark.allow_hosts(["127.0.0.1", "::1"])


def fields(support: int, predicted: int, correct: int) -> dict[str, int]:
    """Counts of a field dataset's entity."""

    return {"support": support, "predicted": predicted, "correct": correct}


def spans(support: int, predicted: int, exact: int, overlap: int) -> dict[str, int]:
    """Counts of a string dataset's entity."""

    return {"support": support, "predicted": predicted, "exact": exact, "overlap": overlap}


def gate(before: dict[str, int], now: dict[str, int]) -> list[str]:
    """What the gate reports when `iban` of dataset `fields-x` goes from `before` to `now`."""

    return compare(
        {"fields-x": {"iban": before}},
        {"fields-x": Measured({"iban": now}, frozenset())},
    )


def test_no_measured_score_falls_below_the_baseline() -> None:
    measured = measure()
    problems = compare(read_baseline(), measured)

    assert not problems, "\n".join(problems)


@pytest.mark.parametrize(
    ("before", "now", "fallen"),
    [
        (fields(20, 20, 19), fields(20, 20, 16), {"precision", "recall", "f1"}),
        (fields(20, 20, 10), fields(20, 10, 9), {"recall"}),
        (fields(2, 2, 1), fields(2, 0, 0), {"precision", "recall", "f1"}),
        (fields(97043, 97043, 80001), fields(97043, 97043, 80000), {"precision", "recall", "f1"}),
        (spans(4, 4, 2, 3), spans(4, 4, 1, 3), {"exact.precision", "exact.recall", "exact.f1"}),
    ],
    ids=["all three", "recall alone", "no longer found", "one detection in 97,043", "exact spans"],
)
def test_a_score_that_falls_fails_naming_the_dataset_the_entity_and_the_metric(
    before: dict[str, int],
    now: dict[str, int],
    fallen: set[str],
) -> None:
    problems = gate(before, now)

    assert problems
    assert all("fields-x" in line and "iban" in line for line in problems)
    assert {metric for metric in fallen if any(metric in line for line in problems)} == fallen
    assert len(problems) == len(fallen)


@pytest.mark.parametrize(
    ("before", "now"),
    [
        (fields(10, 10, 5), fields(20, 20, 10)),
        (fields(4, 4, 2), fields(4, 4, 3)),
        (fields(3, 0, 0), fields(3, 0, 0)),
        (fields(0, 68, 0), fields(0, 10, 0)),
        (spans(4, 4, 1, 2), spans(4, 4, 2, 2)),
    ],
    ids=["counts double", "a rise", "unchanged", "fewer false positives", "a rise in spans"],
)
def test_a_rise_or_counts_that_move_without_lowering_a_score_pass(
    before: dict[str, int],
    now: dict[str, int],
) -> None:
    assert gate(before, now) == []


@pytest.mark.parametrize(
    ("before", "now"),
    [
        (fields(0, 68, 0), fields(0, 500, 0)),
        (fields(96, 0, 0), fields(96, 1, 0)),
        (spans(15, 15, 0, 0), spans(15, 40, 0, 0)),
    ],
    ids=["more false positives", "the first false positive", "spans"],
)
def test_predictions_rising_where_nothing_is_correct_fail(
    before: dict[str, int],
    now: dict[str, int],
) -> None:
    problems = gate(before, now)

    assert problems
    assert all("fields-x" in line and "iban" in line and "precision" in line for line in problems)


@pytest.mark.parametrize(
    ("before", "now"),
    [
        (fields(2, 2, 1), None),
        (fields(3, 0, 0), None),
        (fields(0, 68, 0), None),
        (spans(3, 3, 0, 0), None),
        (fields(30, 5, 0), fields(30, 0, 0)),
        (fields(0, 68, 0), fields(0, 0, 0)),
        (spans(15, 15, 0, 0), spans(15, 0, 0, 0)),
    ],
    ids=[
        "a score",
        "labelled and never predicted",
        "false positives only",
        "spans, none correct",
        "kept with false positives only, no longer predicted",
        "kept with nothing labelled, no longer predicted",
        "spans kept, none correct, no longer predicted",
    ],
)
def test_an_entity_no_longer_measured_fails(
    before: dict[str, int],
    now: dict[str, int] | None,
) -> None:
    measured = Measured({} if now is None else {"iban": now}, frozenset())

    problems = compare({"fields-x": {"iban": before}}, {"fields-x": measured})

    assert problems
    assert all("fields-x" in line and "iban" in line for line in problems)


@pytest.mark.parametrize(
    ("counts", "emitted"),
    [(spans(1, 1, 1, 1), frozenset({"iban"})), (fields(7, 0, 0), frozenset())],
    ids=["emitted", "labelled and never predicted"],
)
def test_an_entity_the_baseline_does_not_record_fails(
    counts: dict[str, int],
    emitted: frozenset[str],
) -> None:
    (problem,) = compare({}, {"fields-x": Measured({"iban": counts}, emitted)})

    assert "fields-x" in problem
    assert "iban" in problem


def test_a_dataset_the_gate_no_longer_evaluates_fails() -> None:
    baseline = {"fields-gone": {"iban": fields(1, 1, 1)}}

    (problem,) = compare(baseline, {})

    assert "fields-gone" in problem
