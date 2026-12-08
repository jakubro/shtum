"""A scanner runs each value detector once per distinct text and resolves overlapping findings."""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import pairwise
from typing import cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from shtum import Finding, Scanner, Taxonomy, ValueDetector


EMAIL = "ada@example.org"
RESERVED = "reserved domain"

HAND_COUNTED_CHAIN = {
    "person_name": 1,
    "email_address": 2,
    "phone_number": 2,
    "postal_address": 2,
    "compensation": 2,
    "iban": 2,
    "us_ssn": 3,
}


@dataclass
class Needle:
    """Finds every occurrence of `needle` as `entity`, and keeps every text it was given."""

    name: str
    entity: str
    needle: str
    score: float = 0.5
    seen: list[str] = field(default_factory=list)
    calls: int = 0

    @property
    def entities(self) -> frozenset[str]:
        """The one entity this detector reports."""

        return frozenset({self.entity})

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Report each occurrence of the needle in each text."""

        self.seen.extend(texts)
        self.calls += 1

        return [
            [
                Finding(self.entity, match.start(), match.end(), self.score, self.name)
                for match in re.finditer(re.escape(self.needle), text)
            ]
            for text in texts
        ]


@dataclass
class Fixed:
    """Reports the same findings in every text, as a misbehaving or overlapping detector would."""

    name: str
    findings: tuple[Finding, ...]
    declared: frozenset[str] | None = None
    results: int | None = None

    @property
    def entities(self) -> frozenset[str]:
        """What the detector declares: its findings' entities unless told otherwise."""

        return self.declared or frozenset(f.entity for f in self.findings)

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Report the fixed findings once per text, or a wrong number of lists when told to."""

        count = len(texts) if self.results is None else self.results

        return [list(self.findings) for _ in range(count)]


@dataclass
class Returning:
    """Returns `result` from `detect` whatever the input, as a detector with a wrong shape would."""

    name: str
    result: object
    entities: frozenset[str] = frozenset({"email_address"})

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Return the given result."""

        return cast("list[list[Finding]]", self.result)


class Failing:
    """Raises from `detect`, as a detector with a bug would."""

    name = "faulty"
    entities = frozenset({"email_address"})

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Fail."""

        raise ZeroDivisionError("division by zero inside the detector")


def overlapping(*findings: Finding) -> Scanner:
    """A scanner running one fixed detector per finding, each named after its finding's detector."""

    return Scanner([Fixed(f.detector, (f,)) for f in findings])


class TestPositions:
    def test_offsets_count_code_points_past_accents_combining_marks_and_emoji(self) -> None:
        text = f"Zo{chr(0xEB)} {chr(0x1F52D)} cafe{chr(0x301)}: write to {EMAIL} today"
        findings = Scanner([Needle("needle", "email_address", EMAIL)]).scan(text)

        assert [(f.start, f.end) for f in findings] == [(22, 37)]
        assert [text[f.start : f.end] for f in findings] == [EMAIL]


class TestOneListPerValue:
    def test_each_value_gets_its_own_findings_in_input_order(self) -> None:
        values = ["no address here", EMAIL, "", f"cc {EMAIL}"]

        assert Scanner([Needle("needle", "email_address", EMAIL)]).scan_values(values) == [
            [],
            [Finding("email_address", 0, 15, 0.5, "needle", special_use=RESERVED)],
            [],
            [Finding("email_address", 3, 18, 0.5, "needle", special_use=RESERVED)],
        ]

    @pytest.mark.parametrize("values", [[], [None, None]], ids=["empty", "only-none"])
    def test_nothing_to_scan_never_reaches_a_detector(self, values: list[object]) -> None:
        needle = Needle("needle", "email_address", EMAIL)

        assert Scanner([needle]).scan_values(values) == [[] for _ in values]
        assert needle.calls == 0


class TestDuplicatesOnce:
    def test_each_distinct_text_reaches_each_detector_once(self) -> None:
        needle = Needle("needle", "email_address", EMAIL)
        values = [EMAIL, "n/a", EMAIL, 7, "n/a", "7", EMAIL] * 20

        results = Scanner([needle]).scan_values(values)

        assert needle.seen == [EMAIL, "n/a", "7"]
        assert len(results) == 140
        assert results[:7] == [
            [Finding("email_address", 0, 15, 0.5, "needle", special_use=RESERVED)],
            [],
            [Finding("email_address", 0, 15, 0.5, "needle", special_use=RESERVED)],
            [],
            [],
            [],
            [Finding("email_address", 0, 15, 0.5, "needle", special_use=RESERVED)],
        ]
        assert results[7:] == results[:7] * 19

    def test_repeated_values_get_lists_of_their_own(self) -> None:
        first, second = Scanner([Needle("needle", "email_address", EMAIL)]).scan_values(
            [EMAIL, EMAIL],
        )
        first.clear()

        assert second == [Finding("email_address", 0, 15, 0.5, "needle", special_use=RESERVED)]


