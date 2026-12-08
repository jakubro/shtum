"""Fused scores become measured precision through a calibration fitted on training data."""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Callable
from functools import cache
from itertools import pairwise
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from shtum import Field, Scanner, Taxonomy
from shtum.classify import Calibration, calibration_group
from shtum.eval import LabelledField


REPO_ROOT = Path(__file__).resolve().parents[1]


def isotonic() -> Callable[[list[tuple[float, float, float]]], list[tuple[float, float]]]:
    """The calibration script's isotonic fit, loaded once."""

    return _loaded().isotonic


@cache
def _loaded() -> ModuleType:
    return script()


def fitted_at(knots: list[tuple[float, float]], score: float) -> float:
    """The value of a fit given as the two ends of each flat block, at a score inside one."""

    for (low, value), (high, other) in pairwise(knots):
        if low <= score <= high and value == other:
            return value

    return dict(knots)[score]


def script() -> ModuleType:
    """The calibration script, loaded by path: it is a script, not part of the package."""

    path = REPO_ROOT / "scripts" / "calibrate.py"
    spec = importlib.util.spec_from_file_location("calibrate", path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    return module


class TestCalibration:
    def test_no_knots_reports_the_fused_score(self) -> None:
        assert Calibration().score("email_address", 0.37, Taxonomy()) == pytest.approx(0.37)

    def test_an_adjudicated_verdict_reads_its_own_curves(self) -> None:
        calibration = Calibration(
            groups={"personal": ((0.0, 0.0), (1.0, 0.9))},
            pooled=((0.0, 0.0), (1.0, 0.8)),
            adjudicated_entities={"us_ssn": ((0.0, 0.0), (1.0, 0.1))},
            adjudicated_groups={"personal": ((0.0, 0.0), (1.0, 0.5))},
            adjudicated=((0.0, 0.0), (1.0, 0.4)),
        )
        adjudication = calibration.adjudication()

        assert calibration.score("email_address", 1.0, Taxonomy()) == pytest.approx(0.9)
        assert adjudication.score("us_ssn", 1.0, Taxonomy()) == pytest.approx(0.1)
        assert adjudication.score("email_address", 1.0, Taxonomy()) == pytest.approx(0.5)
        assert adjudication.score("api_key", 1.0, Taxonomy()) == pytest.approx(0.4)

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [(0.1, 0.05), (0.4, 0.2), (0.45, 0.4), (0.5, 0.6), (0.7, 0.75), (0.99, 0.9)],
    )
    def test_a_score_is_read_off_the_line_between_the_knots_around_it(
        self,
        raw: float,
        expected: float,
    ) -> None:
        calibration = Calibration(entities={"email_address": ((0.4, 0.2), (0.5, 0.6), (0.9, 0.9))})

        assert calibration.score("email_address", raw, Taxonomy()) == pytest.approx(expected)

    def test_an_entity_without_knots_takes_its_group_s_then_the_pooled_ones(self) -> None:
        calibration = Calibration(groups={"personal": ((0.0, 0.3),)}, pooled=((0.0, 0.1),))

        assert calibration.score("phone_number", 0.9, Taxonomy()) == pytest.approx(0.3)
        assert calibration.score("api_key", 0.9, Taxonomy()) == pytest.approx(0.1)

    def test_below_its_first_knot_a_curve_falls_toward_zero_under_a_higher_wider_curve(
        self,
    ) -> None:
        calibration = Calibration(entities={"age": ((0.5, 0.3),)}, pooled=((0.0, 0.9), (1.0, 0.9)))

        assert calibration.score("age", 0.4, Taxonomy()) == pytest.approx(0.24)

    @pytest.mark.parametrize(
        ("curves", "subject"),
        [
            ({"entities": {"age": ((0.4, 0.1), (0.4, 0.2))}}, "age"),
            ({"entities": {"age": ((0.4, 0.5), (0.6, 0.4))}}, "age"),
            ({"entities": {"age": ((0.4, 1.5),)}}, "age"),
            ({"entities": {"age": ((float("nan"), 0.5),)}}, "age"),
            (
                {"adjudicated_groups": {"personal": ((0.5, 0.5), (0.4, 0.6))}},
                "adjudicated personal",
            ),
        ],
    )
    def test_knots_out_of_order_or_range_are_refused_naming_their_curve(
        self,
        curves: dict[str, Any],
        subject: str,
    ) -> None:
        with pytest.raises(ValueError, match=subject):
            Calibration(**curves)

    @pytest.mark.parametrize("first", [((0.4, 0.94),), ((0.0, 0.3), (1.0, 1.0)), ((-0.5, 0.5),)])
    def test_a_score_below_zero_reads_zero(self, first: tuple[tuple[float, float], ...]) -> None:
        calibration = Calibration(entities={"age": first})

        assert calibration.score("age", -0.2, Taxonomy()) == pytest.approx(0.0)

    def test_a_group_and_an_entity_of_the_same_name_keep_their_own_curves(self) -> None:
        calibration = Calibration(
            entities={"credential": ((0.0, 0.9),)},
            groups={"credential": ((0.0, 0.2),)},
        )

        assert calibration.score("credential", 0.5, Taxonomy()) == pytest.approx(0.9)
        assert calibration.score("api_key", 0.5, Taxonomy()) == pytest.approx(0.2)

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [(0.006, 0.006), (0.3, 0.3), (0.4, 0.94), (0.9, 0.94)],
    )
    def test_weaker_evidence_than_a_curve_was_fitted_on_reads_the_wider_curve_capped(
        self,
        raw: float,
        expected: float,
    ) -> None:
        calibration = Calibration(entities={"age": ((0.4, 0.94),)}, pooled=((0.0, 0.0), (1.0, 1.0)))

        assert calibration.score("age", raw, Taxonomy()) == pytest.approx(expected)

    @pytest.mark.parametrize(
        ("entity", "group"),
        [
            ("email_address", "personal"),
            ("jwt", "credential"),
            ("iban", "financial"),
            ("personal", "personal"),
        ],
    )
    def test_an_entity_is_calibrated_under_its_nearest_top_level_group(
        self,
        entity: str,
        group: str,
    ) -> None:
        assert calibration_group(entity, Taxonomy()) == group

    def test_a_named_field_of_degrees_scores_from_real_columns(self) -> None:
        values = ("Master's degree", "Bachelor's degree", "High school diploma")
        (verdict,) = Scanner().classify([Field(("survey", "education"), values)])

        assert verdict.entity == "education_level"
        assert verdict.score > 0.5


