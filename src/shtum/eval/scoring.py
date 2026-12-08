"""Precision, recall and F1 per entity, for field verdicts and for findings in strings."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from .labelled import LabelledField, LabelledString, Span
from ..types import FieldVerdict, Finding


_HEADER = ("entity", "support", "predicted", "correct", "precision", "recall", "f1")


@dataclass(frozen=True)
class Metrics:
    """One entity's counts: expected, predicted, and predicted correctly."""

    support: int
    predicted: int
    correct: int

    @property
    def precision(self) -> float | None:
        """Share of predictions that were right; None when nothing was predicted."""

        return self.correct / self.predicted if self.predicted else None

    @property
    def recall(self) -> float | None:
        """Share of expected entities that were found; None when none was expected."""

        return self.correct / self.support if self.support else None

    @property
    def f1(self) -> float | None:
        """Harmonic mean of precision and recall; None when either is undefined."""

        precision, recall = self.precision, self.recall

        if precision is None or recall is None:
            return None

        return 2 * precision * recall / (precision + recall) if precision + recall else 0.0


@dataclass(frozen=True)
class FieldReport:
    """Metrics per entity over fields, and every (expected, predicted, count) that disagreed."""

    entities: Mapping[str, Metrics]
    confusion: tuple[tuple[str | None, str | None, int], ...]

    def render(self) -> str:
        """Format as a metrics table followed by the confusion summary."""

        lines = _table(self.entities)
        lines.append("")
        lines.append("confusion (expected -> predicted: fields)")
        lines += [
            f"  {_name(expected)} -> {_name(predicted)}: {count}"
            for expected, predicted, count in self.confusion
        ] or ["  none"]

        return "\n".join(lines)


@dataclass(frozen=True)
class StringReport:
    """Metrics per entity over strings: spans matching exactly, and spans that merely overlap."""

    exact: Mapping[str, Metrics]
    overlap: Mapping[str, Metrics]

    def render(self) -> str:
        """Format as two metrics tables, exact spans first."""

        return "\n".join(
            ["exact spans", *_table(self.exact), "", "overlapping spans", *_table(self.overlap)],
        )


def score_fields(
    labelled: Sequence[LabelledField],
    verdicts: Sequence[FieldVerdict],
) -> FieldReport:
    """Score one verdict per labelled field, in the same order.

    Raises `ValueError` when the counts differ or a verdict's path is not its field's.
    """

    _require_pairs(len(labelled), len(verdicts))
    support: Counter[str] = Counter()
    predicted: Counter[str] = Counter()
    correct: Counter[str] = Counter()
    confusion: Counter[tuple[str | None, str | None]] = Counter()

    for index, (item, verdict) in enumerate(zip(labelled, verdicts, strict=True)):
        if verdict.path != item.field.path:
            message = f"verdict {index} is for {verdict.path!r}, the field is {item.field.path!r}"

            raise ValueError(message)

        expected, got = item.entity, verdict.entity
        support.update([expected] if expected else [])
        predicted.update([got] if got else [])

        if expected == got:
            correct.update([expected] if expected else [])
        else:
            confusion[expected, got] += 1

    ordered = sorted(
        confusion.items(),
        key=lambda pair: (-pair[1], _name(pair[0][0]), _name(pair[0][1])),
    )

    return FieldReport(
        entities=_metrics(support, predicted, correct),
        confusion=tuple((expected, got, count) for (expected, got), count in ordered),
    )


def score_strings(
    labelled: Sequence[LabelledString],
    findings: Sequence[Sequence[Finding]],
) -> StringReport:
    """Score the findings in each labelled string, in the same order; spans match within an entity.

    An overlapping span is credited at most once on either side. Raises `ValueError` when the
    counts differ.
    """

    _require_pairs(len(labelled), len(findings))
    support: Counter[str] = Counter()
    predicted: Counter[str] = Counter()
    exact: Counter[str] = Counter()
    overlap: Counter[str] = Counter()

    for item, found in zip(labelled, findings, strict=True):
        for entity in {span.entity for span in item.spans} | {finding.entity for finding in found}:
            expected = [span for span in item.spans if span.entity == entity]
            got = [Span(f.start, f.end, f.entity) for f in found if f.entity == entity]
            support[entity] += len(expected)
            predicted[entity] += len(got)
            exact[entity] += sum((Counter(expected) & Counter(got)).values())
            overlap[entity] += _overlap_matches(expected, got)

    return StringReport(
        exact=_metrics(support, predicted, exact),
        overlap=_metrics(support, predicted, overlap),
    )


