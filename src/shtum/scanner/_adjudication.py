"""An adjudicator's answer put to a field: the pick it names, what it covers, how it is kept."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace

from ..classify import COVERED
from ..taxonomy import Taxonomy
from ..types import FieldVerdict, Finding, Signal, Support


__all__ = ["answered", "chosen_pick", "covering_signals", "entities_of", "stands"]

_COVERED = -0.5
_NONE = "none"


def chosen_pick(name: str, chosen: str | None, candidates: Sequence[str]) -> str | None:
    """Return the adjudicator's pick among `candidates`, None for no answer; raise for any other."""

    if chosen is None or chosen == _NONE:
        return None

    if chosen not in candidates:
        message = f"adjudicator {name!r} chose {chosen!r}, which is not one of {list(candidates)}"

        raise ValueError(message)

    return chosen


def covering_signals(
    name: str,
    chosen: str,
    entities: Iterable[str],
    taxonomy: Taxonomy,
) -> list[Signal]:
    """Return a lowering signal for each entity the pick covers."""

    under = {
        group
        for entity in entities
        for group in (entity, *taxonomy.ancestors(entity))
        if chosen in taxonomy.ancestors(group)
    }

    return [
        Signal(other, _COVERED, name, f"{COVERED}{chosen}, the pick") for other in sorted(under)
    ]


def stands(
    again: FieldVerdict,
    verdict: FieldVerdict,
    candidates: Sequence[str],
    covered: Sequence[Signal],
) -> bool:
    """Whether `again`, the field fused with the pick, replaces `verdict`."""

    return again.entity is not None and (
        not covered or again.entity in (*candidates, verdict.entity)
    )


def entities_of(
    candidates: Sequence[str],
    signals: Sequence[Signal],
    findings: Mapping[str, Sequence[Finding]],
) -> set[str]:
    """Return every entity the field's candidates, signals and findings name."""

    return {
        *candidates,
        *(s.entity for s in signals),
        *(finding.entity for found in findings.values() for finding in found),
    }


def answered(verdict: FieldVerdict, name: str, chosen: str) -> FieldVerdict:
    """Return `verdict` with the adjudicator's answer joined to its support."""

    support = [s for s in verdict.support if s.detector not in (name, "pick")]
    picked = sum(s.contribution for s in verdict.support if s.detector == "pick")

    return replace(
        verdict,
        support=(*support, Support(f"{name}:{chosen}", None, None, contribution=picked)),
    )