class TestFit:
    @given(
        st.lists(
            st.tuples(
                st.integers(0, 1000).map(lambda n: n / 1000),
                st.sampled_from([0.0, 1.0]),
                st.integers(1, 5).map(float),
            ),
            min_size=1,
            max_size=30,
        ),
    )
    def test_isotonic_knots_rise_and_fit_no_worse_than_one_flat_line(
        self,
        pairs: list[tuple[float, float, float]],
    ) -> None:
        knots = isotonic()(pairs)
        total = sum(weight for _, _, weight in pairs)
        mean = sum(weight * outcome for _, outcome, weight in pairs) / total

        def error(fit: Callable[[float], float]) -> float:
            return sum(
                weight * (outcome - fit(round(score, 4))) ** 2 for score, outcome, weight in pairs
            )

        assert [value for _, value in knots] == sorted(value for _, value in knots)
        assert [score for score, _ in knots] == sorted(score for score, _ in knots)
        assert error(lambda score: fitted_at(knots, score)) <= error(lambda _: mean) + 1e-3 * total

    def test_a_real_field_weighs_one_and_a_synthetic_set_one_in_total(self) -> None:
        def labelled(count: int, entity: str) -> list[LabelledField]:
            return [LabelledField(Field(("t", f"c{index}")), entity) for index in range(count)]

        grouped = script().pairs(
            {"real": labelled(3, "email_address"), "generated": labelled(4, "pin")},
            lambda items: [(item.entity, 0.9) for item in items],
            lambda entity: entity,
            synthetic=("generated",),
        )

        assert grouped["email_address"] == [(0.9, 1.0, 1.0, "real")] * 3
        assert grouped["pin"] == [(0.9, 1.0, 0.25, "generated")] * 4

    def test_a_synthetic_field_of_a_labelled_entity_counts_only_above_a_curve_s_real_pairs(
        self,
    ) -> None:
        calibrate = script()
        real = [
            *(
                LabelledField(Field(("t", f"email{n}")), "email_address")
                for n in range(calibrate.MIN_PAIRS)
            ),
            LabelledField(Field(("t", "phone")), "phone_number"),
        ]
        synthetic = [
            LabelledField(Field(("t", name)), entity)
            for name, entity in (
                ("mail_low", "email_address"),
                ("mail_mid", "email_address"),
                ("mail_high", "email_address"),
                ("mobile", "phone_number"),
                ("cvv", "card_security_code"),
                ("pin", "pin"),
            )
        ]
        tops = {
            "phone": ("phone_number", 1.1),
            "mail_low": ("email_address", 0.8),
            "mail_mid": ("email_address", 1.0),
            "mail_high": ("email_address", 1.2),
            "mobile": ("phone_number", 1.3),
            "cvv": ("card_security_code", 0.7),
            "pin": ("pin", 0.6),
        }

        grouped = calibrate.pairs(
            {"real": real, "generated": synthetic},
            lambda items: [tops.get(item.field.path[-1], ("email_address", 0.9)) for item in items],
            lambda entity: entity,
            synthetic=("generated",),
        )
        lent = {
            key: sorted(score for score, _, _, source in held if source == "generated")
            for key, held in grouped.items()
        }

        assert lent["email_address"] == [1.0, 1.2]
        assert lent["phone_number"] == []
        assert lent["group:personal"] == [1.2, 1.3]
        assert grouped["card_security_code"] == [(0.7, 1.0, 0.5, "generated")]
        assert (1.2, 1.0, 0.5, "generated") in grouped["email_address"]
