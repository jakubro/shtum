"""A field gets one verdict from its name, values and neighbours, and the verdict names no value.

Every value is invented; keys and tokens are assembled at test time.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import random
import string
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import cast

import pytest

from shtum import Field, FieldVerdict, Finding, Leak, Scanner, Signal, Support, Taxonomy
from shtum.classify import Calibration
from tests.eval._bench import checksummed


ALNUM = string.ascii_letters + string.digits
SSNS = ("536-90-4417", "536-91-4418", "536-92-4419")
NINOS = ("QQ 12 34 56 A", "QQ 23 45 67 B", "QQ 34 56 78 C")


def classify(*fields: Field) -> list[FieldVerdict]:
    """The default scanner's verdicts."""

    return Scanner().classify(list(fields))


def top(verdict: FieldVerdict) -> str | None:
    """The verdict's entity, or the first alternate of a field left without one."""

    return verdict.entity or (verdict.alternates[0][0] if verdict.alternates else None)


def score_of(verdict: FieldVerdict, entity: str) -> float:
    """The score the verdict gives `entity`, as its verdict or among its alternates; 0 if neither."""

    if verdict.entity == entity:
        return verdict.score

    return dict(verdict.alternates).get(entity, 0.0)


def pieces(support: Sequence[Support]) -> tuple[Support, ...]:
    """Each piece of a verdict's support as it reads with its contribution left out."""

    return tuple(dataclasses.replace(piece, contribution=0.0) for piece in support)


def emails(count: int) -> tuple[str, ...]:
    """`count` distinct invented addresses under a reserved domain."""

    return tuple(f"member{index}@example.org" for index in range(count))


def cards(count: int) -> tuple[str, ...]:
    """`count` distinct card numbers on a test-card prefix, each closed by its Luhn digit."""

    numbers = []

    for index in range(count):
        body = f"411111111111{index:03d}"
        total = sum(
            sum(divmod(int(digit) * 2, 10)) if position % 2 == 0 else int(digit)
            for position, digit in enumerate(reversed(body))
        )
        numbers.append(f"{body}{-total % 10}")

    return tuple(numbers)


def ibans(count: int) -> tuple[str, ...]:
    """`count` distinct British IBANs on an invented account range, each with its check digits."""

    numbers = []

    for index in range(count):
        account = f"WEST1234569876{index:04d}"
        digits = "".join(str(int(char, 36)) for char in f"{account}GB00")
        numbers.append(f"GB{98 - int(digits) % 97:02d}{account}")

    return tuple(numbers)


def phones(count: int) -> tuple[str, ...]:
    """`count` distinct numbers in the reserved 555-01 range."""

    return tuple(f"+1 202 555 01{index:02d}" for index in range(count))


def addresses(count: int) -> tuple[str, ...]:
    """`count` distinct private IPv4 addresses."""

    return tuple(f"10.0.0.{index}" for index in range(count))


def national_ids(values: tuple[str, ...]) -> FieldVerdict:
    """The verdict on `values` from a detector knowing SSN- and NINO-shaped values alone."""

    taxonomy = Taxonomy().extend("uk_nino", ["national_id_number"])
    table = tuple((v, "uk_nino" if v.startswith("QQ") else "us_ssn") for v in values)
    (verdict,) = Scanner([Lookup("ids", table)], taxonomy=taxonomy).classify(
        [Field(("hr", "staff", "ref"), values)],
    )

    return verdict


def github_token(seed: int) -> str:
    """A GitHub personal access token whose checksum holds, built from parts."""

    return checksummed("gh" + "p_", "".join(random.Random(seed).choices(ALNUM, k=30)))


@dataclass(frozen=True)
class Lookup:
    """Reports the entity a table assigns to a whole value, as a caller's detector might."""

    name: str
    table: tuple[tuple[str, str], ...]
    score: float = 0.8

    @property
    def entities(self) -> frozenset[str]:
        """Every entity the table assigns."""

        return frozenset(entity for _, entity in self.table)

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """One finding over each text the table holds."""

        known = dict(self.table)

        return [
            [Finding(known[text], 0, len(text), self.score, self.name)] if text in known else []
            for text in texts
        ]


