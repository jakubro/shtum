"""Read a `.shtum.toml`: check every key, name each problem, hold its choices as plain data."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeGuard

from ..detectors.packs import load, shipped
from ..taxonomy import Taxonomy


__all__ = ["ADJUDICATORS", "CONFIG_FILE", "OPT_INS", "Config", "Spec", "check", "parse", "read"]

CONFIG_FILE = ".shtum.toml"

_Check = tuple[Callable[[object], bool], str]


def _number(value: object) -> TypeGuard[int | float]:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _whole(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_count(value: object) -> bool:
    return _whole(value) and value >= 1


def _is_limit(value: object) -> bool:
    return _whole(value) and value >= 0


def _is_positive(value: object) -> bool:
    return _number(value) and value > 0


_STRING: _Check = (lambda value: isinstance(value, str) and value != "", "a non-empty string")
_COUNT: _Check = (_is_count, "a whole number from 1")
_LIMIT: _Check = (_is_limit, "a whole number from 0")
_SECONDS: _Check = (_is_positive, "a number above 0")

OPT_INS: Mapping[str, Mapping[str, _Check]] = {
    "people": {},
    "ner": {"model": _STRING, "batch_size": _COUNT},
    "presidio": {"language": _STRING},
    "kingfisher": {},
}
ADJUDICATORS: Mapping[str, Mapping[str, _Check]] = {
    "llm": {
        "url": _STRING,
        "model": _STRING,
        "limit": _LIMIT,
        "values": _LIMIT,
        "timeout": _SECONDS,
    },
}
_KEYS = frozenset({"threshold", "allow", "language", "entities", "detectors", "adjudicator"})
_OWN_RE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*:[A-Za-z_]\w*")
_PACK_SUFFIX = ".toml"


@dataclass(frozen=True)
class Spec:
    """A detector or adjudicator the file names: what it uses, where, and its keyword arguments."""

    use: str
    where: str
    options: dict[str, Any]


@dataclass(frozen=True)
class Config:
    """What a `.shtum.toml` chooses, its paths resolved against the folder holding it.

    `name` is the file as its problems name it; `source` is its resolved path.
    """

    source: Path
    name: str = ""
    threshold: float | None = None
    allow: Path | None = None
    language: tuple[str | Path, ...] = ("en",)
    entities: dict[str, tuple[str, ...]] = field(default_factory=dict)
    detectors: tuple[Spec, ...] = ()
    adjudicator: Spec | None = None


def read(path: Path) -> tuple[Config, list[str]]:
    """Return the config in the file at `path` and its problems, as `check` does.

    Raises `FileNotFoundError` for a missing file and `ValueError` for one that is not TOML.
    """

    return check(path.read_bytes(), path)


def parse(data: bytes, source: Path) -> Config:
    """Return the config `data` holds, read from `source`; raise `ValueError` listing its problems.

    Only what the file states is checked: no module it names is imported and nothing is built.
    """

    config, problems = check(data, source)

    if problems:
        raise ValueError("\n".join(problems))

    return config


def check(data: bytes, source: Path) -> tuple[Config, list[str]]:
    """Return the config `data` holds, read from `source`, and every problem in it.

    Each problem is one line naming `source` and the key; the config holds only the parts that have
    none. Raises `ValueError` for text that is not TOML, which leaves nothing to check.
    """

    try:
        found = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ValueError(f"{source}: not a TOML file ({error})") from error

    folder = source.resolve().parent
    problems = [
        f"{key}: unknown key; expected some of {sorted(_KEYS)}"
        for key in sorted(set(found) - _KEYS)
    ]
    config = Config(
        source=source.resolve(),
        name=str(source),
        threshold=_threshold(found, problems),
        allow=_allow(found, folder, problems),
        language=_language(found, folder, problems),
        entities=_entities(found, problems),
        detectors=_specs(found, "detectors", problems),
        adjudicator=_adjudicator(found, problems),
    )

    return config, [f"{source}: {problem}" for problem in problems]


def _threshold(found: Mapping[str, Any], problems: list[str]) -> float | None:
    if "threshold" not in found:
        return None

    value = found["threshold"]

    if not _number(value) or not 0 <= value <= 1:
        problems.append("threshold: must be a number from 0 to 1")

        return None

    return float(value)


def _allow(found: Mapping[str, Any], folder: Path, problems: list[str]) -> Path | None:
    if "allow" not in found:
        return None

    if not (isinstance(found["allow"], str) and found["allow"]):
        problems.append("allow: must be the path of an allow file, a non-empty string")

        return None

    return folder / found["allow"]


def _language(
    found: Mapping[str, Any],
    folder: Path,
    problems: list[str],
) -> tuple[str | Path, ...]:
    if "language" not in found:
        return ("en",)

    value = found["language"]
    entries = [value] if isinstance(value, str) else value

    if not (
        isinstance(entries, list) and entries and all(isinstance(e, str) and e for e in entries)
    ):
        problems.append("language: must be a language code or pack file, or a list of them")

        return ("en",)

    packs: list[str | Path] = []
    names: dict[str, int] = {}

    for index, entry in enumerate(entries):
        where = f"language[{index}]" if isinstance(value, list) else "language"
        pack = _pack(entry, folder, where, problems)

        if pack is None:
            continue

        packs.append(pack[0])

        if pack[1] in names:
            problems.append(
                f"{where}: its language {pack[1]!r} is also read from language[{names[pack[1]]}]",
            )

        names[pack[1]] = index

    return tuple(packs)


def _pack(
    entry: str,
    folder: Path,
    where: str,
    problems: list[str],
) -> tuple[str | Path, str] | None:
    if not entry.endswith(_PACK_SUFFIX):
        if entry not in shipped():
            problems.append(f"{where}: no shipped pack for {entry!r}; shipped: {shipped()}")

            return None

        return entry, load(entry).language

    path = folder / entry

    try:
        return path, load(path).language
    except FileNotFoundError:
        problems.append(f"{where}: no pack file at {path}")
    except ValueError as error:
        problems.append(f"{where}: {error}")

    return None


def _entities(found: Mapping[str, Any], problems: list[str]) -> dict[str, tuple[str, ...]]:
    if "entities" not in found:
        return {}

    table = found["entities"]

    if not isinstance(table, dict):
        problems.append("entities: must be a table of entity ids, each with a list of parents")

        return {}

    declared: dict[str, tuple[str, ...]] = {}
    builtin = Taxonomy()

    for entity, parents in table.items():
        where = f"entities.{entity}"

        if not (
            isinstance(parents, list) and parents and all(isinstance(p, str) and p for p in parents)
        ):
            problems.append(f"{where}: must be a list of parent entity ids")
        elif _is_builtin(builtin, entity):
            problems.append(
                f"{where}: is a built-in entity; only entities of your own are declared",
            )
        else:
            declared[entity] = tuple(parents)

    for entity, parents in declared.items():
        for parent in parents:
            if parent not in declared and not _is_builtin(builtin, parent):
                problems.append(f"entities.{entity}: unknown parent {parent!r}")

    return _parents_first(declared, builtin, problems)


def _parents_first(
    declared: dict[str, tuple[str, ...]],
    builtin: Taxonomy,
    problems: list[str],
) -> dict[str, tuple[str, ...]]:
    ordered: dict[str, tuple[str, ...]] = {}
    pending = {
        entity: parents
        for entity, parents in declared.items()
        if all(p in declared or _is_builtin(builtin, p) for p in parents)
    }

    while ready := [entity for entity, ps in pending.items() if not set(ps) & pending.keys()]:
        for entity in ready:
            ordered[entity] = pending.pop(entity)

    problems += [f"entities.{entity}: its parent chain loops" for entity in pending]

    return ordered


def _is_builtin(builtin: Taxonomy, entity: str) -> bool:
    try:
        builtin.ancestors(entity)
    except KeyError:
        return False

    return True


def _specs(found: Mapping[str, Any], key: str, problems: list[str]) -> tuple[Spec, ...]:
    if key not in found:
        return ()

    tables = found[key]

    if not (isinstance(tables, list) and all(isinstance(table, dict) for table in tables)):
        problems.append(f"{key}: must be an array of tables, each starting [[{key}]]")

        return ()

    specs = [
        _spec(f"{key}[{index}]", table, OPT_INS, problems) for index, table in enumerate(tables)
    ]
    listed: set[str] = set()

    for spec in specs:
        if spec is not None and spec.use in OPT_INS:
            if spec.use in listed:
                problems.append(f"{spec.where}.use: {spec.use!r} is listed more than once")

            listed.add(spec.use)

    return tuple(spec for spec in specs if spec is not None)


def _adjudicator(found: Mapping[str, Any], problems: list[str]) -> Spec | None:
    if "adjudicator" not in found:
        return None

    table = found["adjudicator"]

    if not isinstance(table, dict):
        problems.append("adjudicator: must be a table with a `use` key")

        return None

    return _spec("adjudicator", table, ADJUDICATORS, problems)


def _spec(
    where: str,
    table: Mapping[str, Any],
    shipped_options: Mapping[str, Mapping[str, _Check]],
    problems: list[str],
) -> Spec | None:
    use = table.get("use")
    options = {key: value for key, value in table.items() if key != "use"}

    if not isinstance(use, str):
        problems.append(f"{where}.use: must name {sorted(shipped_options)} or a module:Class")

        return None

    if use in shipped_options:
        allowed = shipped_options[use]
        start = len(problems)
        problems += [
            f"{where}.{key}: unknown key for {use!r}; "
            + (f"expected some of {sorted(allowed)}" if allowed else "it takes no keys")
            for key in options
            if key not in allowed
        ]
        problems += [
            f"{where}.{key}: must be {allowed[key][1]}"
            for key, value in options.items()
            if key in allowed and not allowed[key][0](value)
        ]

        return Spec(use, where, options) if len(problems) == start else None

    if not _OWN_RE.fullmatch(use):
        problems.append(
            f"{where}.use: {use!r} is neither {sorted(shipped_options)} nor a module:Class",
        )

        return None

    return Spec(use, where, options)
