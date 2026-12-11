"""One verdict per field, from its field detectors' signals and its distinct values' findings."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from itertools import pairwise

from ._kinds import entities_allowed, permitted
from .calibration import Calibration, calibration_group
from .weights import KINDS, Weights
from ..taxonomy import Taxonomy
from ..types import Field, FieldVerdict, Finding, Leak, Signal, Support


__all__ = [
    "COVERED",
    "KINDS",
    "Calibration",
    "Weights",
    "calibration_group",
    "disputed",
    "evidence",
    "evidence_kind",
    "fuse",
]

_THRESHOLD = 0.5
_MAJORITY = 0.5
_DOMINANT = 0.8
_CREDENTIAL = "credential"
_NAMED = 0.4
_VALUED = 0.3
_RIVAL = 0.3
_MARGIN = 0.1
_CHOSEN = 0.7
_BACKING = 0.5
_PLACES = 4
_VALUES = "values"
_PICK = "pick"

COVERED = "covered by "


def fuse(
    target: Field,
    signals: Sequence[Signal],
    findings: Mapping[str, Sequence[Finding]],
    taxonomy: Taxonomy,
    depth: Mapping[str, int],
    calibration: Calibration,
    *,
    picked: str | None = None,
    weights: Weights | None = None,
) -> FieldVerdict:
    """Return `target`'s verdict from its field detectors' `signals` and the `findings` per text.

    `findings` maps each distinct text among the field's values to the findings in it; `depth`
    gives every entity involved its longest chain of groups; of candidates scoring the same, one
    its values back ranks first, then the more specific; `calibration` turns each candidate's
    fused score into its reported one.
    A candidate's fused score is the sum of its evidence's contributions, each amount times the
    weight `weights` gives its kind for the candidate (the shipped ones when None) to four places,
    the places calibration knots are fitted at, and a signal whose detail starts with `COVERED`
    scales the sum down by its size; the verdict's `support` lists each contribution.
    `picked` is an adjudicator's pick: it adds 0.7 to that candidate,
    never an entity under it, counts as named by the field's name, and is never dropped for an
    entity under it. The verdict's `leaks` are the entities found in the values that its type
    permits and its entity neither names nor sits above.
    """

    allowed = entities_allowed(target)

    if allowed is not None and not allowed:
        return FieldVerdict(target.path, None, 0.0, (), ())

    evidence = _value_evidence(findings)
    found = dict(evidence)
    rolled = _rolled_up(evidence, len(findings), taxonomy)
    evidence |= rolled
    candidates = {*evidence, *(s.entity for s in signals if s.score > 0), *filter(None, [picked])}
    weighing = weights if weights is not None else Weights.shipped()
    parts = {
        entity: _contributions(
            entity,
            signals,
            evidence.get(entity),
            len(findings),
            taxonomy,
            weighing,
            picked=entity == picked,
        )
        for entity in sorted(candidates)
        if allowed is None or permitted(entity, allowed, taxonomy)
    }
    fused = {entity: round(sum(c for _, c in held), _PLACES) for entity, held in parts.items()}
    valued = {
        entity: _valued(entity, evidence.get(entity), len(findings), taxonomy) for entity in fused
    }
    scores = {
        entity: calibration.score(entity, raw, taxonomy)
        for entity, raw in fused.items()
        if entity == picked
        or not any(
            entity in taxonomy.ancestors(other)
            and (valued[other] >= valued[entity] if entity in rolled else fused[other] >= raw)
            for other in fused
        )
    }
    ranked = sorted(
        scores,
        key=lambda entity: (-scores[entity], not valued[entity], -depth.get(entity, 0), entity),
    )
    named = {s.entity for s in signals if s.score > 0} | ({picked} if picked else set())
    kept = {
        (entity, group)
        for group in rolled
        for entity in named
        if entity in evidence
        and group in taxonomy.ancestors(entity)
        and len(evidence[entity].scores) > _MAJORITY * len(rolled[group].scores)
    }
    covering = [
        group
        for group in rolled
        if group in scores
        and scores[group] >= _THRESHOLD
        and ranked
        and group in taxonomy.ancestors(ranked[0])
        and (ranked[0], group) not in kept
    ]

    if covering:
        nearest = max(covering, key=lambda group: depth.get(group, 0))
        ranked = [nearest, *(entity for entity in ranked if entity != nearest)]

    if held := [entity for entity in ranked if ranked and (entity, ranked[0]) in kept]:
        ranked = [held[0], *(entity for entity in ranked if entity != held[0])]

    if not ranked or scores[ranked[0]] < _THRESHOLD:
        return FieldVerdict(
            target.path,
            None,
            0.0,
            _alternates(ranked, scores, ()),
            (),
            _leaks(None, found, allowed, taxonomy),
        )

    entity = ranked[0]
    above = taxonomy.ancestors(entity)

    return FieldVerdict(
        path=target.path,
        entity=entity,
        score=scores[entity],
        alternates=_alternates(ranked[1:], scores, above),
        support=_support(parts[entity], evidence.get(entity), len(findings)),
        leaks=_leaks(entity, found, allowed, taxonomy),
    )


def disputed(
    verdict: FieldVerdict,
    signals: Sequence[Signal],
    findings: Mapping[str, Sequence[Finding]],
    taxonomy: Taxonomy,
) -> tuple[str, ...]:
    """Return the candidates `verdict` leaves undecided, the higher first; empty if settled.

    Of the candidates `verdict` ranks, two neither of which is a group above the other are
    undecided when the field's strongest name signal, at least 0.4, names one and its values'
    strongest evidence, at least 0.3, the other, or when the top candidate and the next unrelated
    one score within 0.1 of each other and the lower scores at least 0.3. The nearest group above
    both follows them, when they share one. `signals` and `findings` are what `fuse` read for the
    verdict.
    """

    ranked = [*([(verdict.entity, verdict.score)] if verdict.entity else []), *verdict.alternates]
    place = {entity: index for index, (entity, _) in enumerate(ranked)}
    named = max(
        ((s.score, s.entity) for s in signals if s.score >= _NAMED and s.entity in place),
        default=None,
    )
    valued = max(
        (
            (_valued(entity, held, len(findings), taxonomy), entity)
            for entity, held in _value_evidence(findings).items()
            if entity in place
        ),
        default=None,
    )

    if named and valued and valued[0] >= _VALUED and not _related(named[1], valued[1], taxonomy):
        return _covered(sorted((named[1], valued[1]), key=place.__getitem__), taxonomy)

    if not ranked:
        return ()

    (top, best), *rest = ranked
    rival = next(((e, score) for e, score in rest if not _related(top, e, taxonomy)), None)

    if rival is not None and rival[1] >= _RIVAL and best - rival[1] <= _MARGIN:
        return _covered([top, rival[0]], taxonomy)

    return ()


def evidence_kind(signal: Signal) -> str:
    """The kind of evidence a field detector's `signal` is, as `Weights` weighs it.

    A signal below zero lowers; one whose detail starts `sibling:` is a sibling's, one starting
    `values:` value words when it scores above 0.5 and a backing otherwise; any other is a name's.
    """

    if signal.score < 0:
        return "lowers"

    if signal.detail.startswith("sibling:"):
        return "sibling"

    if signal.detail.startswith("values:"):
        return "words" if signal.score > _BACKING else "backs"

    return "name"


def evidence(
    target: Field,
    signals: Sequence[Signal],
    findings: Mapping[str, Sequence[Finding]],
    taxonomy: Taxonomy,
) -> dict[str, dict[str, float]]:
    """Each candidate `fuse` weighs for `target`, with the amount of each kind of evidence it holds.

    A kind's amount is the sum of the sizes of its signals naming the candidate or a group above
    it, and for `values` the values' evidence; a covering signal is left out.
    """

    allowed = entities_allowed(target)

    if allowed is not None and not allowed:
        return {}

    held = _value_evidence(findings)
    held |= _rolled_up(held, len(findings), taxonomy)
    candidates = {*held, *(s.entity for s in signals if s.score > 0)}
    amounts: dict[str, dict[str, float]] = {}

    for entity in sorted(candidates):
        if allowed is not None and not permitted(entity, allowed, taxonomy):
            continue

        chain = {entity, *taxonomy.ancestors(entity)}
        kinds = dict.fromkeys(KINDS, 0.0)

        for s in signals:
            if s.entity in chain and s.score != 0 and not s.detail.startswith(COVERED):
                kinds[evidence_kind(s)] += abs(s.score)

        kinds[_VALUES] = _valued(entity, held.get(entity), len(findings), taxonomy)
        amounts[entity] = kinds

    return amounts


@dataclass
class _Evidence:
    scores: dict[str, float] = field(default_factory=dict)
    by_detector: dict[str, set[str]] = field(default_factory=dict)
    unmarked: dict[str, float] = field(default_factory=dict)
    pooled: bool = False

    def add(self, other: _Evidence) -> None:
        for text, score in other.scores.items():
            self.scores[text] = max(score, self.scores.get(text, 0.0))

        for detector, texts in other.by_detector.items():
            self.by_detector.setdefault(detector, set()).update(texts)

        for text, score in other.unmarked.items():
            self.unmarked[text] = max(score, self.unmarked.get(text, 0.0))


def _value_evidence(findings: Mapping[str, Sequence[Finding]]) -> dict[str, _Evidence]:
    evidence: dict[str, _Evidence] = {}

    for text, found in findings.items():
        for finding in found:
            held = evidence.setdefault(finding.entity, _Evidence())
            held.scores[text] = max(finding.score, held.scores.get(text, 0.0))
            held.by_detector.setdefault(finding.detector, set()).add(text)

            if finding.special_use is None:
                held.unmarked[text] = max(finding.score, held.unmarked.get(text, 0.0))

    return evidence


def _rolled_up(
    evidence: Mapping[str, _Evidence],
    distinct: int,
    taxonomy: Taxonomy,
) -> dict[str, _Evidence]:
    groups: dict[str, _Evidence] = {}
    branches: dict[str, dict[str, set[str]]] = {}

    for entity in sorted(evidence):
        chain = (entity, *taxonomy.ancestors(entity))

        for index, group in enumerate(chain[1:], 1):
            branch = next(
                node for node in reversed(chain[:index]) if group in taxonomy.ancestors(node)
            )
            groups.setdefault(group, _Evidence(pooled=True)).add(evidence[entity])
            branches.setdefault(group, {}).setdefault(branch, set()).update(
                evidence[entity].scores,
            )

    for group, held in groups.items():
        if group in evidence:
            held.add(evidence[group])

    return {
        group: held
        for group, held in groups.items()
        if len(held.scores) > _MAJORITY * distinct
        and max(map(len, branches[group].values())) < _DOMINANT * len(held.scores)
    }


def _contributions(
    entity: str,
    signals: Sequence[Signal],
    held: _Evidence | None,
    distinct: int,
    taxonomy: Taxonomy,
    weights: Weights,
    *,
    picked: bool,
) -> list[tuple[Signal | str, float]]:
    chain = {entity, *taxonomy.ancestors(entity)}
    weighs = weights.of(entity, taxonomy)
    mine = [s for s in signals if s.entity in chain and s.score != 0]
    parts: list[tuple[Signal | str, float]] = [
        (s, round(weighs[evidence_kind(s)] * abs(s.score), _PLACES))
        for s in mine
        if not s.detail.startswith(COVERED)
    ]

    if valued := _valued(entity, held, distinct, taxonomy):
        parts.append((_VALUES, round(weighs[_VALUES] * valued, _PLACES)))

    if picked:
        parts.append((_PICK, _CHOSEN))

    covering = min(
        (s for s in mine if s.detail.startswith(COVERED)),
        key=lambda s: s.score,
        default=None,
    )

    if covering is not None:
        parts.append((covering, round(sum(c for _, c in parts) * covering.score, _PLACES)))

    return parts


def _valued(entity: str, held: _Evidence | None, distinct: int, taxonomy: Taxonomy) -> float:
    if held is None or not distinct:
        return 0.0

    if _CREDENTIAL == entity or _CREDENTIAL in taxonomy.ancestors(entity):
        return max(held.scores.values())

    if held.pooled:
        return sum(held.scores.values()) / distinct

    return max(held.scores.values()) * len(held.scores) / distinct


def _leaks(
    entity: str | None,
    found: Mapping[str, _Evidence],
    allowed: frozenset[str] | None,
    taxonomy: Taxonomy,
) -> tuple[Leak, ...]:
    return tuple(
        Leak(
            name,
            len(held.scores),
            max((held.unmarked or held.scores).values()),
            not held.unmarked,
        )
        for name, held in sorted(found.items())
        if name != entity
        and entity not in taxonomy.ancestors(name)
        and (allowed is None or permitted(name, allowed, taxonomy))
    )


def _covered(pair: Sequence[str], taxonomy: Taxonomy) -> tuple[str, ...]:
    first, second = pair
    shared = (second, *taxonomy.ancestors(second))
    group = next((g for g in taxonomy.ancestors(first) if g in shared), None)

    return (first, second) if group is None else (first, second, group)


def _related(first: str, second: str, taxonomy: Taxonomy) -> bool:
    return (
        first == second
        or first in taxonomy.ancestors(second)
        or second in taxonomy.ancestors(first)
    )


def _alternates(
    ranked: Sequence[str],
    scores: Mapping[str, float],
    excluded: Sequence[str],
) -> tuple[tuple[str, float], ...]:
    return tuple((e, scores[e]) for e in ranked if e not in excluded)


def _support(
    parts: Sequence[tuple[Signal | str, float]],
    held: _Evidence | None,
    distinct: int,
) -> tuple[Support, ...]:
    values = sorted((held.by_detector if held else {}).items())
    unmarked = held.unmarked.keys() if held else set()
    weighed = sum(c for part, c in parts if part == _VALUES)
    reach = sum(len(texts) for _, texts in values)
    signalled = sorted(
        ((part, c) for part, c in parts if isinstance(part, Signal)),
        key=lambda item: (item[0].detector, item[0].detail, item[0].entity),
    )

    return (
        *(
            Support(
                detector,
                len(texts) / distinct,
                len(texts),
                texts.isdisjoint(unmarked),
                weighed * len(texts) / reach,
            )
            for detector, texts in values
        ),
        *(Support(s.detector, None, None, contribution=c, detail=s.detail) for s, c in signalled),
        *(Support(_PICK, None, None, contribution=c) for part, c in parts if part == _PICK),
    )
