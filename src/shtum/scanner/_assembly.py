"""Assemble the detectors, taxonomy and adjudicator a scanner runs: built in, or from a config."""

from __future__ import annotations

import importlib
import os
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from ._config import Config, Spec
from ._contract import Detector
from ..detectors import (
    Adjudicator,
    Credentials,
    FieldDetector,
    FieldNames,
    Formats,
    PersonNames,
    Randomness,
    Rules,
    ValueDetector,
)
from ..detectors.packs import languages
from ..taxonomy import Taxonomy


__all__ = ["Parts", "assemble", "builtin"]


@dataclass(frozen=True)
class Parts:
    """What a config assembles: every detector, those it added, the taxonomy and the adjudicator."""

    detectors: tuple[Detector, ...]
    added: tuple[Detector, ...]
    taxonomy: Taxonomy
    adjudicator: Adjudicator | None


def builtin(packs: Sequence[str | os.PathLike[str]]) -> tuple[Detector, ...]:
    """Return the built-in detectors reading the packs `packs` names."""

    return (*map(FieldNames, packs), Formats(packs), Credentials(), Rules(), Randomness())


def assemble(config: Config, problems: Sequence[str] = ()) -> Parts:
    """Build what `config` describes, the file's own `problems` listed with any building finds.

    Every detector and adjudicator the file names is built, a `module:Class` imported and called.
    Raises `ValueError` listing every problem, one line each naming the file and the key: those
    given, and a module that cannot be imported, a constructor that refuses its arguments, a
    missing extra or model with the command that fixes it, an object that is not a detector or an
    adjudicator, two detectors sharing a name, and each entity a detector reports that nothing
    declares.
    """

    taxonomy = Taxonomy()

    for entity, parents in config.entities.items():
        taxonomy = taxonomy.extend(entity, parents)

    found = list(problems)
    built = [(spec, _built(config, spec, found)) for spec in config.detectors]
    added = tuple(detector for _, detector in built if detector is not None)
    adjudicator = None if config.adjudicator is None else _built(config, config.adjudicator, found)
    detectors = (*builtin(languages(config.language)), *added)
    found += _misfits(config, built, detectors, taxonomy)

    if config.adjudicator is not None and not isinstance(adjudicator, Adjudicator | None):
        found.append(
            f"{config.name}: adjudicator.use: {config.adjudicator.use} is not an "
            "adjudicator: it needs name, limit and settle()",
        )

    if found:
        raise ValueError("\n".join(found))

    return Parts(detectors, added, taxonomy, adjudicator)


def _misfits(
    config: Config,
    built: Sequence[tuple[Spec, Any]],
    detectors: Sequence[Detector],
    taxonomy: Taxonomy,
) -> list[str]:
    problems = []
    names = Counter(d.name for d in detectors if isinstance(d, ValueDetector | FieldDetector))

    for spec, detector in built:
        if detector is None:
            continue

        if not isinstance(detector, ValueDetector | FieldDetector):
            problems.append(
                f"{config.name}: {spec.where}.use: {spec.use} is not a detector: it needs name, "
                "entities, and detect() or assess()",
            )

            continue

        if names[detector.name] > 1:
            problems.append(
                f"{config.name}: {spec.where}.use: {spec.use} is named {detector.name!r}, as "
                "another detector is; each needs its own name",
            )

        problems += [
            f"{config.name}: {spec.where}.use: {spec.use} reports {entity!r}, which no entity "
            "holds; declare it under [entities]"
            for entity in sorted(detector.entities)
            if not _holds(taxonomy, entity)
        ]

    return problems


def _holds(taxonomy: Taxonomy, entity: str) -> bool:
    try:
        taxonomy.ancestors(entity)
    except KeyError:
        return False

    return True


def _built(config: Config, spec: Spec, problems: list[str]) -> Any:
    try:
        return _construct(config, spec)
    except (TypeError, ValueError, ImportError, FileNotFoundError) as error:
        problems.append(f"{config.name}: {spec.where}: {spec.use}: {error}")

        return None


def _construct(config: Config, spec: Spec) -> Any:
    folder = config.source.parent

    match spec.use:
        case "people":
            return PersonNames(**spec.options)
        case "ner":
            from ..extras.ner import NER

            model = spec.options.get("model")
            options = spec.options if model is None else {**spec.options, "model": folder / model}

            return NER(**options)
        case "presidio":
            from ..extras.presidio import Presidio

            return Presidio(**spec.options)
        case "kingfisher":
            from ..extras.kingfisher import Kingfisher

            return Kingfisher(**spec.options)
        case "llm":
            from ..extras.llm import LocalModel

            return LocalModel(**spec.options)

    module, _, name = spec.use.partition(":")

    try:
        found = getattr(importlib.import_module(module), name)
    except ImportError as error:
        raise ValueError(f"cannot import {module!r}: {error}") from error
    except AttributeError as error:
        raise ValueError(f"{module!r} has no {name!r}") from error

    return found(**spec.options)