@dataclass(frozen=True)
class Saying:
    """A field detector that returns whatever it is given, as a misbehaving one would."""

    name: str
    said: object
    entities: frozenset[str] = frozenset({"email_address"})

    def assess(self, field: Field, siblings: Sequence[Field]) -> list[Signal]:
        """Return the given signals."""

        return cast("list[Signal]", self.said)


class TestOnePerField:
    def test_every_field_gets_one_verdict_in_input_order_echoing_its_path(self) -> None:
        fields = [Field(("crm", "people", name)) for name in ("notes", "email", "first_name", "zz")]

        assert [v.path for v in classify(*fields)] == [f.path for f in fields]

    def test_no_fields_give_no_verdicts(self) -> None:
        assert Scanner().classify([]) == []


class TestNameAndValues:
    @pytest.mark.parametrize(
        ("name", "values", "entity"),
        [
            ("email", emails(10), "email_address"),
            ("credit_card_number", cards(10), "payment_card_number"),
        ],
    )
    def test_a_name_alone_scores_below_the_same_name_with_matching_values(
        self,
        name: str,
        values: tuple[str, ...],
        entity: str,
    ) -> None:
        alone, matched = classify(
            Field(("a", "members", name)),
            Field(("b", "members", name), values),
        )

        assert (alone.entity, matched.entity) == (entity, entity)
        assert alone.score < matched.score

    def test_values_alone_name_what_a_field_holds(self) -> None:
        (verdict,) = classify(Field(("crm", "people", "notes"), (*emails(8), "call back", "ok")))

        assert verdict.entity == "email_address"
        assert pieces(verdict.support) == (Support("formats", 0.8, 8, special_use=True),)

    def test_one_strong_hit_in_free_text_is_not_averaged_away(self) -> None:
        notes = tuple(f"observed the transit from site {index}" for index in range(99))
        (verdict,) = classify(Field(("ops", "log", "notes"), (*notes, f"key {github_token(1)}")))

        assert verdict.entity == "github_pat"
        assert pieces(verdict.support) == (Support("betterleaks:github-pat", 0.01, 1),)

    def test_a_lowering_name_rules_out_what_its_values_might_suggest(self) -> None:
        (verdict,) = classify(Field(("school", "terms", "academic_year_code"), ("1999", "2000")))

        assert verdict.entity is None


class TestNeighbours:
    def test_a_bare_name_beside_contact_fields_ranks_a_person_s_name_first(self) -> None:
        name, _, _ = classify(
            Field(("crm", "people", "name")),
            Field(("crm", "people", "email")),
            Field(("crm", "people", "phone")),
        )
        alone, _ = classify(Field(("crm", "people", "name")), Field(("crm", "people", "notes")))

        assert top(name) == "person_name"
        assert score_of(name, "person_name") > score_of(alone, "person_name")


class TestRollUp:
    def test_mixed_national_id_formats_give_the_parent_with_the_formats_as_alternates(
        self,
    ) -> None:
        taxonomy = Taxonomy().extend("uk_nino", ["national_id_number"])
        table = (*((ssn, "us_ssn") for ssn in SSNS), *((nino, "uk_nino") for nino in NINOS))
        scanner = Scanner([Lookup("ids", table)], taxonomy=taxonomy)
        (verdict,) = scanner.classify([Field(("hr", "staff", "ref"), (*SSNS, *NINOS))])

        assert verdict.entity == "national_id_number"
        assert [entity for entity, _ in verdict.alternates] == ["uk_nino", "us_ssn"]
        assert pieces(verdict.support) == (Support("ids", 1.0, 6),)

    def test_a_named_entity_holding_most_values_stays_above_a_top_level_group(self) -> None:
        names = next(d for d in Scanner().detectors if d.name == "names:en")
        table = (
            *((f"Z{i:04d}", "postal_code") for i in range(7)),
            *((f"G{i:04d}", "geo_coordinates") for i in range(3)),
        )
        scanner = Scanner([names, Lookup("places", table, 1.0)])
        (verdict,) = scanner.classify([Field(("crm", "stores", "zip"), tuple(v for v, _ in table))])

        assert verdict.entity == "postal_code"

    def test_a_mixed_contact_field_is_the_group_with_its_members_as_alternates(self) -> None:
        values = (*emails(6), *(f"+1 202 555 01{i:02d}" for i in range(4)))
        (verdict,) = classify(Field(("crm", "people", "contact_point"), values))

        assert verdict.entity == "contact"
        assert {entity for entity, _ in verdict.alternates} >= {"email_address", "phone_number"}


