"""The numbers page's worked examples: real columns run through the scanner and the fitted files."""

from __future__ import annotations

from collections.abc import Sequence
from itertools import pairwise

from shtum import Field, FieldDetector, FieldVerdict, Scanner, Signal, Taxonomy
from shtum.classify import Calibration, Weights, evidence_kind
from .fixed import constant
from .tables import code, number, table


SCANNER = Scanner()
TAXONOMY = Taxonomy()
WEIGHTS = Weights.shipped()
CALIBRATION = Calibration.shipped()

CUSTOMERS = (
    Field(("crm", "customers", "email"), ("ana.ruiz@example.com", "li.wei@example.org")),
    Field(("crm", "customers", "first_name"), ("Ana", "Li")),
    Field(("crm", "customers", "plan"), ("pro", "free")),
)


def sums() -> str:
    """Return the sums of two columns' evidence and how each sum reads off its curve."""

    verdicts = SCANNER.classify(CUSTOMERS)

    return "\n\n".join(
        _sum(CUSTOMERS[index], [f for f in CUSTOMERS if f is not CUSTOMERS[index]], verdicts[index])
        for index in (1, 0)
    )


def siblings() -> str:
    """Return a bare `name` column's fused and calibrated score beside no, one and two siblings."""

    name = Field(("shop", "contacts", "name"), ("Ana Ruiz", "Li Wei"))
    email = Field(("shop", "contacts", "email"), ("ana.ruiz@example.com",))
    phone = Field(("shop", "contacts", "phone"), ("+44 20 7946 0958",))
    threshold = constant("shtum.classify", "_THRESHOLD")
    weighs = WEIGHTS.of("person_name", TAXONOMY)
    chain = {"person_name", *TAXONOMY.ancestors("person_name")}
    rows = []

    for beside in ((), (email,), (email, phone)):
        verdict = SCANNER.classify([name, *beside])[0]
        signals = [s for s in _signals(name, beside) if s.entity in chain]
        fused = round(sum(round(weighs[evidence_kind(s)] * abs(s.score), 4) for s in signals), 4)
        calibrated = CALIBRATION.score("person_name", fused, TAXONOMY)

        assert (verdict.entity == "person_name") == (calibrated >= threshold)

        rows.append(
            (
                code(f.path[-1] for f in beside) or "none",
                number(fused),
                number(calibrated),
                f"`{verdict.entity}`" if verdict.entity else "none",
            ),
        )

    return table(["Siblings beside `name`", "Fused score", "Calibrated score", "Verdict"], rows)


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


def _sum(target: Field, beside: Sequence[Field], verdict: FieldVerdict) -> str:
    entity = verdict.entity

    assert entity is not None

    weighs = WEIGHTS.of(entity, TAXONOMY)
    signals = {signal.detail: signal for signal in _signals(target, beside)}
    distinct = len(dict.fromkeys(target.values))
    rows = []
    fused = 0.0

    for piece in verdict.support:
        if piece.share is None:
            signal = signals[piece.detail or ""]
            kind, amount = evidence_kind(signal), abs(signal.score)
            read = f"`{piece.detail}`"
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

        contribution = round(weighs[kind] * amount, 4)

        assert abs(contribution - piece.contribution) < 1e-9

        fused = round(fused + contribution, 4)
        rows.append(
            (
                f"`{piece.detector}`",
                read,
                number(amount),
                f"`{kind}`",
                number(weighs[kind]),
                number(contribution),
            ),
        )

    rows.append(("Fused score", "", "", "", "", number(fused)))

    assert abs(CALIBRATION.score(entity, fused, TAXONOMY) - verdict.score) < 1e-9

    return "\n\n".join(
        [
            (
                f"`{target.path[-1]}` holds {code(map(str, target.values))}, beside "
                f"{code(f.path[-1] for f in beside)}."
            ),
            table(
                ["Evidence", "What was read", "Amount", "Kind", "Weight", "Weight times amount"],
                rows,
            ),
            _reading(entity, fused, verdict.score),
        ],
    )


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
