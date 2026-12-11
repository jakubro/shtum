"""Fit the verdict calibration on real labelled columns and write it into the package.

Each training field's top candidate - the verdict, or the first alternate of a field left without
one - pairs its fused score with whether the candidate, counted as its nearest built-in group, is
the field's label. Weighted isotonic regression fits the pairs of each entity, of each top-level
group and of all of them; one with fewer than `MIN_PAIRS` pairs gets no curve and falls back to the
wider one. Real columns - `REAL` - drive the fit, each weighing one; a field of the synthetic sets
counts where its candidate is an entity no real column is labelled with, each synthetic set weighing
one in total over those, and elsewhere only on a curve real columns give `MIN_PAIRS` pairs or more,
above the highest score they reach there. `[fitted_on]` names the sets behind each curve. Verdicts
fused again with the recorded answers of `ADJUDICATOR` - those the answer changed from the
deterministic verdict - on every set and the disputed set's training split are fitted apart the same
way, each weighing one. `--ask URL` asks the model served there each question no answer is recorded
for, and records it. The same data gives the same file.

Usage: python scripts/calibrate.py [--ask URL]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Sequence
from pathlib import Path
from typing import Any

from shtum import FieldVerdict, Scanner, Taxonomy
from shtum.classify import Calibration, calibration_group
from shtum.eval import LabelledField, load_fields
from shtum.extras.llm import LocalModel


# Run by path, sys.path[0] is scripts/, so scripts.progress needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import progress


REPO_ROOT = Path(__file__).resolve().parents[1]
TARGET = REPO_ROOT / "src" / "shtum" / "classify" / "calibration.toml"
VERSION = 5
ADJUDICATOR = "qwen3-4b"
MIN_PAIRS = 50
SYNTHETIC_SEEDS = range(1, 21)
REAL = {
    "sotab:fields-train": ("sotab", "fields-train"),
    "schemapile:fields-train": ("schemapile", "fields-train"),
    "sotab-markup:fields-dev": ("sotab-markup", "fields-dev"),
    "uci:fields-dev": ("uci", "fields-dev"),
    "trl-gittables:fields-dev": ("trl-gittables", "fields-dev"),
}
SYNTHETIC = ("nemotron-pii:fields-train", "synthetic-fields:train")

Pair = tuple[float, float, float, str]
Knots = dict[str, Any]


def isotonic(pairs: Iterable[Sequence[Any]]) -> list[tuple[float, float]]:
    """Knots of the weighted isotonic fit of (score, outcome, weight, ...): both ends of each block.

    Pairs sharing a score to four places are pooled first, so no two knots share a position.
    """

    by_score: dict[float, list[float]] = {}

    for score, outcome, weight, *_ in pairs:
        position = round(score, 4)
        held = by_score.setdefault(position, [position, position, 0.0, 0.0])
        held[2] += outcome * weight
        held[3] += weight

    blocks: list[list[float]] = []

    for score in sorted(by_score):
        blocks.append(list(by_score[score]))

        while len(blocks) > 1 and blocks[-2][2] / blocks[-2][3] >= blocks[-1][2] / blocks[-1][3]:
            last = blocks.pop()
            blocks[-1] = [blocks[-1][0], last[1], blocks[-1][2] + last[2], blocks[-1][3] + last[3]]

    knots = []

    for low, high, outcome, weight in blocks:
        fitted = round(outcome / weight, 4)
        knots += [(low, fitted)] if low == high else [(low, fitted), (high, fitted)]

    return knots


def pairs(
    sets: dict[str, Sequence[LabelledField]],
    classify: Callable[[Sequence[LabelledField]], list[tuple[str, float] | None]],
    built_in: Callable[[str], str],
    *,
    synthetic: Collection[str] = (),
    per_field: bool = False,
) -> dict[str, list[Pair]]:
    """(fused score, correct, weight, set) pairs per entity, per top-level group and under `all`.

    Each pair weighs one, but a set in `synthetic` weighs one in total over its fields whose
    candidate is an entity no field of the sets outside `synthetic` is labelled with, unless
    `per_field`. Its other fields count only on a curve those sets give `MIN_PAIRS` pairs or more,
    above the highest score they reach, each weighing as much as one of the former.
    """

    taxonomy = Taxonomy()
    grouped: dict[str, list[Pair]] = defaultdict(list)
    lent: dict[str, list[Pair]] = defaultdict(list)
    real = {
        item.entity for name, labelled in sets.items() if name not in synthetic for item in labelled
    }

    for name, labelled in sets.items():
        with progress.step(name):
            tops = [
                (item, top)
                for item, top in zip(labelled, classify(labelled), strict=True)
                if top is not None
            ]

        lending = [name in synthetic and built_in(entity) in real for _, (entity, _) in tops]
        own = lending.count(False)

        for (item, (entity, score)), lends in zip(tops, lending, strict=True):
            weight = 1 / own if name in synthetic and not per_field else 1.0
            pair = (score, float(built_in(entity) == item.entity), weight, name)
            held = lent if lends else grouped
            held[entity].append(pair)
            held[f"group:{calibration_group(entity, taxonomy)}"].append(pair)

    for held in (grouped, lent):
        held["all"] = [pair for key in list(held) if key.startswith("group:") for pair in held[key]]

    for key, borrowed in lent.items():
        scores = [score for score, _, _, source in grouped.get(key, ()) if source not in synthetic]

        if len(scores) >= MIN_PAIRS:
            grouped[key] += [pair for pair in borrowed if pair[0] > max(scores)]

    return grouped


def render(knots: Knots, fingerprint: str) -> str:
    """The calibration file: its version, the pairs' fingerprint, the knots and their sources."""

    lines = [
        "# Fitted verdict calibration; written by scripts/calibrate.py, do not edit.",
        "",
        f"version = {VERSION}",
        f'pairs_sha256 = "{fingerprint}"',
        f"all = {_curve(knots['all'])}",
        f"adjudicated = {_curve(knots['adjudicated']['all'])}",
    ]

    tables = (
        ("entities", knots["entities"], knots["sources"]["entities"]),
        ("groups", knots["groups"], knots["sources"]["groups"]),
        (
            "adjudicated_entities",
            knots["adjudicated"]["entities"],
            knots["adjudicated"]["sources"]["entities"],
        ),
        (
            "adjudicated_groups",
            knots["adjudicated"]["groups"],
            knots["adjudicated"]["sources"]["groups"],
        ),
    )

    for table, held, _ in tables:
        lines += ["", f"[{table}]"]
        lines += [f"{key} = {_curve(points)}" for key, points in sorted(held.items())]

    lines += [
        "",
        "[fitted_on]",
        f"all = {_names(knots['sources']['all'])}",
        f"adjudicated = {_names(knots['adjudicated']['sources']['all'])}",
    ]

    for table, held, sources in tables:
        lines += ["", f"[fitted_on.{table}]"]
        lines += [f"{key} = {_names(sources[key])}" for key in sorted(held)]

    return "\n".join(lines) + "\n"


