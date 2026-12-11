"""Fit how much each kind of evidence counts toward each entity and write it into the package.

Every candidate `shtum.classify.evidence` weighs on a training field - the sets `calibrate.py`
fits its curves on, weighed the same way - pairs its amount of each kind of evidence with whether
the candidate, counted as its nearest built-in entity, is the field's label. A least-squares fit
with no intercept, every weight at least 0 and a lowering's at most 0, gives the weights of all
pairs, then of each top-level group and of each entity with at least `MIN_PAIRS` pairs and
`MIN_POSITIVE` labelled ones, each drawn towards the wider fit. `--without KIND` fixes that
kind's weights at 0. The same data gives the same file.

Usage: python scripts/fit_weights.py [--without KIND]
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from types import ModuleType
from unittest import mock

import shtum.scanner
from shtum import Field, FieldVerdict, Finding, Scanner, Signal, Taxonomy
from shtum.classify import KINDS, Calibration, Weights, calibration_group, evidence
from shtum.eval import LabelledField


# Run by path, sys.path[0] is scripts/, so scripts.progress needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import progress


REPO_ROOT = Path(__file__).resolve().parents[1]
TARGET = REPO_ROOT / "src" / "shtum" / "classify" / "weights.toml"
VERSION = 1
MIN_PAIRS = 50
MIN_POSITIVE = 5
ROUNDS = 200
TOLERANCE = 1e-6
SHRINK = 50.0

Pair = tuple[tuple[float, ...], float, float, str]


def pairs(
    sets: dict[str, Sequence[LabelledField]],
    built_in: Callable[[str], str],
) -> dict[str, list[Pair]]:
    """(amounts, correct, weight, set) per entity, per top-level group under `group:`, and `all`."""

    taxonomy = Taxonomy()
    grouped: dict[str, list[Pair]] = defaultdict(list)
    synthetic = _calibrate_script().SYNTHETIC
    real = {
        item.entity for name, labelled in sets.items() if name not in synthetic for item in labelled
    }

    for name, labelled in sets.items():
        with progress.step(name):
            held = [
                (item, entity, amounts)
                for item, weighed in zip(labelled, _evidence(labelled), strict=True)
                for entity, amounts in weighed.items()
                if not (name in synthetic and built_in(entity) in real)
            ]

        for item, entity, amounts in held:
            weight = 1 / len(held) if name in synthetic else 1.0
            pair = (
                tuple(amounts[kind] for kind in KINDS),
                float(built_in(entity) == item.entity),
                weight,
                name,
            )
            grouped[entity].append(pair)
            grouped[f"group:{calibration_group(entity, taxonomy)}"].append(pair)
            grouped["all"].append(pair)

    return grouped


def fit(points: Sequence[Pair], start: Sequence[float], fixed: Iterable[int] = ()) -> list[float]:
    """Least-squares weights by coordinate descent from `start`, each of its kind's sign.

    Each weight is drawn towards its start as strongly as `SHRINK` pairs would draw it. A weight
    at an index of `fixed` keeps its start.
    """

    weights = list(start)
    frozen = set(fixed)
    lowers = KINDS.index("lowers")
    residuals = [y - _predicted(weights, x) for x, y, _, _ in points]

    for _ in range(ROUNDS):
        moved = 0.0

        for index in range(len(KINDS)):
            if index in frozen:
                continue

            denominator = sum(w * x[index] ** 2 for x, _, w, _ in points) + SHRINK
            step = sum(w * x[index] * r for (x, _, w, _), r in zip(points, residuals, strict=True))
            pull = SHRINK * (start[index] - weights[index])
            best = weights[index] + (step + pull) / denominator
            best = min(best, 0.0) if index == lowers else max(best, 0.0)
            change = best - weights[index]

            if change:
                weights[index] = best
                residuals = [
                    r - change * x[index] for (x, *_), r in zip(points, residuals, strict=True)
                ]
                moved = max(moved, abs(change))

        if moved < TOLERANCE:
            break

    return [round(weight, 4) for weight in weights]


def render(fitted: dict[str, list[float]], sources: dict[str, list[str]]) -> str:
    """The weights file: its version, the pooled weights, per group and per entity, and sources."""

    lines = [
        "# Fitted evidence weights; written by scripts/fit_weights.py, do not edit.",
        "",
        f"version = {VERSION}",
        f"all = {_table(fitted['all'])}",
        "",
        "[groups]",
    ]
    lines += [
        f"{key.removeprefix('group:')} = {_table(fitted[key])}"
        for key in sorted(fitted)
        if key.startswith("group:")
    ]
    lines += ["", "[entities]"]
    lines += [
        f"{key} = {_table(fitted[key])}"
        for key in sorted(fitted)
        if key != "all" and not key.startswith("group:")
    ]
    lines += ["", "[fitted_on]", f"all = {_names(sources['all'])}", "", "[fitted_on.groups]"]
    lines += [
        f"{key.removeprefix('group:')} = {_names(sources[key])}"
        for key in sorted(fitted)
        if key.startswith("group:")
    ]
    lines += ["", "[fitted_on.entities]"]
    lines += [
        f"{key} = {_names(sources[key])}"
        for key in sorted(fitted)
        if key != "all" and not key.startswith("group:")
    ]

    return "\n".join(lines) + "\n"


def fitted_weights(
    grouped: dict[str, list[Pair]],
    fixed: Iterable[int] = (),
) -> tuple[dict[str, list[float]], dict[str, list[str]]]:
    """Weights of `all`, each group and each entity with enough pairs, with their sources."""

    held = list(fixed)
    start = [
        0.0 if index in held else (-1.0 if kind == "lowers" else 1.0)
        for index, kind in enumerate(KINDS)
    ]
    fitted = {"all": fit(grouped["all"], start, held)}
    taxonomy = Taxonomy()

    for key in sorted(k for k in grouped if k.startswith("group:")):
        if _enough(grouped[key]):
            fitted[key] = fit(grouped[key], fitted["all"], held)

    for key in sorted(k for k in grouped if k != "all" and not k.startswith("group:")):
        if _enough(grouped[key]):
            wider = fitted.get(f"group:{calibration_group(key, taxonomy)}", fitted["all"])
            fitted[key] = fit(grouped[key], wider, held)

    sources = {key: sorted({name for *_, name in grouped[key]}) for key in fitted}

    return fitted, sources


def _evidence(labelled: Sequence[LabelledField]) -> list[dict[str, dict[str, float]]]:
    seen: list[dict[str, dict[str, float]]] = []
    original = shtum.scanner.fuse

    def spy(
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
        seen.append(evidence(target, signals, findings, taxonomy))

        return original(
            target,
            signals,
            findings,
            taxonomy,
            depth,
            calibration,
            picked=picked,
            weights=weights,
        )

    scanner = Scanner()
    scanner._calibration = Calibration()

    with mock.patch.object(shtum.scanner, "fuse", spy):
        scanner.classify([item.field for item in labelled])

    assert len(seen) == len(labelled)

    return seen


def _calibrate_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "calibrate",
        Path(__file__).with_name("calibrate.py"),
    )
    assert spec is not None and spec.loader is not None
    module = sys.modules.get(spec.name)

    if module is None:
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)

    return module


def _predicted(weights: Sequence[float], amounts: Sequence[float]) -> float:
    return sum(w * x for w, x in zip(weights, amounts, strict=True))


def _enough(points: Sequence[Pair]) -> bool:
    return len(points) >= MIN_PAIRS and sum(1 for _, y, _, _ in points if y) >= MIN_POSITIVE


def _table(weights: Sequence[float]) -> str:
    return "{" + ", ".join(f"{kind} = {w}" for kind, w in zip(KINDS, weights, strict=True)) + "}"


def _names(names: Iterable[str]) -> str:
    return "[" + ", ".join(f'"{name}"' for name in names) + "]"


if __name__ == "__main__":
    from tests.eval._harness import built_in_entity

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--without", choices=KINDS, action="append", default=[])
    arguments = parser.parse_args()
    training = _calibrate_script().training_sets()

    with progress.run("fit_weights", tuple(training)):
        grouped = pairs(training, built_in_entity)

    fitted, sources = fitted_weights(grouped, [KINDS.index(kind) for kind in arguments.without])
    Weights(
        entities={
            k: dict(zip(KINDS, w, strict=True))
            for k, w in fitted.items()
            if k != "all" and not k.startswith("group:")
        },
        groups={
            k.removeprefix("group:"): dict(zip(KINDS, w, strict=True))
            for k, w in fitted.items()
            if k.startswith("group:")
        },
        pooled=dict(zip(KINDS, fitted["all"], strict=True)),
    )
    TARGET.write_text(render(fitted, sources), encoding="utf-8")
    print({key: len(points) for key, points in sorted(grouped.items()) if key in fitted})
