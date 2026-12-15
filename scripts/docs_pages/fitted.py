"""The fitted files as tables: evidence weights, calibration curves and the type kinds."""

from __future__ import annotations

import tomllib
from collections.abc import Callable, Mapping, Sequence
from importlib import resources
from typing import Any

from shtum import Taxonomy
from shtum.classify import KINDS, Calibration
from shtum.classify.calibration import calibration_group
from . import census, curve_charts, weights_chart
from .fixed import constant
from .tables import code, exact, figure, span, table


FIT_SETTINGS = {
    ("fit_weights", "SHRINK"),
    ("fit_weights", "MIN_PAIRS"),
    ("fit_weights", "MIN_POSITIVE"),
    ("fit_weights", "ROUNDS"),
    ("fit_weights", "TOLERANCE"),
    ("calibrate", "MIN_PAIRS"),
    ("calibrate", "SYNTHETIC_SEEDS"),
    ("fit_weights", "VERSION"),
    ("calibrate", "VERSION"),
}
TAXONOMY = Taxonomy()
_LEVELS = ("pooled", "group", "entity")
WEIGHTS_CHART = "how-it-works/numbers-weights.svg"
WEIGHTS_TITLE = "The fitted weight of each kind of evidence, for every fit"
CURVES_CHART = "how-it-works/numbers-curves.svg"
CURVES_TITLE = (
    "Calibration curves: the precision a fused score reads, for every entity, group and the pool"
)


def fit_settings() -> str:
    """Return the settings the weight fit and the calibration fit run with."""

    from scripts import calibrate, fit_weights

    if unlisted := census.script_constants("fit_weights", "calibrate") - FIT_SETTINGS:
        raise SystemExit(f"fit settings on no row of the numbers page: {sorted(unlisted)}")

    rows = [
        (
            "Weights",
            "pairs drawing a weight towards the wider fit",
            exact(fit_weights.SHRINK),
            "Each weight is drawn towards the fit one level wider as strongly as this many pairs would draw it",
        ),
        (
            "Weights",
            "pairs for an entity of its own",
            exact(fit_weights.MIN_PAIRS),
            (
                "An entity or group gets weights of its own only from this many pairs, and from "
                f"{exact(fit_weights.MIN_POSITIVE)} of them labelled correct"
            ),
        ),
        (
            "Weights",
            "rounds",
            exact(fit_weights.ROUNDS),
            "The most rounds of coordinate descent a fit runs",
        ),
        (
            "Weights",
            "tolerance",
            exact(fit_weights.TOLERANCE),
            "The fit stops before its last round once no weight moves by as much as this in a round",
        ),
        (
            "Calibration",
            "pairs for a curve of its own",
            exact(calibrate.MIN_PAIRS),
            "An entity or group gets a curve of its own only from this many pairs; with fewer it reads the wider curve",
        ),
        (
            "Calibration",
            "seeds of the generated tables",
            span(calibrate.SYNTHETIC_SEEDS),
            "The synthetic training set holds the generated tables of each seed in this range",
        ),
        (
            "Weights",
            "file version",
            exact(fit_weights.VERSION),
            "The version the fit writes into the weights file it rewrites; it moves no verdict",
        ),
        (
            "Weights",
            "version in the shipped file",
            exact(_read("weights.toml")["version"]),
            "The version `weights.toml` carries; it moves no verdict",
        ),
        (
            "Calibration",
            "file version",
            exact(calibrate.VERSION),
            "The version the fit writes into the calibration file it rewrites; it moves no verdict",
        ),
        (
            "Calibration",
            "version in the shipped file",
            exact(_read("calibration.toml")["version"]),
            "The version `calibration.toml` carries; it moves no verdict",
        ),
    ]

    return table(["Fit", "Setting", "Value", "Meaning"], rows)


def weights() -> str:
    """Return the weights chart and, folded beneath, every fitted weight: pooled, group, entity."""

    data = _read("weights.toml")
    rows = [("pooled", "every field", *_weights(data["all"]))]
    rows += [("group", f"`{name}`", *_weights(weighs)) for name, weighs in data["groups"].items()]
    rows += [
        ("entity", f"`{name}`", *_weights(weighs)) for name, weighs in data["entities"].items()
    ]
    body = table(["Level", "For", *map("`{}`".format, KINDS)], rows)

    return figure(
        WEIGHTS_TITLE,
        WEIGHTS_CHART.rpartition("/")[2],
        "The figures the chart draws",
        body,
    )