def _metrics(
    support: Counter[str],
    predicted: Counter[str],
    correct: Counter[str],
) -> Mapping[str, Metrics]:
    entities = sorted(set(support) | set(predicted))

    return MappingProxyType(
        {
            entity: Metrics(support[entity], predicted[entity], correct[entity])
            for entity in entities
        },
    )


def _overlap_matches(expected: list[Span], got: list[Span]) -> int:
    # Maximum bipartite matching: a greedy pass can pair a finding with the one span another
    # finding needed, and undercount. Augmenting paths are walked with an explicit stack, since a
    # chain of touching spans can run deeper than the interpreter's recursion limit.
    reachable = _overlapping_pairs(expected, got)
    partner: dict[int, int] = {}
    matched = 0

    for root in range(len(got)):
        seen: set[int] = set()
        stack = [(root, iter(reachable[root]))]
        path: list[int] = []

        while stack:
            _, candidates = stack[-1]
            index = next((i for i in candidates if i not in seen), None)

            if index is None:
                stack.pop()

                if path:
                    path.pop()

                continue

            seen.add(index)

            if index in partner:
                path.append(index)
                stack.append((partner[index], iter(reachable[partner[index]])))

                continue

            for level, (owner, _) in enumerate(stack):
                partner[[*path, index][level]] = owner

            matched += 1

            break

    return matched


def _overlapping_pairs(expected: list[Span], got: list[Span]) -> list[list[int]]:
    # A sweep over every start and end, so the cost follows the number of overlapping pairs
    # rather than the product of the two lists; ends sort before starts at the same position.
    reachable: list[list[int]] = [[] for _ in got]
    events = [
        (position, is_start, side, index)
        for side, spans in enumerate((expected, got))
        for index, span in enumerate(spans)
        if span.start < span.end
        for position, is_start in ((span.start, 1), (span.end, 0))
    ]
    active: tuple[dict[int, None], dict[int, None]] = ({}, {})

    for _, is_start, side, index in sorted(events):
        if not is_start:
            del active[side][index]
        elif side == 0:
            for finding in active[1]:
                reachable[finding].append(index)

            active[0][index] = None
        else:
            reachable[index].extend(active[0])
            active[1][index] = None

    empty_found = {f for f, span in enumerate(got) if span.start >= span.end}
    empty_expected = {i for i, span in enumerate(expected) if span.start >= span.end}
    pairs = {(f, i) for f in empty_found for i in range(len(expected))}
    pairs |= {(f, i) for f in range(len(got)) for i in empty_expected}

    for finding, index in sorted(pairs):
        span, other = got[finding], expected[index]

        if span.start < other.end and other.start < span.end:
            reachable[finding].append(index)

    return reachable


def _require_pairs(labelled: int, predicted: int) -> None:
    if labelled != predicted:
        message = f"{labelled} labelled items but {predicted} predictions; score one per item"

        raise ValueError(message)


def _table(metrics: Mapping[str, Metrics]) -> list[str]:
    width = max([len(_HEADER[0]), *(len(entity) for entity in metrics)])
    rows = [f"{_HEADER[0]:<{width}}  " + "  ".join(f"{column:>9}" for column in _HEADER[1:])]

    for entity, m in metrics.items():
        cells = [
            str(m.support),
            str(m.predicted),
            str(m.correct),
            *map(_number, (m.precision, m.recall, m.f1)),
        ]
        rows.append(f"{entity:<{width}}  " + "  ".join(f"{cell:>9}" for cell in cells))

    return rows


def _number(value: float | None) -> str:
    return "-" if value is None else f"{value:.4f}"


def _name(entity: str | None) -> str:
    return "(none)" if entity is None else entity
