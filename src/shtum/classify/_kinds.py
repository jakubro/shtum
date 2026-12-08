"""What a field's type permits: the kind its hint or values give it, and the entities it allows."""

from __future__ import annotations

import datetime as dt
import decimal
import re
import tomllib
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache
from importlib import resources

from ..taxonomy import Taxonomy
from ..types import Field


__all__ = ["entities_allowed", "permitted"]

_SCALE_RE = re.compile(r"\(\s*\d+\s*(?:,\s*(\d+)\s*)?\)")


def entities_allowed(target: Field) -> frozenset[str] | None:
    """Return the entities `target`'s type permits, or None when it permits any."""

    kind = _kind(target)
    kinds = _kinds()
    allowed = None if kind is None else kinds.allows.get(kind)

    if allowed is not None and (
        kind == "boolean" or (kind == "integer" and _codes(target) <= kinds.codes)
    ):
        return allowed | kinds.categories

    return allowed


def permitted(entity: str, allowed: frozenset[str], taxonomy: Taxonomy) -> bool:
    """Whether `entity`, or a group above it, is among the `allowed` entities."""

    return entity in allowed or not allowed.isdisjoint(taxonomy.ancestors(entity))


def _kind(target: Field) -> str | None:
    if target.type_hint is not None and (hinted := _hinted(target.type_hint)) is not None:
        return hinted

    present = [
        v for v in target.values if v is not None and not (isinstance(v, str) and not v.strip())
    ]
    kinds = {_value_kind(value) for value in present if not isinstance(value, str)}

    if texts := {value.strip().casefold() for value in present if isinstance(value, str)}:
        booleans = frozenset().union(
            *(s for family in _kinds().spellings["boolean"] for s in family),
        )
        kinds.add("boolean" if "boolean" in kinds and texts <= booleans else _spelled(texts))

    if len(kinds) == 1:
        return kinds.pop()

    return "decimal" if kinds == {"integer", "decimal"} else None


def _hinted(hint: str) -> str | None:
    name = " ".join(hint.lower().split())
    kind = _kinds().hints.get(name.split("(", 1)[0].strip())

    if kind == "decimal" and (scale := _SCALE_RE.search(name)) and (scale.group(1) or "0") == "0":
        return "integer"

    return kind


def _spelled(texts: set[str]) -> str | None:
    return next(
        (
            kind
            for kind, families in _kinds().spellings.items()
            for family in families
            if texts <= frozenset().union(*family) and any(spelling <= texts for spelling in family)
        ),
        None,
    )


def _value_kind(value: object) -> str | None:
    kinds: tuple[tuple[type | tuple[type, ...], str], ...] = (
        (bool, "boolean"),
        (int, "integer"),
        ((float, decimal.Decimal), "decimal"),
        ((dt.date, dt.time, dt.timedelta), "temporal"),
        (uuid.UUID, "uuid"),
    )

    return next((kind for types, kind in kinds if isinstance(value, types)), None)


def _codes(target: Field) -> int:
    return len({text for v in target.values if v is not None and (text := str(v).strip())})


@dataclass(frozen=True)
class _Kinds:
    hints: Mapping[str, str]
    allows: Mapping[str, frozenset[str]]
    spellings: Mapping[str, tuple[tuple[frozenset[str], ...], ...]]
    categories: frozenset[str]
    codes: int


@cache
def _kinds() -> _Kinds:
    data = tomllib.loads(
        resources.files("shtum.classify").joinpath("kinds.toml").read_text(encoding="utf-8"),
    )

    return _Kinds(
        hints={name: kind for kind, names in data["hints"].items() for name in names},
        allows={kind: frozenset(entities) for kind, entities in data["allows"].items()},
        spellings={
            kind: tuple(tuple(map(frozenset, family)) for family in families)
            for kind, families in data["spellings"].items()
        },
        categories=frozenset(data["categories"]["entities"]),
        codes=data["categories"]["codes"],
    )