def fit(grouped: dict[str, list[Pair]]) -> Knots:
    """Knots per entity and per group with enough pairs, in separate tables, and over all pairs.

    `sources` mirrors the tables with the sets each curve's pairs came from.
    """

    enough = {key: points for key, points in grouped.items() if len(points) >= MIN_PAIRS}
    entities = {k: p for k, p in enough.items() if k != "all" and not k.startswith("group:")}
    groups = {k.removeprefix("group:"): p for k, p in enough.items() if k.startswith("group:")}

    return {
        "entities": {key: isotonic(points) for key, points in entities.items()},
        "groups": {key: isotonic(points) for key, points in groups.items()},
        "all": isotonic(grouped["all"]),
        "sources": {
            "entities": {key: _sets(points) for key, points in entities.items()},
            "groups": {key: _sets(points) for key, points in groups.items()},
            "all": _sets(grouped["all"]),
        },
    }


def training_sets() -> dict[str, Sequence[LabelledField]]:
    """The real sets of `REAL`, then the synthetic ones of `SYNTHETIC`, by name."""

    from tests.eval._harness import fetch_script
    from tests.eval._synthetic import synthetic_fields

    sets: dict[str, Sequence[LabelledField]] = {
        name: load_fields(fetch_script().cached(*split)) for name, split in REAL.items()
    }
    sets["nemotron-pii:fields-train"] = load_fields(
        fetch_script().cached("nemotron-pii", "fields-train"),
    )
    sets["synthetic-fields:train"] = [f for seed in SYNTHETIC_SEEDS for f in synthetic_fields(seed)]

    return sets


