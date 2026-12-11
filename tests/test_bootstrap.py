"""A PIIMB interval resamples its task's sentences, the same draws for every configuration."""

from __future__ import annotations

import pytest

from scripts.datasets.piimb import ENGLISH_TASKS, TASKS
from scripts.head_to_head import bootstrap


@pytest.fixture(autouse=True)
def few_resamples(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bootstrap, "RESAMPLES", 400)


def sentences(masked: int, missed: int, wrong: int, count: int) -> list[tuple[int, int, int, int]]:
    """`count` sentences of (to mask, masked, masked rightly, characters) counts.

    `masked` perfect, `missed` unmasked, `wrong` over-masked.
    """

    held = [(10, 10, 10, 100)] * masked + [(10, 0, 0, 100)] * missed
    held += [(0, 10, 0, 100)] * wrong

    return held + [(0, 0, 0, 100)] * (count - len(held))


def intervals(
    per_task: dict[str, list[tuple[int, int, int, int]]],
) -> dict[str, dict[str, dict[str, tuple[float, float]]]]:
    """Both configurations' intervals over the same per-task sentences."""

    return bootstrap.intervals({"Default install": per_task, "NER extra": per_task})


def test_a_score_every_sentence_agrees_on_has_an_interval_of_one_point() -> None:
    perfect = sentences(masked=20, missed=0, wrong=0, count=40)

    held = intervals(dict.fromkeys(TASKS, perfect))

    assert held["Default install"]["gretel"]["recall"] == (1.0, 1.0)
    assert held["NER extra"][bootstrap.AVERAGE]["precision"] == (1.0, 1.0)


def test_a_score_the_sentences_disagree_on_has_an_interval_around_its_point_that_narrows_with_more_sentences() -> (
    None
):
    small = sentences(masked=10, missed=10, wrong=0, count=20)
    large = sentences(masked=100, missed=100, wrong=0, count=200)

    narrow, wide = (
        intervals(dict.fromkeys(TASKS, held))["Default install"]["privy"]["recall"]
        for held in (large, small)
    )

    assert narrow[0] < 0.5 < narrow[1]
    assert narrow[1] - narrow[0] < wide[1] - wide[0]
    assert 0.2 < wide[0] < 0.4
    assert 0.6 < wide[1] < 0.8


def test_the_english_average_resamples_the_english_tasks_together() -> None:
    per_task = {
        task: sentences(masked=100 if task in ENGLISH_TASKS else 0, missed=100, wrong=0, count=200)
        for task in TASKS
    }

    held = intervals(per_task)["Default install"]

    assert held[bootstrap.AVERAGE]["recall"][1] - held[bootstrap.AVERAGE]["recall"][0] < (
        held["gretel"]["recall"][1] - held["gretel"]["recall"][0]
    )
    assert held["mapa-eur-lex"]["recall"] == (0.0, 0.0)