class TestGroupEvidence:
    def test_members_of_equal_strength_score_their_group_as_one_finding_on_every_value(
        self,
    ) -> None:
        split = self.verdict(
            ((value, "us_ssn") for value in SSNS),
            ((value, "uk_nino") for value in NINOS),
            scores=(0.8, 0.8),
        )
        whole = self.verdict(
            ((value, "national_id_number") for value in (*SSNS, *NINOS)),
            (),
            scores=(0.8, 0.8),
        )

        assert (split.entity, whole.entity) == ("national_id_number", "national_id_number")
        assert split.score == pytest.approx(whole.score)

    @pytest.mark.usefixtures("frozen_calibration")
    @pytest.mark.parametrize(
        ("weak", "strong"),
        [
            pytest.param(
                [(f"ID-{index}", "national_id_number") for index in range(8)],
                [(ssn, "us_ssn") for ssn in SSNS[:2]],
                id="weak findings of the group on most values",
            ),
            pytest.param(
                [(f"QQ {index:02d} 34 56 A", "uk_nino") for index in range(7)],
                [(ssn, "us_ssn") for ssn in SSNS],
                id="weak members on most values",
            ),
        ],
    )
    def test_weak_evidence_on_most_values_pulls_their_group_down(
        self,
        weak: list[tuple[str, str]],
        strong: list[tuple[str, str]],
    ) -> None:
        verdict = self.verdict(weak, strong)

        assert abs(score_of(verdict, "national_id_number") - 0.3) < abs(
            score_of(verdict, "national_id_number") - 1.0,
        )

    @pytest.mark.parametrize(
        ("weak", "strong", "entity"),
        [
            pytest.param(
                [(f"536-8{index}-4417", "us_ssn") for index in range(8)],
                [(ssn, "us_ssn") for ssn in SSNS[:2]],
                "us_ssn",
                id="one entity at two strengths",
            ),
            pytest.param(
                [(f"cred-{index}", "api_key") for index in range(7)],
                [(f"key-{index}", "private_key") for index in range(3)],
                "private_key",
                id="one strong key among weak credentials",
            ),
        ],
    )
    def test_the_strongest_evidence_sets_the_score_whatever_weaker_evidence_surrounds_it(
        self,
        weak: list[tuple[str, str]],
        strong: list[tuple[str, str]],
        entity: str,
    ) -> None:
        mixed = self.verdict(weak, strong)
        alone = self.verdict([], [(value, entity) for value, _ in [*weak, *strong]])

        assert (mixed.entity, mixed.score) == (entity, alone.score)

    @staticmethod
    def verdict(
        weak: Iterable[tuple[str, str]],
        strong: Iterable[tuple[str, str]],
        *,
        scores: tuple[float, float] = (0.3, 1.0),
    ) -> FieldVerdict:
        """The verdict on the values two caller detectors report, at the two `scores`."""

        weak, strong = tuple(weak), tuple(strong)
        taxonomy = Taxonomy().extend("uk_nino", ["national_id_number"])
        detectors = [Lookup("weak", weak, scores[0]), Lookup("strong", strong, scores[1])]
        values = tuple(value for value, _ in (*weak, *strong))
        (verdict,) = Scanner(detectors, taxonomy=taxonomy).classify(
            [Field(("hr", "staff", "ref"), values)],
        )

        return verdict


