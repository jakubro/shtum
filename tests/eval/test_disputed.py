"""The disputed set labels what each field holds, and its splits share no table, seed or disputed name."""

from __future__ import annotations

import re
from collections.abc import Sequence

from shtum.eval import LabelledField
from ._disputed import TABLES, disputed_fields


def test_the_person_name_column_beside_the_disputed_fields_is_labelled_so() -> None:
    for split in ("train", "holdout"):
        labels = {i.entity for i in disputed_fields(split) if i.field.path[-1] == "full_name"}

        assert labels == {"person_name"}


def test_the_splits_share_no_table_seed_or_disputed_field_name() -> None:
    train, holdout = disputed_fields("train"), disputed_fields("holdout")
    context = {"full_name", "joined_on", "status"}

    def names(items: Sequence[LabelledField]) -> set[str]:
        return {i.field.path[-1] for i in items} - context

    assert not set(TABLES["train"]) & set(TABLES["holdout"])
    assert not {i.field.path[0] for i in train} & {i.field.path[0] for i in holdout}
    assert not names(train) & names(holdout)


def test_a_field_holding_social_security_numbers_is_labelled_so() -> None:
    for split in ("train", "holdout"):
        ssn = [
            i
            for i in disputed_fields(split)
            if all(re.fullmatch(r"\d{3}-\d{2}-\d{4}", str(v)) for v in i.field.values)
        ]

        assert ssn
        assert {i.entity for i in ssn} == {"us_ssn"}
