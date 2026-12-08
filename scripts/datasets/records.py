"""Build the labelled field records the converters write, and split fields into parts."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from typing import Any

from shtum import Field
from shtum.eval import LabelledField


Outputs = dict[str, list[Any]]
EXCLUDED = "excluded"


def field_record(
    path: Sequence[str],
    values: Iterable[object],
    entity: str | None,
    type_hint: str | None = None,
    limit: int = 200,
) -> LabelledField:
    """Return the field at `path` holding the distinct non-empty `values`, at most `limit`."""

    kept = list(dict.fromkeys(_cell(value) for value in values if value not in (None, "")))[:limit]

    return LabelledField(Field(tuple(path), tuple(kept), type_hint), entity)


def split_of(key: str, train_share: int = 7, tuned: str = "fields-train") -> str:
    """Return the part, `tuned` or the hold-out, that the sha256 of `key` assigns it to."""

    return (
        tuned
        if int(hashlib.sha256(key.encode()).hexdigest(), 16) % 10 < train_share
        else "fields-holdout"
    )


def _cell(value: object) -> object:
    return (
        json.dumps(value, sort_keys=True, ensure_ascii=False)
        if isinstance(value, dict | list)
        else value
    )
