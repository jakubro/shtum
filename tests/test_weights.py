"""Evidence is weighed by fitted weights, one per kind per entity; each verdict shows its sum."""

from __future__ import annotations

import pytest

from shtum import Field, Scanner, Signal, Taxonomy
from shtum.classify import KINDS, Calibration, Weights, evidence, fuse


@pytest.fixture
def uncalibrated(monkeypatch: pytest.MonkeyPatch) -> Scanner:
    """A scanner reporting each candidate's fused score as it is, before calibration."""

    monkeypatch.setattr(Calibration, "shipped", classmethod(lambda cls: Calibration()))

    return Scanner()


def test_a_named_field_of_emails_shows_its_name_and_values_summing_to_its_score(
    uncalibrated: Scanner,
) -> None:
    values = ("ana.ruiz@example.com", "li.wei@example.org", "sam.berg@example.net")
    (verdict,) = uncalibrated.classify([Field(("crm", "customer_email"), values)])
    pieces = {(s.detector, s.detail): s.contribution for s in verdict.support}

    assert verdict.entity == "email_address"
    assert set(pieces) == {("formats", None), ("names:en", "email token")}
    assert all(contribution > 0 for contribution in pieces.values())
    assert sum(pieces.values()) == pytest.approx(verdict.score)


def test_a_bare_name_beside_contact_fields_shows_each_piece_of_its_evidence(
    uncalibrated: Scanner,
) -> None:
    people = ("Ana Ruiz", "Li Wei", "Sam Berg", "Mia Holm")
    fields = [
        Field(("crm", "people", "name"), people),
        Field(("crm", "people", "email"), ("ana@example.com",)),
        Field(("crm", "people", "phone"), ("+44 20 7946 0958",)),
    ]
    (verdict, *_) = uncalibrated.classify(fields)
    details = {s.detail for s in verdict.support}

    assert verdict.entity == "person_name"
    assert {"name token", "sibling: email_address", "sibling: phone_number"} <= details
    assert sum(s.contribution for s in verdict.support) == pytest.approx(verdict.score)


def test_a_lowering_takes_its_weight_times_its_size_from_the_candidate() -> None:
    signals = [
        Signal("person_name", 0.9, "names:xx", "name token"),
        Signal("person_name", -0.5, "names:xx", "name token after company"),
    ]
    weights = Weights(pooled=dict.fromkeys(KINDS, 1.0) | {"lowers": -0.2})
    verdict = fuse(Field(("t", "c")), signals, {}, Taxonomy(), {}, Calibration(), weights=weights)

    assert (verdict.entity, verdict.score) == ("person_name", pytest.approx(0.8))
    assert [(s.detail, s.contribution) for s in verdict.support] == [
        ("name token", pytest.approx(0.9)),
        ("name token after company", pytest.approx(-0.1)),
    ]


def test_an_entity_without_weights_of_its_own_takes_its_group_s_then_the_pooled() -> None:
    taxonomy = Taxonomy()
    own = dict.fromkeys(KINDS, 0.5) | {"lowers": -0.5}
    group = dict.fromkeys(KINDS, 0.25) | {"lowers": -0.25}
    weights = Weights(entities={"email_address": own}, groups={"personal": group})

    assert weights.of("email_address", taxonomy) == own
    assert weights.of("phone_number", taxonomy) == group
    assert weights.of("api_key", taxonomy) == Weights().pooled


@pytest.mark.parametrize(
    "weighs",
    [
        {"name": 1.0},
        dict.fromkeys(KINDS, 1.0),
        dict.fromkeys(KINDS, -1.0),
        dict.fromkeys(KINDS, float("nan")) | {"lowers": -1.0},
    ],
)
def test_weights_of_the_wrong_kinds_or_signs_are_refused(weighs: dict[str, float]) -> None:
    with pytest.raises(ValueError, match="'all'"):
        Weights(pooled=weighs)


def test_the_amounts_the_fit_reads_weigh_up_to_the_fused_score(uncalibrated: Scanner) -> None:
    values = ("ana.ruiz@example.com", "li.wei@example.org", "not given")
    field = Field(("crm", "people", "email"), values)
    signals = [
        Signal("email_address", 0.9, "names:en", "email token"),
        Signal("email_address", 0.2, "names:en", "sibling: phone_number"),
    ]
    findings = {value: uncalibrated.scan(value) for value in values}
    taxonomy = Taxonomy()
    weights = Weights.shipped()
    verdict = fuse(field, signals, findings, taxonomy, {}, Calibration(), weights=weights)
    amounts = evidence(field, signals, findings, taxonomy)[verdict.entity or ""]
    weighs = weights.of(verdict.entity or "", taxonomy)

    assert verdict.entity == "email_address"
    assert sum(weighs[kind] * amounts[kind] for kind in KINDS) == pytest.approx(
        verdict.score,
        abs=1e-3,
    )
