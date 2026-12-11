"""Record a local model's answers for the evaluation, and measure the rule that picks what to ask.

`record URL MODEL` asks the model served at URL every question any setting of `SETTINGS` puts to an
adjudicator on the evaluation's fields - every split, or the hold-out with `--holdout` - and adds
the answers to `tests/eval/adjudicated.tsv` under MODEL, a label of `tests/eval/_replay.MODELS`.
`sweep MODEL` replays those answers over the training splits and prints, for each setting and then
for each weight of the pick's signal, how many fields were asked and the micro precision and recall,
by two-fold cross-validation with the adjudicated curves fitted on the other fold.

Usage: python scripts/adjudicate.py record URL MODEL [--holdout] | sweep MODEL
"""

from __future__ import annotations

import argparse
import importlib.util
import itertools
import sys
import zlib
from collections.abc import Callable, Generator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import ModuleType

import shtum.classify
from shtum import Field, FieldVerdict
from shtum.classify import Calibration
from shtum.eval import LabelledField, score_fields
from shtum.extras.llm import LocalModel


# Run by path, sys.path[0] is scripts/, so scripts.recording needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import progress
from scripts.recording.questions import Question, Questions
from scripts.recording.rescanning import Rescanning


SETTINGS = list(
    itertools.product((0.3, 0.4, 0.5), (0.2, 0.3, 0.4), (0.2, 0.3, 0.4), (0.05, 0.1, 0.2)),
)
WEIGHTS = (0.5, 0.7, 0.9, 1.0)
WORKERS = 4
TIMEOUT = 1800.0
_ASKING = "asking the model"
_UNADJUDICATED = "without adjudication"


@contextmanager
def selection(
    named: float,
    valued: float,
    rival: float,
    margin: float,
) -> Generator[None, None, None]:
    """Put fields to an adjudicator under these thresholds for the duration of the block."""

    names = ("_NAMED", "_VALUED", "_RIVAL", "_MARGIN")
    held = [getattr(shtum.classify, name) for name in names]

    for name, value in zip(names, (named, valued, rival, margin), strict=True):
        setattr(shtum.classify, name, value)

    try:
        yield
    finally:
        for name, value in zip(names, held, strict=True):
            setattr(shtum.classify, name, value)


def record(url: str, model: str, *, holdout_only: bool) -> None:
    """Ask every distinct question of every setting, recording the answers under `model`."""

    from tests.eval._replay import Endpoint, write

    questions: dict[Question, tuple[Field, list[Field], tuple[str, ...]]] = {}
    sets = _holdout_sets() if holdout_only else {**_holdout_sets(), **_training_sets()}

    with progress.run("adjudicate-record", (*sets, _ASKING)):
        for name, labelled in sets.items():
            with progress.step(name):
                fields = [item.field for item in labelled]
                scanner = Rescanning()

                for setting in SETTINGS:
                    asker = Questions()
                    scanner._adjudicator = asker

                    with selection(*setting):
                        scanner.classify(fields)

                    questions |= asker.asked

        print(f"{len(questions)} distinct questions", flush=True)

        with Endpoint(model, upstream=url) as endpoint, progress.step(_ASKING):

            def ask(question: tuple[Field, list[Field], tuple[str, ...]]) -> None:
                LocalModel(endpoint.url, model, limit=None, timeout=TIMEOUT).settle(*question)

            try:
                with ThreadPoolExecutor(WORKERS) as pool:
                    for done, _ in enumerate(pool.map(ask, questions.values()), 1):
                        if done % 100 == 0:
                            write(model, endpoint.recorded)
                            print(
                                f"{done} of {len(questions)} asked, {len(endpoint.recorded)} new",
                                flush=True,
                            )
            finally:
                write(model, endpoint.recorded)

    print(f"{len(endpoint.recorded)} answers recorded under {model}")


def sweep(model: str) -> None:
    """Print the fields asked and micro precision and recall per setting and per weight.

    Each is measured by two-fold cross-validation on the training splits: the adjudicated curves
    are fitted on one fold, as `scripts/calibrate.py` fits them, and the verdicts read on the other,
    both ways. A fold holds whole tables, the disputed set's by seed.
    """

    from tests.eval._replay import Endpoint

    folds = _folds(_training_sets())
    scanners = {(index, name): Rescanning() for index, fold in enumerate(folds) for name in fold}

    rows = (_UNADJUDICATED, *map(str, SETTINGS), *(f"weight {w}" for w in WEIGHTS))

    with Endpoint(model) as endpoint, progress.run("adjudicate-sweep", rows):

        def adjudicator() -> LocalModel:
            return LocalModel(endpoint.url, model, limit=None)

        print("setting (named, valued, rival, margin) | asked | all P R | disputed P R")

        with progress.step(_UNADJUDICATED):
            print(f"{_UNADJUDICATED} | {_crossed(folds, scanners, lambda: None)}", flush=True)

        for setting in SETTINGS:
            with selection(*setting), progress.step(str(setting)):
                print(f"{setting} | {_crossed(folds, scanners, adjudicator)}", flush=True)

        print("weight of the pick | asked | all P R | disputed P R")
        held = shtum.classify._CHOSEN

        for weight in WEIGHTS:
            _weigh(weight)

            with progress.step(f"weight {weight}"):
                print(f"{weight} | {_crossed(folds, scanners, adjudicator)}", flush=True)

        _weigh(held)

    if endpoint.missing:
        print(f"{len(endpoint.missing)} questions had no recorded answer")