def _curve(points: Sequence[tuple[float, float]]) -> str:
    return f"[{', '.join(f'[{raw}, {fit}]' for raw, fit in points)}]"


def _names(names: Iterable[str]) -> str:
    return "[" + ", ".join(f'"{name}"' for name in names) + "]"


def _sets(points: Iterable[Pair]) -> list[str]:
    return sorted({source for *_, source in points})


def _top_candidates(
    scanner: Scanner,
    plain: Scanner | None = None,
) -> Callable[[Sequence[LabelledField]], list[tuple[str, float] | None]]:
    def classify(labelled: Sequence[LabelledField]) -> list[tuple[str, float] | None]:
        fields = [item.field for item in labelled]
        verdicts = scanner.classify(fields)

        if plain is None:
            return [_top(v) for v in verdicts]

        return [
            _top(v) if _fused_again(v, deterministic) else None
            for v, deterministic in zip(verdicts, plain.classify(fields), strict=True)
        ]

    return classify


def _top(verdict: FieldVerdict) -> tuple[str, float] | None:
    if verdict.entity:
        return (verdict.entity, verdict.score)

    return verdict.alternates[0] if verdict.alternates else None


def _fused_again(verdict: FieldVerdict, deterministic: FieldVerdict) -> bool:
    answered = any(
        s.detector.startswith("llm:") and s.detector != "llm:none" for s in verdict.support
    )

    return answered and (verdict.entity, verdict.score) != (
        deterministic.entity,
        deterministic.score,
    )


if __name__ == "__main__":
    from tests.eval._disputed import disputed_fields
    from tests.eval._harness import built_in_entity
    from tests.eval._replay import Endpoint, write

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--ask",
        metavar="URL",
        help="ask the model served at URL what is unrecorded",
    )
    arguments = parser.parse_args()
    fused = Scanner()
    fused._calibration = Calibration()
    training = training_sets()

    with progress.run("calibrate", tuple(training)):
        grouped = pairs(training, _top_candidates(fused), built_in_entity, synthetic=SYNTHETIC)

    knots = fit(grouped)
    main = Calibration(
        entities={key: tuple(points) for key, points in knots["entities"].items()},
        groups={key: tuple(points) for key, points in knots["groups"].items()},
        pooled=tuple(knots["all"]),
    )
    deterministic = Scanner()
    deterministic._calibration = main

    with Endpoint(ADJUDICATOR, upstream=arguments.ask) as endpoint:
        judged = Scanner(
            adjudicator=LocalModel(endpoint.url, ADJUDICATOR, limit=None, timeout=1800.0),
        )
        judged._calibration = main
        judged._adjudicated = Calibration()
        adjudicating = {**training, "disputed-fields:train": disputed_fields("train")}

        with progress.run("calibrate-adjudicated", tuple(adjudicating)):
            adjudicated = pairs(
                adjudicating,
                _top_candidates(judged, deterministic),
                built_in_entity,
                per_field=True,
            )

    write(ADJUDICATOR, endpoint.recorded)

    if endpoint.missing:
        raise SystemExit(
            f"{len(endpoint.missing)} questions have no recorded answer: run again with --ask URL",
        )

    fingerprint = hashlib.sha256(
        json.dumps([grouped, adjudicated], sort_keys=True).encode(),
    ).hexdigest()
    knots["adjudicated"] = fit(adjudicated)
    TARGET.write_text(render(knots, fingerprint), encoding="utf-8")
    print({group: len(points) for group, points in sorted(grouped.items())})
    print({group: len(points) for group, points in sorted(adjudicated.items())})
