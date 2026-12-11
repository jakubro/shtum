"""Maps a candidate's fused score to the precision it measured, per entity and top-level group."""

from __future__ import annotations

import math
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from importlib import resources
from itertools import pairwise

from ..taxonomy import Taxonomy


__all__ = ["Calibration", "calibration_group"]


@dataclass(frozen=True)
class Calibration:
    """Maps a candidate's fused score to the precision it measured, per entity or top-level group.

    `entities` and `groups` hold knots per entity and per top-level group, `pooled` those fitted on
    every training field's top candidate; knots rise strictly in fused score and never fall in
    precision. An entity without its own curve takes its group's, then the pooled one. A score is
    read off the line joining the knots around it, off the last knot above them, and below the
    first off the line from zero to that knot, or off the next wider curve where that is lower; a
    score below zero reads 0. `adjudicated_entities`, `adjudicated_groups` and `adjudicated` are the
    same three, fitted on verdicts fused again with an adjudicator's answer, which `adjudication()`
    reads. `Calibration()` reports fused scores unchanged. Raises `ValueError` for knots out of
    order, at a score that is not finite or with a precision outside 0 to 1.
    """

    entities: Mapping[str, tuple[tuple[float, float], ...]] = field(default_factory=dict)
    groups: Mapping[str, tuple[tuple[float, float], ...]] = field(default_factory=dict)
    pooled: tuple[tuple[float, float], ...] = ()
    version: int = 0
    adjudicated_entities: Mapping[str, tuple[tuple[float, float], ...]] = field(
        default_factory=dict,
    )
    adjudicated_groups: Mapping[str, tuple[tuple[float, float], ...]] = field(default_factory=dict)
    adjudicated: tuple[tuple[float, float], ...] = ()

    def __post_init__(self) -> None:
        curves = (
            *self.entities.items(),
            *self.groups.items(),
            ("all", self.pooled),
            *((f"adjudicated {key}", knots) for key, knots in self.adjudicated_entities.items()),
            *((f"adjudicated {group}", knots) for group, knots in self.adjudicated_groups.items()),
            ("adjudicated", self.adjudicated),
        )

        for name, points in curves:
            if any(high[0] <= low[0] or high[1] < low[1] for low, high in pairwise(points)) or any(
                not (0.0 <= fitted <= 1.0 and math.isfinite(raw)) for raw, fitted in points
            ):
                raise ValueError(
                    f"calibration curve {name!r} has knots out of order or range: {points}",
                )

    @classmethod
    def shipped(cls) -> Calibration:
        """The calibration fitted on the evaluation data and shipped with the package."""

        data = tomllib.loads(
            resources.files("shtum.classify")
            .joinpath("calibration.toml")
            .read_text(encoding="utf-8"),
        )

        return cls(
            entities={key: _points(points) for key, points in data["entities"].items()},
            groups={key: _points(points) for key, points in data["groups"].items()},
            pooled=_points(data["all"]),
            version=int(data["version"]),
            adjudicated_entities={
                key: _points(points) for key, points in data["adjudicated_entities"].items()
            },
            adjudicated_groups={
                key: _points(points) for key, points in data["adjudicated_groups"].items()
            },
            adjudicated=_points(data["adjudicated"]),
        )

    def adjudication(self) -> Calibration:
        """The calibration of verdicts fused again with an adjudicator's answer."""

        return Calibration(
            entities=self.adjudicated_entities,
            groups=self.adjudicated_groups,
            pooled=self.adjudicated,
            version=self.version,
        )

    def score(self, entity: str, raw: float, taxonomy: Taxonomy) -> float:
        """The calibrated score of `entity` for fused score `raw`."""

        curves = [
            points
            for points in (
                self.entities.get(entity),
                self.groups.get(calibration_group(entity, taxonomy)),
                self.pooled,
            )
            if points
        ]

        return _read(curves, raw) if curves else raw


def calibration_group(entity: str, taxonomy: Taxonomy) -> str:
    """The top-level group `entity` is calibrated under: the nearest one above it, or itself."""

    return next(
        group for group in (entity, *taxonomy.ancestors(entity)) if not taxonomy.ancestors(group)
    )


def _points(points: Sequence[Sequence[float]]) -> tuple[tuple[float, float], ...]:
    return tuple((float(raw), float(fitted)) for raw, fitted in points)


def _read(curves: Sequence[tuple[tuple[float, float], ...]], raw: float) -> float:
    points, wider = curves[0], curves[1:]

    if raw < 0.0:
        return 0.0

    if raw < points[0][0]:
        toward_zero = points[0][1] * raw / points[0][0]

        return min(_read(wider, raw), toward_zero) if wider else toward_zero

    for (low, low_fit), (high, high_fit) in pairwise(points):
        if raw <= high:
            return low_fit + (high_fit - low_fit) * (raw - low) / (high - low)

    return points[-1][1]
