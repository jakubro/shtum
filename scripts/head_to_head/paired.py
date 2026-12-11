"""Paired tests of shtum against each other tool on the items both ran on: McNemar's exact test, Holm's correction."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from fractions import Fraction
from math import comb
from typing import Any

from .rows import NER, SHTUM, Outcomes


ALPHA = 0.05


def paired_tests(outcomes: Mapping[str, Outcomes]) -> list[dict[str, Any]]:
    """Return one test of shtum against each other tool on each dataset and measure, Holm-adjusted over all.

    `outcomes` holds, per dataset, each measure's per-item right flags by scanner, shtum's among them. shtum with
    the NER extra is not a tool compared with shtum.
    """

    tests: list[dict[str, Any]] = []
    values: list[float] = []

    for dataset, measures in outcomes.items():
        for measure, scanners in measures.items():
            for scanner, right in scanners.items():
                if scanner in (SHTUM, NER):
                    continue

                shtum_only, other_only = _discordant(scanners[SHTUM], right)
                values.append(mcnemar(shtum_only, other_only))
                tests.append(
                    {
                        "dataset": dataset,
                        "measure": measure,
                        "scanner": scanner,
                        "items": len(right),
                        "shtum_only": shtum_only,
                        "other_only": other_only,
                        "p": values[-1],
                    },
                )

    for test, adjusted in zip(tests, holm(values), strict=True):
        test["adjusted_p"] = adjusted
        test["favours"] = _favours(test)
        test["supported"] = adjusted < ALPHA

    return tests


def mcnemar(shtum_only: int, other_only: int) -> float:
    """Return the two-sided exact p-value of `shtum_only` against `other_only` discordant items under a fair coin."""

    total = shtum_only + other_only

    if not total:
        return 1.0

    tail = sum(comb(total, k) for k in range(min(shtum_only, other_only) + 1))

    return float(min(Fraction(1), Fraction(2 * tail, 2**total)))


def holm(values: Sequence[float]) -> list[float]:
    """Return Holm's step-down adjustment of the p-values `values`, in their order."""

    order = sorted(range(len(values)), key=lambda index: values[index])
    adjusted = [0.0] * len(values)
    running = 0.0

    for rank, index in enumerate(order):
        running = max(running, min(1.0, (len(values) - rank) * values[index]))
        adjusted[index] = running

    return adjusted


def _discordant(shtum: Sequence[bool], other: Sequence[bool]) -> tuple[int, int]:
    pairs = list(zip(shtum, other, strict=True))

    return (
        sum(1 for first, second in pairs if first and not second),
        sum(1 for first, second in pairs if second and not first),
    )


def _favours(test: Mapping[str, Any]) -> str:
    if test["shtum_only"] == test["other_only"]:
        return "neither"

    return SHTUM if test["shtum_only"] > test["other_only"] else test["scanner"]
