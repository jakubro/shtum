"""Measure every dataset once per state of the code, data and model, and save the result."""

from __future__ import annotations

import hashlib
import pickle
import sys
import tempfile
from collections.abc import Callable, Sequence
from importlib.metadata import distributions
from pathlib import Path
from typing import Any

from .precision import Counts


REPO_ROOT = Path(__file__).resolve().parents[2]
NAMED_DEV_SETS = ("schemapile-", "opendata-")
SCRIPTS = ("accuracy.py", "fetch_dataset.py")
PACKAGES = ("accuracy_report", "datasets")


def measurement_key(
    root: Path = REPO_ROOT,
    data: Path | None = None,
    model: Path | None = None,
    python: str | None = None,
    packages: Sequence[str] | None = None,
) -> str:
    """The sha256 of everything a measurement is computed from, by content.

    That is the package, the evaluation modules and their recorded data, the scripts, the
    converted datasets, the NER model files, the interpreter and every installed package version.
    The baseline and comparison pins are outputs and inputs of other tools, not of a measurement.
    """

    from shtum.extras.ner._model import default_directory
    from tests.eval._harness import fetch_script

    data = fetch_script().cache_root() if data is None else data
    model = default_directory() if model is None else model
    python = sys.version if python is None else python
    packages = (
        sorted(f"{d.name}=={d.version}" for d in distributions()) if packages is None else packages
    )
    evaluation = (
        path
        for path in (root / "tests" / "eval").rglob("*")
        if path.name not in ("baseline.json", "compared.toml") and not path.name.startswith("test_")
    )
    classes = {
        "package": (root, (root / "src" / "shtum").rglob("*")),
        "evaluation": (root, evaluation),
        "module": (
            root,
            (
                root / "tests" / "__init__.py",
                *(root / "scripts" / n for n in SCRIPTS),
                *(p for n in PACKAGES for p in (root / "scripts" / n).rglob("*")),
            ),
        ),
        "dataset": (
            data,
            (p for p in data.glob("*/*") if p.name == "provenance.json" or p.suffix == ".jsonl"),
        ),
        "model": (model, model.rglob("*")),
    }
    digest = hashlib.sha256()

    for kind, (base, paths) in classes.items():
        for path in sorted(p for p in paths if p.is_file() and "__pycache__" not in p.parts):
            with path.open("rb") as handle:
                content = hashlib.file_digest(handle, "sha256").hexdigest()

            digest.update(f"{kind}\0{path.relative_to(base)}\0{content}\n".encode())

    digest.update(f"python\0{python}\n".encode())

    for package in packages:
        digest.update(f"package\0{package}\n".encode())

    return digest.hexdigest()


def measurement() -> dict[str, Any]:
    """Every dataset scored, the verdict pools, the adjudication and TAB with the NER extra."""

    from tests.eval._harness import (
        FIELD_SETS,
        LANGUAGE_FIELD_SETS,
        LANGUAGE_HOLDOUT_SETS,
        LLM_FIELD_SETS,
        REAL_FIELD_SETS,
        field_verdicts,
        measure,
    )

    everything = measure()
    sizes = {name: len(field_verdicts(name)) for name in FIELD_SETS}
    pools: dict[str, list[tuple[str, float, bool]]] = {"real": [], "synthetic": []}

    for name in FIELD_SETS:
        for item, verdict in field_verdicts(name):
            if verdict.entity:
                pool = "real" if name in REAL_FIELD_SETS else "synthetic"
                pools[pool].append((verdict.entity, verdict.score, verdict.entity == item.entity))

    rows, judged, unchanged = adjudicated()
    pools.update(judged)

    return {
        "measured": everything,
        "sizes": sizes,
        "llm_sizes": {name: len(field_verdicts(name)) for name in LLM_FIELD_SETS},
        "language_sizes": {name: len(field_verdicts(name)) for name in LANGUAGE_HOLDOUT_SETS},
        "language_names": {
            name: _named_columns([item for item, _ in field_verdicts(name)])
            for name in LANGUAGE_FIELD_SETS
            if name.startswith(NAMED_DEV_SETS)
        },
        "pools": pools,
        "rows": rows,
        "unchanged": unchanged,
        "ner": tab_with_ner(),
    }


