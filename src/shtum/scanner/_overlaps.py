"""Findings overlapping in one text resolved: what another explains, then one finding per span."""

from __future__ import annotations

import heapq
from collections.abc import Mapping, Sequence
from dataclasses import replace
from itertools import pairwise

from ..types import Finding


__all__ = ["explained", "merge"]

_RESIDUAL = "secret"


def explained(findings: Sequence[Finding]) -> list[Finding]:
    """Return `findings` without each `secret` one that a finding of another entity overlaps."""

    others = [f for f in findings if f.entity != _RESIDUAL]

    return [
        f
        for f in findings
        if f.entity != _RESIDUAL or not any(o.start < f.end and f.start < o.end for o in others)
    ]


def merge(findings: Sequence[Finding], depth: Mapping[str, int]) -> list[Finding]:
    """Return `findings` with overlaps resolved: each code point goes to its strongest finding."""

    # Lazy deletion: a finding that has ended leaves the heap only once it reaches the top.
    ordered = sorted(findings, key=lambda finding: finding.start)
    group = _same_entity_groups(ordered)
    bounds = sorted({position for f in ordered for position in (f.start, f.end)})
    covering: list[tuple[int, float, str, str, int]] = []
    pieces: list[list[int]] = []
    entered = 0

    for left, right in pairwise(bounds):
        while entered < len(ordered) and ordered[entered].start == left:
            f = ordered[entered]
            heapq.heappush(covering, (-depth[f.entity], -f.score, f.entity, f.detector, entered))
            entered += 1

        while covering and ordered[covering[0][-1]].end <= left:
            heapq.heappop(covering)

        if not covering:
            continue

        winner = covering[0][-1]
        last = pieces[-1] if pieces else None

        if last is None or last[0] != group[winner] or last[2] != left:
            pieces.append([group[winner], left, right, winner])
            continue

        last[2] = right
        last[3] = min(last[3], winner, key=lambda i: (-ordered[i].score, ordered[i].detector))

    return [replace(ordered[best], start=start, end=end) for _, start, end, best in pieces]


def _same_entity_groups(ordered: Sequence[Finding]) -> list[int]:
    group: list[int] = []
    reach: dict[str, tuple[int, int]] = {}

    for index, finding in enumerate(ordered):
        held = reach.get(finding.entity)

        if held is None or finding.start >= held[1]:
            held = (index, finding.end)
        else:
            held = (held[0], max(held[1], finding.end))

        reach[finding.entity] = held
        group.append(held[0])

    return group