class TestAlternates:
    def test_evidence_pointing_two_ways_keeps_the_top_and_lists_the_rest_highest_first(
        self,
    ) -> None:
        (verdict,) = classify(Field(("crm", "people", "phone"), emails(6)))
        scores = [score for _, score in verdict.alternates]

        assert verdict.entity == "phone_number"
        assert verdict.alternates[0][0] == "email_address"
        assert scores == sorted(scores, reverse=True)
        assert verdict.score > scores[0]

    def test_of_candidates_scoring_the_same_the_one_its_values_back_ranks_first(
        self,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        flat = Calibration(pooled=((0.0, 1.0),))
        monkeypatch.setattr(Calibration, "shipped", classmethod(lambda cls: flat))
        (verdict,) = classify(Field(("billing", "payers", "iban"), cards(6)))

        assert (verdict.entity, verdict.score) == ("payment_card_number", 1.0)
        assert verdict.alternates[0] == ("iban", 1.0)

    def test_a_field_without_a_verdict_still_lists_its_weak_evidence(self) -> None:
        (verdict,) = classify(Field(("crm", "people", "name")))

        assert verdict.entity is None
        assert [entity for entity, _ in verdict.alternates] == ["person_name"]
        assert 0 < verdict.alternates[0][1] < 0.5

    def test_a_hex_checksum_column_is_not_reported(self) -> None:
        digests = tuple(hashlib.sha256(str(index).encode()).hexdigest() for index in range(5))
        (verdict,) = classify(Field(("booking", "orders", "checksum"), digests, "char(64)"))

        assert verdict.entity is None
        assert all(score < 0.5 for _, score in verdict.alternates)


class TestExplainedAndPrivate:
    def test_support_names_each_detector_its_share_and_distinct_count(self) -> None:
        values = (*emails(3), *emails(3), "n/a")
        (verdict,) = classify(Field(("crm", "people", "email"), values))

        assert pieces(verdict.support) == (
            Support("formats", 0.75, 3, special_use=True),
            Support("names:en", None, None, detail="email token"),
        )
        assert sum(piece.contribution for piece in verdict.support) > 0

    def test_no_value_appears_anywhere_in_a_serialised_verdict(self) -> None:
        values = {
            "email": emails(4),
            "notes": ("the dome in Kelby opens at dusk", f"key {github_token(2)}"),
            "phone": ("+1 202 555 0142", "(312) 555-0199"),
            "first_name": ("Quentin", "Ximena"),
            "card": ("4111 1111 1111 1111",),
        }
        verdicts = classify(*(Field(("crm", "people", k), v) for k, v in values.items()))
        dumped = json.dumps([dataclasses.asdict(v) for v in verdicts]) + repr(verdicts)

        assert verdicts[1].entity == "github_pat"
        assert not [text for texts in values.values() for text in texts if text in dumped]

    def test_the_same_input_gives_the_same_verdicts(self) -> None:
        fields = [
            Field(("crm", "people", "notes"), (*emails(5), f"key {github_token(3)}")),
            Field(("crm", "people", "name")),
            Field(("crm", "people", "email")),
        ]

        assert Scanner().classify(fields) == Scanner().classify(list(fields))


class TestContract:
    @pytest.mark.parametrize(
        ("said", "error", "subject"),
        [
            (None, TypeError, "NoneType"),
            (["email"], TypeError, "'email'"),
            ([Signal("email_address", 1.5, "say", "")], ValueError, "1.5"),
            ([Signal("email_address", float("nan"), "say", "")], ValueError, "nan"),
            ([Signal("phone_number", 0.5, "say", "")], ValueError, "'phone_number'"),
        ],
    )
    def test_a_field_detector_breaking_its_contract_is_named(
        self,
        said: object,
        error: type[Exception],
        subject: str,
    ) -> None:
        with pytest.raises(error) as raised:
            Scanner([Saying("say", said)]).classify([Field(("a", "email"))])

        assert "'say'" in str(raised.value)
        assert subject in str(raised.value)

    def test_a_raising_field_detector_is_named(self) -> None:
        class Broken:
            name = "broken"
            entities = frozenset({"email_address"})

            def assess(self, field: Field, siblings: Sequence[Field]) -> list[Signal]:
                raise ZeroDivisionError("division by zero inside the detector")

        with pytest.raises(ZeroDivisionError) as raised:
            Scanner([Broken()]).classify([Field(("a", "email"))])

        (note,) = raised.value.__notes__

        assert "'broken'" in note


class TestLeaks:
    NOTES = tuple(f"called back about order {n} and the delivery window" for n in range(40))

    def test_a_field_without_an_entity_lists_a_few_values_entity_with_its_best_score(self) -> None:
        values = (*self.NOTES[:38], "gave ssn alpha", "gave ssn beta")
        table = (("gave ssn alpha", "us_ssn"), ("gave ssn beta", "us_ssn"))
        scanner = Scanner([Lookup("low", table[:1], 0.6), Lookup("high", table[1:], 0.9)])
        (verdict,) = scanner.classify([Field(("crm", "orders", "notes"), values)])

        assert verdict.entity is None
        assert verdict.leaks == (Leak("us_ssn", 2, 0.9),)

    def test_a_leak_scores_its_best_value_that_is_not_special_use(self) -> None:
        values = (*self.NOTES[:38], "127.0.0.1", "8.8.8.8")
        scanner = Scanner(
            [
                Lookup("high", (("127.0.0.1", "ip_address"),), 0.9),
                Lookup("low", (("8.8.8.8", "ip_address"),), 0.3),
            ],
        )
        (verdict,) = scanner.classify([Field(("ops", "log", "notes"), values)])

        assert verdict.leaks == (Leak("ip_address", 2, 0.3, special_use=False),)

    def test_an_entity_beside_the_verdict_is_listed_whatever_its_share(self) -> None:
        values = (*emails(20), "ssn 536-90-4417")
        (verdict,) = classify(Field(("crm", "people", "email"), values))

        assert verdict.entity == "email_address"
        assert [(leak.entity, leak.distinct) for leak in verdict.leaks] == [("us_ssn", 1)]

    def test_the_verdict_s_entity_and_those_under_it_are_not_listed(self) -> None:
        values = (*emails(6), *(f"+1 202 555 01{i:02d}" for i in range(4)))
        (contact,) = classify(Field(("crm", "people", "contact_point"), values))
        (email,) = classify(Field(("crm", "people", "email"), emails(10)))

        assert contact.entity == "contact"
        assert contact.leaks == ()
        assert email.leaks == ()

    def test_a_field_s_type_rules_out_what_it_cannot_hold(self) -> None:
        scanner = Scanner([Lookup("look", (("17", "email_address"),))])
        (verdict,) = scanner.classify([Field(("t", "count"), (17, 18, 19), "int")])

        assert verdict.leaks == ()

    def test_no_value_appears_in_a_verdict_listing_a_leak(self) -> None:
        values = (*self.NOTES, "customer gave ssn 536-90-4417 over the phone")
        (verdict,) = classify(Field(("crm", "orders", "notes"), values))

        assert verdict.leaks
        assert "536" not in repr(verdict)


def contact_fields(table: str) -> list[Field]:
    """A bare `name` beside an email and a phone field in `table`."""

    return [
        Field(("crm", table, "name")),
        Field(("crm", table, "email")),
        Field(("crm", table, "phone")),
    ]


NO_PERSON = [
    pytest.param(
        [
            Field(("shop", "listings", "name")),
            Field(("shop", "listings", "sku")),
            Field(("shop", "listings", "price")),
        ],
        id="beside product fields",
    ),
    pytest.param(
        [
            Field(("crm", "people", "name")),
            Field(("crm", "other", "email")),
            Field(("crm", "other", "phone")),
        ],
        id="neighbours under another parent",
    ),
    *(
        pytest.param(contact_fields(table), id=f"in the {table} table")
        for table in ("businesses", "agencies", "employers")
    ),
]
GATING = [
    pytest.param(
        Field(("crm", "people", "opted_in_email"), type_hint="BOOLEAN"),
        None,
        id="a boolean hint holds no contact",
    ),
    pytest.param(
        Field(("crm", "people", "email"), (True, False, True)),
        None,
        id="boolean values hold no contact",
    ),
    *(
        pytest.param(
            Field(("crm", "people", "opted_in_email"), values),
            None,
            id=f"boolean text {values!r}",
        )
        for values in (
            ("true", "false"),
            ("Yes", "No"),
            ("Y", "N"),
            ("Y", "N", "Yes", "No"),
            ("true", "false", "T", "F"),
            ("y", "N", "Yes"),
            ("true", "false", " "),
            ("yes",),
            ("N",),
            (True, "Y"),
        )
    ),
    *(
        pytest.param(
            Field(("crm", "people", "gender"), values),
            "gender",
            id=f"half a boolean pair {values!r}",
        )
        for values in (("F",), ("F", "N"), ("NO",))
    ),
    pytest.param(
        Field(("crm", "people", "email"), ("true", "ask later")),
        "email_address",
        id="text that is not all boolean",
    ),
    pytest.param(
        Field(("crm", "people", "email_count"), (3, 7, 12), "int"),
        None,
        id="an integer count named for email",
    ),
    pytest.param(
        Field(("crm", "people", "email"), (1, 2, 3), "bigint"),
        None,
        id="an integer field named email",
    ),
    *(
        pytest.param(
            Field(("crm", "people", "phone"), (12025550142, 13125550199), hint),
            "phone_number",
            id=f"integer phone numbers as {hint}",
        )
        for hint in ("int", "NUMBER(38,0)", "numeric(9)", "Int64")
    ),
    pytest.param(
        Field(("crm", "people", "email"), type_hint="numeric(10,2)"),
        None,
        id="a decimal named email",
    ),
    pytest.param(
        Field(("crm", "people", "phone"), type_hint="numeric(10,2)"),
        "phone_number",
        id="a decimal named phone",
    ),
    pytest.param(
        Field(("crm", "people", "date_of_birth"), type_hint="date"),
        "date_of_birth",
        id="a date of birth",
    ),
    pytest.param(
        Field(("crm", "people", "email_sent_at"), type_hint="timestamp with time zone"),
        None,
        id="a timestamp",
    ),
    pytest.param(
        Field(("survey", "answers", "gender_code"), (1, 2, 2, 1)),
        "gender",
        id="coded gender",
    ),
    pytest.param(
        Field(("survey", "answers", "edu_level"), (1, 2, 3, 4, 5, 6)),
        "education_level",
        id="coded education",
    ),
    *(
        pytest.param(
            Field(("survey", "answers", f"ethnic_group_{n}"), (0, 1, 1, 0)),
            "ethnicity",
            id=f"indicator {n}",
        )
        for n in range(1, 5)
    ),
    pytest.param(
        Field(("survey", "answers", "is_female"), type_hint="BOOL"),
        "gender",
        id="boolean category",
    ),
    pytest.param(
        Field(("survey", "answers", "sex"), (1, 2), "smallint"),
        "gender",
        id="type hint",
    ),
    pytest.param(
        Field(("survey", "answers", "is_active"), type_hint="BOOL"),
        None,
        id="plain boolean",
    ),
    pytest.param(
        Field(("survey", "answers", "order_count"), tuple(range(1000))),
        None,
        id="many codes",
    ),
    pytest.param(
        Field(("survey", "answers", "occupation_code"), tuple(range(21))),
        None,
        id="one code too many",
    ),
    pytest.param(
        Field(("survey", "answers", "occupation_code"), tuple(range(20))),
        "occupation",
        id="twenty codes",
    ),
    pytest.param(
        Field(("survey", "answers", "sex"), ([1], [2], bytearray(b"1")), "int"),
        "gender",
        id="unhashable values counted as codes",
    ),
    pytest.param(
        Field(("crm", "people", "email"), type_hint="citext"),
        "email_address",
        id="an unknown type name",
    ),
]
ROLL_UPS = [
    pytest.param("value", (*addresses(7), *emails(3)), "personal", False, id="ip and email"),
    pytest.param("value", (*cards(7), *ibans(3)), "financial", False, id="mostly cards"),
    pytest.param("value", (*cards(3), *ibans(7)), "financial", False, id="mostly ibans"),
    pytest.param("ip", (*phones(4), *addresses(6)), "ip_address", False, id="named ip, mostly ips"),
    pytest.param(
        "phone",
        (*phones(7), *addresses(3)),
        "phone_number",
        False,
        id="named phone, mostly phones",
    ),
    pytest.param(
        "phone",
        (*phones(3), *addresses(7)),
        "personal",
        False,
        id="named phone, mostly ips",
    ),
    pytest.param(
        "value",
        (*emails(12), *phones(7), "10.0.0.1"),
        "contact",
        False,
        id="a stray value from another branch",
    ),
    pytest.param(
        "email",
        (*emails(6), *phones(3), "10.0.0.1"),
        "email_address",
        False,
        id="a stray value beside a named entity",
    ),
    pytest.param(
        "contact_point",
        (*emails(9), "+1 202 555 0142"),
        "email_address",
        False,
        id="mostly one",
    ),
    pytest.param(
        "notes",
        (*emails(40), *addresses(11), *(f"clear sky {i}" for i in range(50))),
        "email_address",
        True,
        id="a group too weak to cover the entity",
    ),
]
NATIONAL_IDS = [
    pytest.param(
        (*(f"536-9{i}-44{i}{i}" for i in range(4)), *NINOS[:3]),
        "national_id_number",
        False,
        id="uneven mix, 4 and 3",
    ),
    pytest.param(
        (*(f"536-9{i}-44{i}{i}" for i in range(3)), *NINOS[:2]),
        "national_id_number",
        False,
        id="uneven mix, 3 and 2",
    ),
    pytest.param(
        (*(f"536-9{i}-44{i}{i}" for i in range(2)), *NINOS[:1]),
        "national_id_number",
        False,
        id="uneven mix, 2 and 1",
    ),
    pytest.param(
        (*SSNS, *NINOS, "536-93-4420", "536-94-4421", "536-95-4422"),
        "national_id_number",
        False,
        id="a stray value from another branch",
    ),
    *(
        pytest.param(
            (*(f"536-9{i}-44{i}{i}" for i in range(count)), NINOS[0]),
            "us_ssn",
            True,
            id=f"a format on {count} of {count + 1} values keeps its own entity",
        )
        for count in (4, 5)
    ),
]


@pytest.mark.parametrize("fields", NO_PERSON)
def test_a_bare_name_is_no_person_s_without_contact_fields_beside_it_in_a_person_table(
    fields: list[Field],
) -> None:
    name, *_ = classify(*fields)

    assert name.entity is None


@pytest.mark.parametrize(("field", "entity"), GATING)
def test_a_field_is_gated_by_its_type_and_its_codes_and_named_by_what_remains(
    field: Field,
    entity: str | None,
) -> None:
    (verdict,) = classify(field)

    assert verdict.entity == entity


@pytest.mark.parametrize(("name", "values", "entity", "frozen"), ROLL_UPS)
def test_a_mix_of_entities_rolls_up_by_the_majority_rule(
    name: str,
    values: tuple[str, ...],
    entity: str,
    frozen: bool,
    request: pytest.FixtureRequest,
) -> None:
    if frozen:
        request.getfixturevalue("frozen_calibration")

    (verdict,) = classify(Field(("crm", "people", name), values))

    assert verdict.entity == entity


@pytest.mark.parametrize(("values", "entity", "frozen"), NATIONAL_IDS)
def test_formats_of_one_group_roll_up_to_the_group_unless_one_holds_most_values(
    values: tuple[str, ...],
    entity: str,
    frozen: bool,
    request: pytest.FixtureRequest,
) -> None:
    if frozen:
        request.getfixturevalue("frozen_calibration")

    assert national_ids(values).entity == entity


@pytest.mark.parametrize(
    "table",
    [
        (
            *((ssn, "us_ssn") for ssn in SSNS),
            *((nino, "uk_nino") for nino in NINOS),
            ("ID-77", "national_id_number"),
        ),
        (
            *((f"ID-{i}", "national_id_number") for i in range(8)),
            *((ssn, "us_ssn") for ssn in SSNS[:2]),
        ),
    ],
    ids=["a group found beside its members", "a group found on most values"],
)
def test_a_group_found_directly_keeps_the_verdict_beside_its_members(
    table: tuple[tuple[str, str], ...],
) -> None:
    taxonomy = Taxonomy().extend("uk_nino", ["national_id_number"])
    scanner = Scanner([Lookup("ids", table)], taxonomy=taxonomy)
    (verdict,) = scanner.classify([Field(("hr", "staff", "ref"), tuple(v for v, _ in table))])

    assert verdict.entity == "national_id_number"


@pytest.mark.parametrize(
    ("fields", "error", "subject"),
    [
        pytest.param(
            Field(("crm", "people", "email")),
            TypeError,
            "Field",
            id="a lone field",
        ),
        pytest.param([Field(("a", "email")), "email"], TypeError, "item 1", id="a string item"),
        pytest.param([Field(())], ValueError, "field 0", id="an empty path"),
    ],
)
def test_input_that_is_no_list_of_fields_is_refused_naming_where(
    fields: object,
    error: type[Exception],
    subject: str,
) -> None:
    with pytest.raises(error, match=subject):
        Scanner().classify(cast("list[Field]", fields))
