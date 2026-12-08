"""Values the text attaches to names, read as the fields they name and kept as findings."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Callable, Mapping, Sequence

from ._pairs import pairs
from ._plausible import plausible
from ..classify import fuse
from ..classify.calibration import Calibration
from ..classify.weights import Weights
from ..taxonomy import Taxonomy
from ..types import Field, Finding, Signal


__all__ = ["keyed"]

_BLOCK_REACH = 32


def keyed(
    text: str,
    beside: Sequence[Finding],
    assess: Callable[[Field, Sequence[Field]], list[Signal]],
    taxonomy: Taxonomy,
    depth: Mapping[str, int],
    calibration: Calibration,
    weights: Weights,
) -> list[Finding]:
    """Return a finding for each value in `text` whose name, read by `assess`, gives it an entity.

    `beside` are the findings the text already holds: a value one of the same entity, or of an
    entity under it, overlaps gets none.
    """

    found = pairs(text)
    fields: list[Field] = []
    blocks: dict[tuple[int, tuple[str, ...]], list[Field]] = {}
    kept: list[Finding] = []

    places: list[int] = []

    for pair in found:
        item = Field((*pair.parent, pair.key), (text[pair.start : pair.end],))
        block = blocks.setdefault((pair.block, pair.parent), [])
        places.append(len(block))
        block.append(item)
        fields.append(item)

    ordered = sorted(beside, key=lambda f: f.start)
    starts = [f.start for f in ordered]
    widest = max((f.end - f.start for f in ordered), default=0)

    for index, (pair, item) in enumerate(zip(found, fields, strict=True)):
        block, place = blocks[(pair.block, pair.parent)], places[index]
        siblings = (
            block[max(0, place - _BLOCK_REACH) : place]
            + block[place + 1 : place + _BLOCK_REACH + 1]
        )
        signals = assess(item, siblings)

        if not any(signal.score > 0 for signal in signals):
            continue

        overlapping = ordered[
            bisect_left(starts, pair.start - widest) : bisect_left(starts, pair.end)
        ]
        value = text[pair.start : pair.end]
        verdict = fuse(
            item,
            signals,
            {value: []},
            taxonomy,
            depth,
            calibration,
            weights=weights,
        )

        if (
            verdict.entity is not None
            and plausible(verdict.entity, value, taxonomy, pair.key)
            and not any(
                f.start < pair.end
                and pair.start < f.end
                and (f.entity == verdict.entity or verdict.entity in taxonomy.ancestors(f.entity))
                for f in overlapping
            )
        ):
            detector = next(s.detector for s in verdict.support if s.share is None)
            kept.append(Finding(verdict.entity, pair.start, pair.end, verdict.score, detector))

    return kept