def saved_measurement(
    compute: Callable[[], dict[str, Any]] = measurement,
    key: Callable[[], str] = measurement_key,
    folder: Path | None = None,
) -> dict[str, Any]:
    """The measurement saved for the current inputs, made and saved first when there is none.

    Raises `RuntimeError`, saving nothing, when an input changed while it was being made.
    """

    from tests.eval._harness import fetch_script

    folder = fetch_script().cache_root().parent / "measurements" if folder is None else folder
    current = key()
    path = folder / f"{current}.pkl"

    if path.is_file():
        print(f"read the saved measurement {current[:12]} ({path})")

        return pickle.loads(path.read_bytes())

    print(f"no saved measurement for {current[:12]}; measuring")
    result = compute()

    if key() != current:
        message = f"an input changed while measuring {current[:12]}; nothing saved"

        raise RuntimeError(message)

    folder.mkdir(parents=True, exist_ok=True)

    with tempfile.NamedTemporaryFile(
        dir=folder,
        prefix=f"{current}.",
        suffix=".partial",
        delete=False,
    ) as partial:
        try:
            pickle.dump(result, partial)
        except BaseException:
            Path(partial.name).unlink()
            raise

    Path(partial.name).replace(path)
    print(f"saved the measurement {current[:12]} ({path})")

    return result


def adjudicated() -> tuple[
    list[tuple[str, str, int, int, Counts, Counts]],
    dict[str, list[tuple[str, float, bool]]],
    tuple[int, int, int, int],
]:
    """The adjudication table's rows, and (entity, score, correct) per verdict fused again by model.

    Last come how many replayed answers name an entity the shipped adjudicated curves score 0 at
    every fused score, how many of those changed a verdict, how many answers name `financial` or an
    entity under it and how many of those name neither the field's label nor a group above it.
    """

    from shtum import Taxonomy
    from shtum.classify import Calibration
    from tests.eval._disputed import disputed_fields
    from tests.eval._harness import (
        FIELD_SETS,
        answered,
        field_verdicts,
        fused_again,
        judged_verdicts,
        predict_fields,
    )
    from tests.eval._replay import MODELS

    calibration, taxonomy = Calibration.shipped().adjudication(), Taxonomy()
    knots = {
        raw
        for curve in (
            *calibration.entities.values(),
            *calibration.groups.values(),
            calibration.pooled,
        )
        for raw, _ in curve
    }

    def unchanging(answer: str | None) -> bool:
        return answer not in (None, "none") and not any(
            calibration.score(answer, raw, taxonomy) for raw in (*knots, 1.0)
        )

    disputed = disputed_fields("holdout")
    plain = {
        "disputed-fields": list(
            zip(disputed, predict_fields([i.field for i in disputed]), strict=True),
        ),
        "natural": [pair for name in FIELD_SETS for pair in field_verdicts(name)],
    }
    rows = []
    named = changed = financial = against = 0

    for model, described in MODELS.items():
        judged = {
            "disputed-fields": list(judged_verdicts("disputed-fields", model)),
            "natural": [pair for name in FIELD_SETS for pair in judged_verdicts(name, model)],
        }

        for name, pairs in judged.items():
            shown = [v for _, v in pairs if answered(v)]
            rows.append((name, described, len(pairs), len(shown), micro(plain[name]), micro(pairs)))

            for (item, verdict), (_, before) in zip(pairs, plain[name], strict=True):
                answer = answered(verdict)

                if answer not in (None, "none") and (
                    answer == "financial" or "financial" in taxonomy.ancestors(answer)
                ):
                    financial += 1
                    against += item.entity is None or answer not in (
                        item.entity,
                        *taxonomy.ancestors(item.entity),
                    )

                if unchanging(answered(verdict)):
                    named += 1
                    changed += (verdict.entity, verdict.score) != (before.entity, before.score)

    pools = {
        f"adjudicated:{model}": [
            (v.entity, v.score, v.entity == item.entity)
            for name in ("disputed-fields", *FIELD_SETS)
            for item, v in fused_again(name, model)
            if v.entity
        ]
        for model in MODELS
    }

    return rows, pools, (named, changed, financial, against)


def micro(pairs: Sequence[tuple[Any, Any]]) -> Counts:
    """Correct, predicted and labelled counts over labelled fields and their verdicts."""

    from shtum.eval import score_fields

    report = score_fields([p[0] for p in pairs], [p[1] for p in pairs])

    return {
        key: sum(getattr(m, key) for m in report.entities.values())
        for key in ("correct", "predicted", "support")
    }


def tab_with_ner() -> dict[str, int]:
    """TAB's person-name counts from the default detectors with the NER extra beside them."""

    from shtum import Scanner
    from shtum.eval import score_strings
    from shtum.extras.ner import NER
    from tests.eval._harness import public_strings

    labelled = public_strings("tab")
    scanner = Scanner([*Scanner().detectors, NER()])
    report = score_strings(labelled, scanner.scan_values([item.text for item in labelled]))
    exact, overlap = report.exact["person_name"], report.overlap["person_name"]

    return {
        "support": exact.support,
        "predicted": exact.predicted,
        "exact": exact.correct,
        "overlap": overlap.correct,
    }


def _named_columns(labelled: Sequence[Any]) -> tuple[int, int, int, int]:
    sensitive = [item for item in labelled if item.entity]

    return (
        len(labelled),
        len({item.field.path[1] for item in labelled}),
        len(sensitive),
        len({item.field.path[1] for item in sensitive}),
    )