def weights_figure() -> str:
    """Return the SVG of every fitted weight, a panel per kind of evidence."""

    data = _read("weights.toml")
    rows = [weights_chart.Row("pooled", "every field", data["all"])]
    rows += [
        weights_chart.Row("group", f"{name} (group)", weighs)
        for name, weighs in data["groups"].items()
    ]
    rows += [weights_chart.Row("entity", name, weighs) for name, weighs in data["entities"].items()]

    return weights_chart.chart(rows, KINDS, WEIGHTS_TITLE)


def weight_sets() -> str:
    """Return the labelled sets each row of the weights was fitted on."""

    data = _read("weights.toml")["fitted_on"]
    rows = [("pooled", "every field", code(data["all"]))]
    rows += [("group", f"`{name}`", code(sets)) for name, sets in data["groups"].items()]
    rows += [("entity", f"`{name}`", code(sets)) for name, sets in data["entities"].items()]

    return table(["Level", "For", "Fitted on"], rows)


def curves() -> str:
    """Return the curves chart and, folded beneath it, each curve's knots' range and fitted sets."""

    rows = [
        (
            verdicts,
            level,
            name,
            str(len(points)),
            f"{exact(points[0][0])} to {exact(points[-1][0])}",
            f"{exact(min(p for _, p in points))} to {exact(max(p for _, p in points))}",
            code(held),
        )
        for verdicts, level, name, points, held in _curves(_read("calibration.toml"))
    ]
    body = table(
        ["Verdicts", "Level", "For", "Knots", "Fused score", "Precision", "Fitted on"],
        rows,
    )

    return figure(
        CURVES_TITLE,
        CURVES_CHART.rpartition("/")[2],
        "The sets each curve was fitted on",
        body,
    )


def curves_figure() -> str:
    """Return the SVG of every calibration curve, a panel per entity, group and the pooled curve."""

    shipped = Calibration.shipped()
    found: dict[tuple[int, str], list[curve_charts.Line]] = {}

    for verdicts, level, name, points, held in _curves(_read("calibration.toml")):
        key = name.strip("`")
        family = shipped if verdicts == "ordinary" else shipped.adjudication()
        read, wider = _reader(family, level, key)
        line = curve_charts.Line(
            verdicts,
            [(float(raw), float(fitted)) for raw, fitted in points],
            read,
            wider,
            held,
        )
        found.setdefault((_LEVELS.index(level), key), []).append(line)

    panels = [
        curve_charts.Panel(_panel_title(_LEVELS[rank], key), lines)
        for (rank, key), lines in sorted(found.items())
    ]

    return curve_charts.calibration_chart(
        panels,
        constant("shtum.classify", "_THRESHOLD"),
        CURVES_TITLE,
    )


def knots() -> str:
    """Return every knot of every curve inside a folded block."""

    rows = [
        (
            verdicts,
            level,
            name,
            ", ".join(f"{exact(raw)} -> {exact(fitted)}" for raw, fitted in points),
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
                f"{exact(categories['codes'])} distinct values, may also hold "
                f"{code(categories['entities'])}."
            ),
        ],
    )


def _read(name: str) -> dict[str, Any]:
    return tomllib.loads(
        resources.files("shtum.classify").joinpath(name).read_text(encoding="utf-8"),
    )


def _reader(
    family: Calibration,
    level: str,
    key: str,
) -> tuple[Callable[[float], float], list[float]]:
    if level == "pooled":
        alone, probe, wider = Calibration(pooled=family.pooled), "person_name", ()
    elif level == "group":
        alone = Calibration(groups=family.groups, pooled=family.pooled)
        probe, wider = key, family.pooled
    else:
        alone = Calibration(
            entities={key: family.entities[key]},
            groups=family.groups,
            pooled=family.pooled,
        )
        group = family.groups.get(calibration_group(key, TAXONOMY), ())
        probe, wider = key, (*group, *family.pooled)

    return (lambda raw: alone.score(probe, raw, TAXONOMY)), [raw for raw, _ in wider]


def _panel_title(level: str, key: str) -> str:
    return {"pooled": "every field", "group": f"{key} (group)"}.get(level, key)


def _weights(weighs: Mapping[str, float]) -> list[str]:
    return [exact(weighs[kind]) for kind in KINDS]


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
