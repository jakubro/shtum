"""The default taxonomy puts every entity under a top-level group, and extends without changing."""

from __future__ import annotations

import pickle
from collections.abc import Callable, Sequence
from typing import cast

import pytest

from shtum import Taxonomy


TOP_LEVEL_GROUPS = {"personal", "financial", "credential", "location"}


class TestAncestors:
    @pytest.mark.parametrize(
        ("entity", "expected"),
        [
            ("email_address", ("contact", "personal")),
            ("us_ssn", ("national_id_number", "government_id", "personal")),
            ("postal_address", ("contact", "location", "personal")),
            ("compensation", ("employment", "financial", "personal")),
            ("ethnicity", ("special_category", "personal")),
            ("ip_address", ("online_identifier", "personal")),
            ("iban", ("bank_account_number", "financial")),
            ("jwt", ("access_token", "credential")),
            ("geo_coordinates", ("location",)),
            ("given_name", ("person_name", "personal")),
            ("work_email_address", ("email_address", "contact", "personal")),
            ("allergy", ("health", "special_category", "personal")),
            ("sick_leave", ("employment", "health", "personal", "special_category")),
        ],
    )
    def test_nearest_group_first(self, entity: str, expected: tuple[str, ...]) -> None:
        assert Taxonomy().ancestors(entity) == expected

    def test_a_top_level_group_has_no_ancestors(self) -> None:
        assert [Taxonomy().ancestors(group) for group in sorted(TOP_LEVEL_GROUPS)] == [()] * 4

    def test_an_unknown_id_is_named(self) -> None:
        with pytest.raises(KeyError, match="loyalty_number"):
            Taxonomy().ancestors("loyalty_number")


class TestExtend:
    def test_a_caller_entity_joins_an_existing_group(self) -> None:
        original = Taxonomy()
        extended = original.extend("loyalty_number", ["personal"])

        assert extended.ancestors("loyalty_number") == ("personal",)

        with pytest.raises(KeyError):
            original.ancestors("loyalty_number")

    def test_a_caller_group_sits_between_an_entity_and_the_taxonomy(self) -> None:
        taxonomy = (
            Taxonomy().extend("member_data", ["personal"]).extend("member_tier", ["member_data"])
        )

        assert taxonomy.ancestors("member_tier") == ("member_data", "personal")

    def test_a_caller_entity_extended_again_gains_the_new_parents(self) -> None:
        taxonomy = (
            Taxonomy()
            .extend("loyalty_number", ["personal"])
            .extend("loyalty_number", ["financial"])
        )

        assert taxonomy.ancestors("loyalty_number") == ("personal", "financial")


REFUSALS = [
    pytest.param(
        lambda: Taxonomy().extend("email_address", ["online_identifier"]),
        ValueError,
        "email_address",
        id="built-in entity",
    ),
    pytest.param(
        lambda: Taxonomy().extend("personal", ["online_identifier"]),
        ValueError,
        "personal",
        id="built-in group",
    ),
    pytest.param(
        lambda: Taxonomy().extend("loyalty_tier", []),
        ValueError,
        "loyalty_tier",
        id="no parent as a list",
    ),
    pytest.param(
        lambda: Taxonomy().extend("loyalty_tier", ()),
        ValueError,
        "loyalty_tier",
        id="no parent as a tuple",
    ),
    pytest.param(
        lambda: Taxonomy().extend("loyalty_tier", cast("Sequence[str]", iter([]))),
        ValueError,
        "loyalty_tier",
        id="no parent as an iterator",
    ),
    pytest.param(
        lambda: Taxonomy().extend("loyalty_number", ["loyalty"]),
        ValueError,
        "loyalty",
        id="unknown parent",
    ),
    pytest.param(
        lambda: (
            Taxonomy()
            .extend("tier", ["personal"])
            .extend("level", ["tier"])
            .extend("tier", ["level"])
        ),
        ValueError,
        "tier",
        id="parent chain that loops",
    ),
    pytest.param(
        lambda: Taxonomy().extend("tier", ["tier"]),
        ValueError,
        "tier",
        id="own parent",
    ),
    pytest.param(
        lambda: Taxonomy().extend("loyalty_number", "personal"),
        TypeError,
        "personal",
        id="bare string of parents",
    ),
]


@pytest.mark.parametrize(("extend", "error", "subject"), REFUSALS)
def test_an_extension_the_taxonomy_cannot_hold_is_refused_naming_its_subject(
    extend: Callable[[], Taxonomy],
    error: type[Exception],
    subject: str,
) -> None:
    with pytest.raises(error, match=subject):
        extend()


def test_a_taxonomy_survives_pickling_with_its_caller_entities() -> None:
    extended = Taxonomy().extend("loyalty_number", ["personal"])
    copied = pickle.loads(pickle.dumps(extended))

    assert copied.ancestors("loyalty_number") == ("personal",)
    assert copied.ancestors("email_address") == ("contact", "personal")