class TestBareStringRefused:
    @pytest.mark.parametrize(
        "value",
        ["Ada Abara", b"Ada Abara", bytearray(b"Ada"), memoryview(b"Ada")],
    )
    def test_a_string_is_one_value_and_belongs_to_scan(self, value: Sequence[object]) -> None:
        with pytest.raises(TypeError) as error:
            Scanner([]).scan_values(value)

        assert "scan()" in str(error.value)


class TestNonTextValues:
    def test_none_holds_nothing_and_other_scalars_are_scanned_as_their_text(self) -> None:
        needle = Needle("needle", "email_address", EMAIL)
        values = [None, 42, Decimal("4111.50"), dt.date(2026, 10, 23), True, f"to {EMAIL}"]

        results = Scanner([needle]).scan_values(values)

        assert needle.seen == ["42", "4111.50", "2026-10-23", "True", f"to {EMAIL}"]
        assert results == [
            [],
            [],
            [],
            [],
            [],
            [Finding("email_address", 3, 18, 0.5, "needle", special_use=RESERVED)],
        ]

    def test_bytes_are_decoded_as_utf8_and_offsets_count_the_decoded_code_points(self) -> None:
        needle = Needle("needle", "email_address", EMAIL)
        values = [EMAIL.encode(), b"\xff" + EMAIL.encode(), memoryview(b"n/a"), bytearray(b"n/a")]

        results = Scanner([needle]).scan_values(values)

        assert needle.seen == [EMAIL, chr(0xFFFD) + EMAIL, "n/a"]
        assert [[(f.start, f.end) for f in r] for r in results] == [[(0, 15)], [(1, 16)], [], []]


class TestOverlap:
    @given(
        st.lists(
            st.tuples(
                st.sampled_from(sorted(HAND_COUNTED_CHAIN)),
                st.integers(0, 15),
                st.integers(1, 6),
                st.sampled_from([0.3, 0.6, 0.9]),
            ),
            max_size=6,
        ),
    )
    def test_every_code_point_keeps_the_deepest_entity_covering_it(
        self,
        drawn: list[tuple[str, int, int, float]],
    ) -> None:
        reported = [
            Finding(entity, start, start + width, score, f"d{index}")
            for index, (entity, start, width, score) in enumerate(drawn)
        ]

        merged = overlapping(*reported).scan("x" * 21)

        assert all(a.end <= b.start for a, b in pairwise(merged))

        for position in range(21):
            covering = [f for f in reported if f.start <= position < f.end]
            owners = [f for f in merged if f.start <= position < f.end]

            assert len(owners) == (1 if covering else 0)

            if covering:
                assert HAND_COUNTED_CHAIN[owners[0].entity] == max(
                    HAND_COUNTED_CHAIN[f.entity] for f in covering
                )


