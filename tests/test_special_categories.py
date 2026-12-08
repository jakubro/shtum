"""Special categories of personal data are read from column names, value words and value shapes."""

from __future__ import annotations

import pytest

from shtum import Field, Scanner


SCANNER = Scanner()


def verdict(name: str, values: tuple[str, ...] = ()) -> tuple[str | None, float]:
    """The entity and score of one field named `name` holding `values`."""

    (found,) = SCANNER.classify([Field(("patients", name), values)])

    return found.entity, found.score


@pytest.mark.parametrize(
    ("name", "values", "entity"),
    [
        ("blood_type", ("A+", "O-", "AB+"), "health"),
        ("diagnosis_code", ("E11.9", "I10", "J45.909"), "health"),
        ("c3", ("Catholic", "Muslim", "Hindu", "None"), "religion"),
        ("party_affiliation", (), "political_opinion"),
        ("c5", ("straight", "gay", "bisexual", "lesbian"), "sexual_orientation"),
        ("religious_belief", (), "religion"),
        ("biometric_identifier", (), "biometric_data"),
        ("health_plan_beneficiary_number", (), "health_insurance_number"),
        ("type_of_disability", ("Mobility impairment",), "health"),
    ],
)
def test_a_special_category_is_read_from_its_name_or_its_values(
    name: str,
    values: tuple[str, ...],
    entity: str,
) -> None:
    assert verdict(name, values)[0] == entity


@pytest.mark.parametrize("values", [("E11.9", "I10", "J45.909"), ("A+", "O-", "AB+", "B+")])
def test_code_shapes_alone_hold_nothing(values: tuple[str, ...]) -> None:
    assert verdict("c4", values) == (None, 0.0)


def test_code_shapes_strengthen_the_name_they_sit_under() -> None:
    assert verdict("blood_type", ("A+", "O-", "AB+"))[1] > verdict("blood_type", ("x", "y"))[1]


@pytest.mark.parametrize("name", ["long_term_disability", "total_disability", "partial_disability"])
def test_an_insurance_cover_named_for_a_disability_is_no_health_data(name: str) -> None:
    assert verdict(name, ("60% of monthly earnings", "90 days"))[0] is None


def test_without_the_ner_extra_free_text_holds_no_special_category() -> None:
    texts = [
        "He was diagnosed with type 2 diabetes in 2019.",
        "She is a member of the Labour Party.",
    ]

    assert [f.entity for text in texts for f in SCANNER.scan(text)] == []
