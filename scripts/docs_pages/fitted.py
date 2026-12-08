"""The fitted files as tables: evidence weights, calibration curves and the type kinds."""

from __future__ import annotations

import tomllib
from collections.abc import Mapping, Sequence
from importlib import resources
from typing import Any

from shtum.classify import KINDS
from .tables import code, number, table


def fit_settings() -> str:
    """Return the settings the weight fit and the calibration fit run with."""

    from scripts import calibrate, fit_weights

    rows = [
        (
            "Weights",
            "pairs drawing a weight towards the wider fit",
            number(fit_weights.SHRINK),
            "Each weight is drawn towards the fit one level wider as strongly as this many pairs would draw it",
        ),
        (
            "Weights",
            "pairs for an entity of its own",
            number(fit_weights.MIN_PAIRS),
            (
                "An entity or group gets weights of its own only from this many pairs, and from "
                f"{number(fit_weights.MIN_POSITIVE)} of them labelled correct"
            ),
        ),
        (
            "Weights",
            "rounds",
            number(fit_weights.ROUNDS),
            "The most rounds of coordinate descent a fit runs; it stops earlier once no weight moves",
        ),
        (
            "Calibration",
            "pairs for a curve of its own",
            number(calibrate.MIN_PAIRS),
            "An entity or group gets a curve of its own only from this many pairs; with fewer it reads the wider curve",
        ),
        (
            "Calibration",
            "seeds of the generated tables",
            number(len(calibrate.SYNTHETIC_SEEDS)),
            "The generated tables of the synthetic training set come from this many seeds",
        ),
    ]

    return table(["Fit", "Setting", "Value", "Meaning"], rows)


def weights() -> str:
    """Return every fitted weight: pooled, per top-level group and per entity."""

    data = _read("weights.toml")
    rows = [("pooled", "every field", *_weights(data["all"]))]
    rows += [("group", f"`{name}`", *_weights(weighs)) for name, weighs in data["groups"].items()]
    rows += [
        ("entity", f"`{name}`", *_weights(weighs)) for name, weighs in data["entities"].items()
    ]

    return table(["Level", "For", *map("`{}`".format, KINDS)], rows)


def weight_sets() -> str:
    """Return the labelled sets each row of the weights was fitted on."""

    data = _read("weights.toml")["fitted_on"]
    rows = [("pooled", "every field", code(data["all"]))]
    rows += [("group", f"`{name}`", code(sets)) for name, sets in data["groups"].items()]
    rows += [("entity", f"`{name}`", code(sets)) for name, sets in data["entities"].items()]

    return table(["Level", "For", "Fitted on"], rows)


def curves() -> str:
    """Return every calibration curve with its knots' range and the sets it was fitted on."""

    rows = [
        (
            verdicts,
            level,
            name,
            str(len(points)),
            f"{number(points[0][0])} to {number(points[-1][0])}",
            f"{number(min(p for _, p in points))} to {number(max(p for _, p in points))}",
            code(held),
        )
        for verdicts, level, name, points, held in _curves(_read("calibration.toml"))
    ]

    return table(
        ["Verdicts", "Level", "For", "Knots", "Fused score", "Precision", "Fitted on"],
        rows,
    )


def knots() -> str:
    """Return every knot of every curve inside a folded block."""

    rows = [
        (
            verdicts,
            level,
            name,
            ", ".join(f"{number(raw)} -> {number(fitted)}" for raw, fitted in points),
        )
        for verdicts, level, name, points, _ in _curves(_read("calibration.toml"))
    ]
    lines = [
        "<details>",
        "<summary>Every knot of every curve</summary>",
        "",
        table(["Verdicts", "Level", "For", "Knots, as fused score -> precision"], rows),
        "",
        "</details>",
    ]

    return "\n".join(lines)


def kinds() -> str:
    """Return what each kind of field may hold, and the categories a coded field may also hold."""

    data = _read("kinds.toml")
    rows = [
        (
            f"`{kind}`",
            code(data["hints"][kind]),
            code(held) if held else "nothing but the categories below",
        )
        for kind, held in data["allows"].items()
    ]
    categories = data["categories"]

    return "\n\n".join(
        [
            table(["Kind", "Type names that give it", "Entities and groups it may hold"], rows),
            (
                "A boolean field, or an integer field of at most "
                f"{number(categories['codes'])} distinct values, may also hold "
                f"{code(categories['entities'])}."
            ),
        ],
    )


def _read(name: str) -> dict[str, Any]:
    return tomllib.loads(
        resources.files("shtum.classify").joinpath(name).read_text(encoding="utf-8"),
    )


def _weights(weighs: Mapping[str, float]) -> list[str]:
    return [number(weighs[kind]) for kind in KINDS]


def _curves(
    data: Mapping[str, Any],
) -> list[tuple[str, str, str, Sequence[Sequence[float]], Sequence[str]]]:
    sets = data["fitted_on"]
    found = []

    for verdicts, pooled, groups, entities in (
        ("ordinary", "all", "groups", "entities"),
        ("adjudicated", "adjudicated", "adjudicated_groups", "adjudicated_entities"),
    ):
        found.append((verdicts, "pooled", "every field", data[pooled], sets[pooled]))
        found += [
            (verdicts, "group", f"`{name}`", points, sets[groups][name])
            for name, points in data[groups].items()
        ]
        found += [
            (verdicts, "entity", f"`{name}`", points, sets[entities][name])
            for name, points in data[entities].items()
        ]

    return found