OVERLAPS = [
    pytest.param(
        [
            Finding("person_name", 0, 12, 0.9, "names"),
            Finding("email_address", 6, 20, 0.6, "emails"),
        ],
        24,
        [
            Finding("person_name", 0, 6, 0.9, "names"),
            Finding("email_address", 6, 20, 0.6, "emails"),
        ],
        id="the deeper entity keeps the shared span",
    ),
    pytest.param(
        [
            Finding("person_name", 0, 20, 0.9, "names"),
            Finding("email_address", 5, 10, 0.6, "emails"),
        ],
        24,
        [
            Finding("person_name", 0, 5, 0.9, "names"),
            Finding("email_address", 5, 10, 0.6, "emails"),
            Finding("person_name", 10, 20, 0.9, "names"),
        ],
        id="a finding split by a deeper one keeps both ends",
    ),
    pytest.param(
        [
            Finding("bank_account_number", 0, 30, 0.9, "accounts"),
            Finding("iban", 4, 26, 0.8, "ibans"),
        ],
        30,
        [
            Finding("bank_account_number", 0, 4, 0.9, "accounts"),
            Finding("iban", 4, 26, 0.8, "ibans"),
            Finding("bank_account_number", 26, 30, 0.9, "accounts"),
        ],
        id="a descendant entity outranks its ancestor",
    ),
    pytest.param(
        [
            Finding("email_address", 0, 10, 0.6, "emails"),
            Finding("phone_number", 5, 15, 0.8, "phones"),
        ],
        16,
        [
            Finding("email_address", 0, 5, 0.6, "emails"),
            Finding("phone_number", 5, 15, 0.8, "phones"),
        ],
        id="at equal depth the higher score keeps the shared span",
    ),
    pytest.param(
        [
            Finding("postal_address", 0, 10, 0.3, "addresses"),
            Finding("email_address", 5, 15, 0.9, "emails"),
            Finding("us_ssn", 12, 20, 0.2, "ssns"),
        ],
        20,
        [
            Finding("postal_address", 0, 5, 0.3, "addresses"),
            Finding("email_address", 5, 12, 0.9, "emails"),
            Finding("us_ssn", 12, 20, 0.2, "ssns"),
        ],
        id="two parent groups rank by the longer chain, not the count",
    ),
    pytest.param(
        [
            Finding("email_address", 0, 10, 0.5, "first"),
            Finding("email_address", 8, 20, 0.9, "second"),
            Finding("phone_number", 0, 5, 0.8, "phones"),
        ],
        20,
        [
            Finding("phone_number", 0, 5, 0.8, "phones"),
            Finding("email_address", 5, 20, 0.9, "second"),
        ],
        id="a joined finding wins only where its own score does",
    ),
    pytest.param(
        [
            Finding("phone_number", 0, 10, 0.5, "a-phones"),
            Finding("email_address", 5, 15, 0.5, "z-emails"),
        ],
        15,
        [
            Finding("phone_number", 0, 5, 0.5, "a-phones"),
            Finding("email_address", 5, 15, 0.5, "z-emails"),
        ],
        id="equal chains and scores go to the lower entity id",
    ),
    pytest.param(
        [
            Finding("email_address", 0, 10, 0.5, "zeta"),
            Finding("email_address", 5, 15, 0.5, "alpha"),
        ],
        15,
        [Finding("email_address", 0, 15, 0.5, "alpha")],
        id="a joined finding at equal scores is credited to the lower detector name",
    ),
    pytest.param(
        [
            Finding("email_address", 0, 10, 0.5, "first"),
            Finding("email_address", 5, 15, 0.8, "second"),
            Finding("email_address", 14, 18, 0.3, "third"),
        ],
        20,
        [Finding("email_address", 0, 18, 0.8, "second")],
        id="overlapping findings of one entity join under the higher score",
    ),
    pytest.param(
        [
            Finding("email_address", 0, 5, 0.5, "first"),
            Finding("email_address", 5, 9, 0.5, "second"),
        ],
        9,
        [
            Finding("email_address", 0, 5, 0.5, "first"),
            Finding("email_address", 5, 9, 0.5, "second"),
        ],
        id="touching findings of one entity stay apart",
    ),
]
REFUSALS = [
    pytest.param(
        lambda: Scanner([cast("ValueDetector", object())]),
        TypeError,
        "not a detector",
        id="no detector",
    ),
    pytest.param(
        lambda: Scanner(
            [Needle("needle", "email_address", EMAIL), Needle("needle", "iban", "DE")],
        ),
        ValueError,
        "needle",
        id="two detectors with one name",
    ),
    pytest.param(
        lambda: Scanner([Fixed("loyalty", (Finding("loyalty_number", 0, 2, 0.5, "loyalty"),))]),
        ValueError,
        "loyalty",
        id="an entity the taxonomy lacks",
    ),
    pytest.param(
        lambda: Scanner([Fixed("short", (), results=1)]).scan_values(["a", "b"]),
        ValueError,
        "short",
        id="a wrong number of results",
    ),
    pytest.param(
        lambda: Scanner([Returning("odd", None)]).scan(EMAIL),
        TypeError,
        "odd",
        id="a result that is not a list",
    ),
    pytest.param(
        lambda: Scanner([Returning("odd", (lists for lists in [[]]))]).scan(EMAIL),
        TypeError,
        "odd",
        id="a generator of lists",
    ),
    pytest.param(
        lambda: Scanner([Returning("odd", [(f for f in [])])]).scan(EMAIL),
        TypeError,
        "odd",
        id="a generator of findings",
    ),
    pytest.param(
        lambda: Scanner([Returning("odd", [["ada"]])]).scan(EMAIL),
        TypeError,
        "odd",
        id="a finding that is not a Finding",
    ),
    *(
        pytest.param(
            lambda start=start, end=end: Scanner(
                [Fixed("wide", (Finding("email_address", start, end, 0.5, "wide"),))],
            ).scan("abcdefgh"),
            ValueError,
            "wide",
            id=f"span {start}-{end}",
        )
        for start, end in [(-1, 2), (3, 3), (4, 2), (2, 9)]
    ),
    *(
        pytest.param(
            lambda score=score: Scanner(
                [Fixed("loud", (Finding("email_address", 0, 2, score, "loud"),))],
            ).scan("abcd"),
            ValueError,
            "loud",
            id=f"score {score}",
        )
        for score in (float("nan"), 1.5, -0.1)
    ),
    pytest.param(
        lambda: Scanner(
            [
                Fixed(
                    "sly",
                    (Finding("iban", 0, 2, 0.5, "sly"),),
                    declared=frozenset({"email_address"}),
                ),
            ],
        ).scan("abcd"),
        ValueError,
        "sly",
        id="an entity the detector did not declare",
    ),
]


