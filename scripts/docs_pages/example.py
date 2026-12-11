"""The numbers page's worked examples: real columns run through the scanner and the fitted files."""

from __future__ import annotations

from collections.abc import Sequence
from functools import cache
from itertools import pairwise
from typing import NamedTuple

from shtum import Field, FieldDetector, FieldVerdict, Scanner, Signal, Taxonomy
from shtum.classify import Calibration, Weights, evidence_kind
from shtum.classify.calibration import calibration_group
from . import curve_charts
from .fixed import constant
from .tables import code, figure, number, table


SCANNER = Scanner()
TAXONOMY = Taxonomy()
WEIGHTS = Weights.shipped()
CALIBRATION = Calibration.shipped()

CUSTOMERS = (
    Field(("crm", "customers", "email"), ("ana.ruiz@example.com", "li.wei@example.org")),
    Field(("crm", "customers", "first_name"), ("Ana", "Li")),
    Field(("crm", "customers", "plan"), ("pro", "free")),
)
SHOWN = (1, 0)
SUMS_CHARTS = {
    index: f"how-it-works/numbers-sums-{CUSTOMERS[index].path[-1].replace('_', '-')}.svg"
    for index in SHOWN
}
SIBLINGS_CHART = "how-it-works/numbers-siblings.svg"
SIBLINGS_TITLE = "A column called name reads a higher score as each sibling is added"


class _Column(NamedTuple):
    target: Field
    beside: Sequence[Field]
    entity: str
    rows: list[tuple[str, ...]]
    pieces: list[curve_charts.Contribution]
    fused: float
    score: float


def sums() -> str:
    """Return the sums of two columns' evidence and how each sum reads off its curve."""

    return "\n\n".join(_sum(index) for index in SHOWN)


def siblings() -> str:
    """Return a bare `name` column's chart beside no, one and two siblings, figures folded below."""

    rows = [
        (
            code(f.path[-1] for f in beside) or "none",
            number(fused),
            number(calibrated),
            f"`{entity}`" if entity else "none",
        )
        for beside, fused, calibrated, entity in _walk()
    ]
    body = table(["Siblings beside `name`", "Fused score", "Calibrated score", "Verdict"], rows)

    return figure(
        SIBLINGS_TITLE,
        SIBLINGS_CHART.rpartition("/")[2],
        "The figures the chart draws",
        body,
    )


def siblings_figure() -> str:
    """Return the `person_name` curve's SVG with a bare `name` column's score per sibling count."""

    states = [
        curve_charts.State(
            ", ".join(f.path[-1] for f in beside) or "no siblings",
            fused,
            calibrated,
            entity or "none",
        )
        for beside, fused, calibrated, entity in _walk()
    ]

    return curve_charts.walk_chart(
        SIBLINGS_TITLE,
        "person_name",
        states,
        _line("person_name"),
        constant("shtum.classify", "_THRESHOLD"),
    )


def sums_figure_of(index: int) -> str:
    """Return the SVG of one shown column's contributions adding up, read off its entity's curve."""

    column = _columns()[index]
    name = column.target.path[-1]

    return curve_charts.example_chart(
        f"{name}: contributions add up to a fused score, read off the {column.entity} curve",
        column.entity,
        column.pieces,
        column.fused,
        column.score,
        _line(column.entity),
        constant("shtum.classify", "_THRESHOLD"),
    )


@cache
def _walk() -> list[tuple[tuple[Field, ...], float, float, str | None]]:
    name = Field(("shop", "contacts", "name"), ("Ana Ruiz", "Li Wei"))
    email = Field(("shop", "contacts", "email"), ("ana.ruiz@example.com",))
    phone = Field(("shop", "contacts", "phone"), ("+44 20 7946 0958",))
    threshold = constant("shtum.classify", "_THRESHOLD")
    weighs = WEIGHTS.of("person_name", TAXONOMY)
    chain = {"person_name", *TAXONOMY.ancestors("person_name")}
    found = []

    for beside in ((), (email,), (email, phone)):
        verdict = SCANNER.classify([name, *beside])[0]
        signals = [s for s in _signals(name, beside) if s.entity in chain]
        fused = round(sum(round(weighs[evidence_kind(s)] * abs(s.score), 4) for s in signals), 4)
        calibrated = CALIBRATION.score("person_name", fused, TAXONOMY)

        assert (verdict.entity == "person_name") == (calibrated >= threshold)

        found.append((beside, fused, calibrated, verdict.entity))

    return found


