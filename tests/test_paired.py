"""A paired test says which tool a difference favours and how sure; Holm's holds the family."""

from __future__ import annotations

import pytest

from scripts.head_to_head.paired import holm, mcnemar, paired_tests
from scripts.head_to_head.rows import NER, SHTUM


@pytest.mark.parametrize(
    ("shtum_only", "other_only", "expected"),
    [
        (0, 0, 1.0),
        (3, 0, 0.25),
        (10, 2, 158 / 4096),
        (2, 10, 158 / 4096),
        (5, 5, 1.0),
    ],
)
def test_mcnemar_is_the_two_sided_exact_binomial_tail_of_the_discordant_items(
    shtum_only: int,
    other_only: int,
    expected: float,
) -> None:
    assert mcnemar(shtum_only, other_only) == pytest.approx(expected)


def test_holm_scales_the_smallest_by_the_count_and_never_lets_an_adjusted_value_fall() -> None:
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm([0.6, 0.9]) == pytest.approx([1.0, 1.0])


def test_a_tool_is_tested_against_shtum_on_its_items_and_the_ner_extra_is_not_a_tool() -> None:
    shtum = [True] * 10 + [False] * 2 + [True] * 8
    worse = [False] * 10 + [True] * 2 + [True] * 8
    outcomes = {"set": {"right": {SHTUM: shtum, NER: worse, "tool": worse, "twin": shtum}}}

    tests = paired_tests(outcomes)

    assert [t["scanner"] for t in tests] == ["tool", "twin"]
    tool, twin = tests
    assert (tool["items"], tool["shtum_only"], tool["other_only"]) == (20, 10, 2)
    assert tool["favours"] == SHTUM
    assert tool["p"] == pytest.approx(158 / 4096)
    assert tool["adjusted_p"] == pytest.approx(2 * 158 / 4096)
    assert not tool["supported"]
    assert (twin["favours"], twin["p"], twin["supported"]) == ("neither", 1.0, False)


def test_a_difference_favours_the_tool_that_is_right_alone_more_often() -> None:
    shtum = [False] * 12
    tool = [True] * 12

    (test,) = paired_tests({"set": {"right": {SHTUM: shtum, "tool": tool}}})

    assert test["favours"] == "tool"
    assert test["supported"]