@pytest.mark.parametrize(("reported", "length", "expected"), OVERLAPS)
def test_overlapping_findings_are_ranked_by_depth_then_score_then_names_and_joined_by_entity(
    reported: list[Finding],
    length: int,
    expected: list[Finding],
) -> None:
    assert overlapping(*reported).scan("x" * length) == expected


@pytest.mark.parametrize(("run", "error", "subject"), REFUSALS)
def test_a_detector_breaking_its_contract_is_refused_naming_it(
    run: Callable[[], object],
    error: type[Exception],
    subject: str,
) -> None:
    with pytest.raises(error, match=subject):
        run()


class TestUnexplainedSecret:
    def test_a_secret_overlapping_another_entity_is_dropped_whole(self) -> None:
        scanner = overlapping(
            Finding("secret", 0, 20, 0.4, "random"),
            Finding("api_key", 4, 20, 0.9, "keys"),
        )

        assert scanner.scan("x" * 24) == [Finding("api_key", 4, 20, 0.9, "keys")]

    def test_a_secret_nothing_else_covers_is_kept(self) -> None:
        scanner = overlapping(
            Finding("secret", 0, 10, 0.4, "random"),
            Finding("api_key", 12, 20, 0.9, "keys"),
        )

        assert scanner.scan("x" * 24) == [
            Finding("secret", 0, 10, 0.4, "random"),
            Finding("api_key", 12, 20, 0.9, "keys"),
        ]

    def test_a_secret_touching_another_finding_is_kept(self) -> None:
        scanner = overlapping(
            Finding("secret", 0, 10, 0.4, "random"),
            Finding("email_address", 10, 20, 0.8, "emails"),
        )

        assert [f.entity for f in scanner.scan("x" * 24)] == ["secret", "email_address"]


class TestPlugIn:
    def test_a_callers_detector_reports_beside_the_ones_already_held(self) -> None:
        mine = Fixed("loyalty", (Finding("loyalty_number", 0, 8, 0.7, "loyalty"),))
        taxonomy = Taxonomy().extend("loyalty_number", ["personal"])
        held = [*Scanner().detectors, Needle("needle", "email_address", EMAIL)]

        findings = Scanner([*held, mine], taxonomy=taxonomy).scan(f"LY-55021 {EMAIL}")

        assert findings == [
            Finding("loyalty_number", 0, 8, 0.7, "loyalty"),
            Finding("email_address", 9, 24, 0.8, "formats", special_use=RESERVED),
        ]


class TestDefaults:
    def test_a_list_of_detectors_replaces_the_built_in_set(self) -> None:
        needle = Needle("needle", "email_address", EMAIL)

        assert Scanner([needle]).detectors == (needle,)


class TestDetectorFails:
    def test_the_error_propagates_naming_the_detector(self) -> None:
        with pytest.raises(ZeroDivisionError, match="inside the detector") as error:
            Scanner([Failing()]).scan_values([EMAIL])

        (note,) = error.value.__notes__

        assert "'faulty'" in note


class TestDetectorContract:
    @pytest.mark.parametrize("score", [0.0, 1.0])
    def test_a_score_at_either_end_of_the_range_is_kept(self, score: float) -> None:
        detector = Fixed("edge", (Finding("email_address", 0, 2, score, "edge"),))

        assert Scanner([detector]).scan("abcd") == [Finding("email_address", 0, 2, score, "edge")]