def _folds(sets: dict[str, Sequence[LabelledField]]) -> list[dict[str, list[LabelledField]]]:
    def fold(name: str, item: LabelledField) -> int:
        if name.startswith("disputed-fields"):
            return int(item.field.path[0].removeprefix("site")) % 2

        return zlib.crc32(".".join(item.field.path[:-1]).encode()) % 2

    return [
        {
            name: [item for item in items if fold(name, item) == index]
            for name, items in sets.items()
        }
        for index in (0, 1)
    ]


def _crossed(
    folds: list[dict[str, list[LabelledField]]],
    scanners: dict[tuple[int, str], Rescanning],
    adjudicator: Callable[[], LocalModel | None],
) -> str:
    asked = 0
    totals = {"all": [0, 0, 0], "disputed": [0, 0, 0]}

    for tested in (0, 1):
        fitted = _fitted(folds[1 - tested], scanners, 1 - tested, adjudicator)

        for name, labelled in folds[tested].items():
            model = adjudicator()
            scanner = scanners[(tested, name)]
            scanner._adjudicator = model
            scanner._adjudicated = fitted
            counts = _counts(labelled, scanner.classify([item.field for item in labelled]))
            asked += model.asked if model else 0

            for key in ("all", "disputed") if name.startswith("disputed-fields") else ("all",):
                totals[key] = [
                    held + count for held, count in zip(totals[key], counts, strict=True)
                ]

    shown = [
        f"{key} {correct / predicted:.4f} {correct / support:.4f}"
        for key, (correct, predicted, support) in totals.items()
    ]

    return f"{asked} | {' | '.join(shown)}"


def _fitted(
    fold: dict[str, list[LabelledField]],
    scanners: dict[tuple[int, str], Rescanning],
    index: int,
    adjudicator: Callable[[], LocalModel | None],
) -> Calibration:
    from tests.eval._harness import built_in_entity

    calibrate = _calibrate_script()
    names = {id(items): name for name, items in fold.items()}

    def tops(labelled: Sequence[LabelledField]) -> list[tuple[str, float] | None]:
        scanner = scanners[(index, names[id(labelled)])]
        fields = [item.field for item in labelled]
        scanner._adjudicator = None
        deterministic = scanner.classify(fields)
        scanner._adjudicator = adjudicator()
        scanner._adjudicated = Calibration()
        verdicts = scanner.classify(fields)

        return [
            calibrate._top(v) if calibrate._fused_again(v, plain) else None
            for v, plain in zip(verdicts, deterministic, strict=True)
        ]

    knots = calibrate.fit(calibrate.pairs(fold, tops, built_in_entity, per_field=True))

    return Calibration(
        adjudicated_entities={key: tuple(points) for key, points in knots["entities"].items()},
        adjudicated_groups={key: tuple(points) for key, points in knots["groups"].items()},
        adjudicated=tuple(knots["all"]),
    ).adjudication()


def _counts(labelled: Sequence[LabelledField], verdicts: Sequence[FieldVerdict]) -> list[int]:
    from tests.eval._harness import built_in_entity

    report = score_fields(
        labelled,
        [replace(v, entity=v.entity and built_in_entity(v.entity)) for v in verdicts],
    )

    return [
        sum(getattr(m, key) for m in report.entities.values())
        for key in ("correct", "predicted", "support")
    ]


def _calibrate_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "calibrate",
        Path(__file__).with_name("calibrate.py"),
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    return module


def _weigh(chosen: float) -> None:
    vars(shtum.classify).update(_CHOSEN=chosen)


def _holdout_sets() -> dict[str, Sequence[LabelledField]]:
    from tests.eval._disputed import disputed_fields
    from tests.eval._harness import FIELD_SETS

    sets = {f"{name}:holdout": load() for name, load in FIELD_SETS.items()}

    return {**sets, "disputed-fields:holdout": disputed_fields("holdout")}


def _training_sets() -> dict[str, Sequence[LabelledField]]:
    from tests.eval._disputed import disputed_fields

    return {
        **_calibrate_script().training_sets(),
        "disputed-fields:train": disputed_fields("train"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    recording = commands.add_parser("record")
    recording.add_argument("url")
    recording.add_argument("model")
    recording.add_argument("--holdout", action="store_true")
    sweeping = commands.add_parser("sweep")
    sweeping.add_argument("model")
    arguments = parser.parse_args()

    if arguments.command == "record":
        record(arguments.url, arguments.model, holdout_only=arguments.holdout)
    else:
        sweep(arguments.model)