def interpolation() -> str:
    """Return a fused score halfway between the `person_name` knots that straddle the threshold."""

    threshold = constant("shtum.classify", "_THRESHOLD")
    knots = CALIBRATION.entities["person_name"]
    (low, low_fit), (high, high_fit) = next(
        pair for pair in pairwise(knots) if pair[0][1] < threshold <= pair[1][1]
    )
    middle = round((low + high) / 2, 4)
    line = round(low_fit + (high_fit - low_fit) * (middle - low) / (high - low), 4)
    read = CALIBRATION.score("person_name", middle, TAXONOMY)

    assert abs(read - line) < 1e-4

    return (
        f"The `person_name` curve has the knots ({number(low)}, {number(low_fit)}) and "
        f"({number(high)}, {number(high_fit)}), one on each side of the threshold. "
        f"A fused score of {number(middle)} lies halfway between them, so it reads the precision "
        f"halfway between theirs: `{number(low_fit)} + ({number(high_fit)} - {number(low_fit)}) "
        f"* ({number(middle)} - {number(low)}) / ({number(high)} - {number(low)})`, which is "
        f"{number(line)}."
    )


@cache
def _columns() -> dict[int, _Column]:
    verdicts = SCANNER.classify(CUSTOMERS)

    return {
        index: _column(
            CUSTOMERS[index],
            [f for f in CUSTOMERS if f is not CUSTOMERS[index]],
            verdicts[index],
        )
        for index in SHOWN
    }


def _line(entity: str) -> curve_charts.Line:
    group = CALIBRATION.groups.get(calibration_group(entity, TAXONOMY), ())
    wider = [raw for raw, _ in (*group, *CALIBRATION.pooled)]

    return curve_charts.Line(
        "ordinary",
        CALIBRATION.entities[entity],
        lambda raw: CALIBRATION.score(entity, raw, TAXONOMY),
        wider,
        [],
    )


def _sum(index: int) -> str:
    column = _columns()[index]
    target, beside = column.target, column.beside
    name = target.path[-1]
    table_text = table(
        ["Evidence", "What was read", "Amount", "Kind", "Weight", "Weight times amount"],
        column.rows,
    )
    chart = SUMS_CHARTS[index]

    return "\n\n".join(
        [
            figure(
                f"{name}: contributions add up to a fused score, read off the {column.entity} curve",
                chart.rpartition("/")[2],
                f"The figures the chart draws for `{name}`",
                table_text,
            ),
            (
                f"`{name}` holds {code(map(str, target.values))}, beside "
                f"{code(f.path[-1] for f in beside)}. "
                + _reading(column.entity, column.fused, column.score)
            ),
        ],
    )


def _column(target: Field, beside: Sequence[Field], verdict: FieldVerdict) -> _Column:
    entity = verdict.entity

    assert entity is not None

    weighs = WEIGHTS.of(entity, TAXONOMY)
    signals = {signal.detail: signal for signal in _signals(target, beside)}
    distinct = len(dict.fromkeys(target.values))
    rows = []
    pieces = []
    fused = 0.0

    for piece in verdict.support:
        if piece.share is None:
            signal = signals[piece.detail or ""]
            kind, amount = evidence_kind(signal), abs(signal.score)
            read = piece.detail or ""
            cell = f"`{read}`"
        else:
            best = max(
                f.score
                for found in SCANNER.scan_values(list(target.values))
                for f in found
                if f.entity == entity
            )
            kind, amount = "values", best * piece.share
            read = (
                f"{piece.distinct} of {distinct} distinct values hold it, best score {number(best)}"
            )
            cell = read

        contribution = round(weighs[kind] * amount, 4)

        assert abs(contribution - piece.contribution) < 1e-9

        fused = round(fused + contribution, 4)
        pieces.append(curve_charts.Contribution(kind, read, weighs[kind], amount, contribution))
        rows.append(
            (
                f"`{piece.detector}`",
                cell,
                number(amount),
                f"`{kind}`",
                number(weighs[kind]),
                number(contribution),
            ),
        )

    rows.append(("Fused score", "", "", "", "", number(fused)))

    assert abs(CALIBRATION.score(entity, fused, TAXONOMY) - verdict.score) < 1e-9

    return _Column(target, beside, entity, rows, pieces, fused, verdict.score)


def _signals(target: Field, beside: Sequence[Field]) -> list[Signal]:
    return [
        signal
        for detector in SCANNER.detectors
        if isinstance(detector, FieldDetector)
        for signal in detector.assess(target, list(beside))
    ]


def _reading(entity: str, fused: float, score: float) -> str:
    knots = CALIBRATION.entities[entity]
    (low, low_fit), (high, high_fit) = next(
        pair for pair in pairwise(knots) if pair[0][0] <= fused <= pair[1][0]
    )

    return (
        f"The `{entity}` curve has the knots ({number(low)}, {number(low_fit)}) and "
        f"({number(high)}, {number(high_fit)}) around {number(fused)}, so the verdict scores "
        f"{number(score)}."
    )
