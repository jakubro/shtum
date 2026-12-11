"""How much each kind of evidence counts toward a candidate, fitted per entity and group."""

from __future__ import annotations

import math
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cache
from importlib import resources

from .calibration import calibration_group
from ..taxonomy import Taxonomy


__all__ = ["KINDS", "Weights"]

KINDS = ("name", "sibling", "words", "backs", "values", "lowers")
_UNIT = {"name": 1.0, "sibling": 1.0, "words": 1.0, "backs": 1.0, "values": 1.0, "lowers": -1.0}


@dataclass(frozen=True)
class Weights:
    """How much each kind of evidence counts toward a candidate, per entity or top-level group.

    `entities` and `groups` hold a weight per kind of `KINDS` per entity and per top-level group,
    `pooled` the weights fitted on every training field; an entity without its own takes its
    group's, then the pooled ones. A lowering's weight is at most 0, every other at least 0.
    `Weights()` weighs every kind 1 and a lowering -1. Raises `ValueError` for weights naming
    another set of kinds, not finite or of the wrong sign.
    """

    entities: Mapping[str, Mapping[str, float]] = field(default_factory=dict)
    groups: Mapping[str, Mapping[str, float]] = field(default_factory=dict)
    pooled: Mapping[str, float] = field(default_factory=lambda: dict(_UNIT))
    version: int = 0

    def __post_init__(self) -> None:
        tables = (*self.entities.items(), *self.groups.items(), ("all", self.pooled))

        for name, weighs in tables:
            if (
                set(weighs) != set(KINDS)
                or not all(math.isfinite(w) for w in weighs.values())
                or weighs["lowers"] > 0
                or any(w < 0 for kind, w in weighs.items() if kind != "lowers")
            ):
                raise ValueError(
                    f"weights {name!r} must give each of {list(KINDS)} a finite weight of its sign: {dict(weighs)}",
                )

    @classmethod
    def shipped(cls) -> Weights:
        """The weights fitted on the evaluation data and shipped with the package."""

        return _shipped_weights()

    def of(self, entity: str, taxonomy: Taxonomy) -> Mapping[str, float]:
        """The weights `entity` is weighed with: its own, its top-level group's or the pooled."""

        return (
            self.entities.get(entity)
            or self.groups.get(calibration_group(entity, taxonomy))
            or self.pooled
        )


@cache
def _shipped_weights() -> Weights:
    data = tomllib.loads(
        resources.files("shtum.classify").joinpath("weights.toml").read_text(encoding="utf-8"),
    )

    return Weights(
        entities={key: dict(weighs) for key, weighs in data["entities"].items()},
        groups={key: dict(weighs) for key, weighs in data["groups"].items()},
        pooled=dict(data["all"]),
        version=int(data["version"]),
    )
