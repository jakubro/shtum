"""Verdict scores track measured precision on the hold-out sets, within the published tolerance."""

from __future__ import annotations

import re
from functools import cache
from itertools import pairwise

import pytest

from scripts.accuracy_report.precision import (
    ENTITY_TOLERANCE,
    MIN_BUCKET,
    RISE_TOLERANCE,
    reliability,
)
from shtum.eval import LabelledField, load_fields
from ._harness import (
    FIELD_SETS,
    REAL_FIELD_SETS,
    fetch_script,
    field_verdicts,
    fused_again,
)
from ._replay import MODELS


pytestmark = pytest.mark.allow_hosts(["127.0.0.1", "::1"])

HELD = ("real", *(f"adjudicated:{model}" for model in MODELS))


@cache
def scored(pool: str) -> list[tuple[str, float, bool]]:
    """(entity, score, correct) per verdict naming an entity in one hold-out pool.

    `adjudicated:<model>` holds the verdicts fused again with that model's recorded answers, over
    the disputed set's hold-out and every field dataset's.
    """

    if pool.startswith("adjudicated:"):
        model = pool.removeprefix("adjudicated:")
        pairs = [
            pair for name in ("disputed-fields", *FIELD_SETS) for pair in fused_again(name, model)
        ]
    else:
        pairs = [
            pair
            for name in FIELD_SETS
            if (name in REAL_FIELD_SETS) == (pool == "real")
            for pair in field_verdicts(name)
        ]

    return [
        (verdict.entity, verdict.score, verdict.entity == item.entity)
        for item, verdict in pairs
        if verdict.entity
    ]


@pytest.mark.parametrize("pool", HELD)
def test_precision_does_not_fall_as_scores_rise(pool: str) -> None:
    rows = [row for row in reliability(scored(pool)) if row[2] >= MIN_BUCKET]

    assert all(high[3] >= low[3] - RISE_TOLERANCE for low, high in pairwise(rows))


@pytest.mark.parametrize("pool", HELD)
def test_entities_at_the_same_score_share_its_precision(pool: str) -> None:
    gaps = {
        (row[0], entity): abs(precision - row[3])
        for row in reliability(scored(pool))
        for entity, precision in row[4].items()
    }

    assert gaps
    assert {key: gap for key, gap in gaps.items() if gap > ENTITY_TOLERANCE} == {}


def test_the_real_hold_out_fills_two_buckets_so_a_rise_is_measured() -> None:
    assert sum(row[2] >= MIN_BUCKET for row in reliability(scored("real"))) >= 2


@pytest.mark.parametrize(
    ("name", "tuned"),
    [
        ("nemotron-pii", "fields-train"),
        ("sotab", "fields-train"),
        ("sotab-markup", "fields-dev"),
        ("uci", "fields-dev"),
        ("trl-gittables", "fields-dev"),
        ("schemapile", "fields-train"),
        ("schemapile", "fields-dev"),
    ],
)
def test_no_hold_out_table_was_fitted_or_tuned_on(name: str, tuned: str) -> None:
    fitted = {item.field.path[-2].casefold() for item in split(name, tuned)}
    holdout = {item.field.path[-2].casefold() for item in split(name, "fields-holdout")}

    assert fitted
    assert holdout
    assert not fitted & holdout


def test_no_schemapile_table_is_in_both_training_and_dev() -> None:
    sides = [
        {item.field.path[-2].casefold() for item in split("schemapile", output)}
        for output in ("fields-train", "fields-dev")
    ]

    assert all(sides)
    assert not sides[0] & sides[1]


def test_no_gittables_table_has_a_copy_on_the_other_side() -> None:
    copies = re.compile(r"(?:_\d+)?\.csv$")
    sides = [
        {copies.sub("", item.field.path[-2]).casefold() for item in split("trl-gittables", output)}
        for output in ("fields-dev", "fields-holdout")
    ]

    assert all(sides)
    assert not sides[0] & sides[1]


def test_no_table_of_the_further_sotab_tables_was_fitted_on() -> None:
    fitted = {item.field.path[-2] for item in split("sotab", "fields-train")}
    further = {
        item.field.path[-2]
        for output in ("fields-dev", "fields-holdout")
        for item in split("sotab-markup", output)
    }

    assert fitted
    assert further
    assert not fitted & further


def split(name: str, output: str) -> list[LabelledField]:
    """A public dataset's training, dev or hold-out split, as the calibration script reads it."""

    return load_fields(fetch_script().cached(name, output))
