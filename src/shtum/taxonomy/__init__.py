"""Entity ids and the groups each belongs to: what a finding names, and what a consumer maps."""

from __future__ import annotations

import copy
import tomllib
from collections.abc import Mapping, Sequence
from functools import cache
from importlib import resources
from types import MappingProxyType


__all__ = ["Taxonomy"]

_PROVIDER_ENTITIES = resources.files("shtum").joinpath(
    "detectors",
    "rules",
    "corpus",
    "entities.toml",
)


class Taxonomy:
    """Every entity id and the groups it belongs to; a group is an entity id too.

    `Taxonomy()` is the default taxonomy shipped with the package, the provider entities of the
    vendored secret-rule corpus included. An entity may belong to several groups; `ancestors` walks
    them breadth first, so nearer groups come before farther ones.
    """

    def __init__(self) -> None:
        self._parents: Mapping[str, tuple[str, ...]] = _default_parents()

    def __getstate__(self) -> dict[str, object]:
        """Pickle the parent map as a plain dict, which a read-only view cannot be."""

        return {"_parents": dict(self._parents)}

    def __setstate__(self, state: dict[str, dict[str, tuple[str, ...]]]) -> None:
        """Restore the parent map behind a read-only view."""

        self._parents = MappingProxyType(state["_parents"])

    def ancestors(self, entity: str) -> tuple[str, ...]:
        """Return the entity's parent groups, nearest first: email_address -> contact, personal.

        Raises `KeyError` for an id the taxonomy does not hold.
        """

        if entity not in self._parents:
            message = f"unknown entity {entity!r}"

            raise KeyError(message)

        found: list[str] = []
        level = self._parents[entity]

        while level:
            found.extend(group for group in dict.fromkeys(level) if group not in found)
            level = tuple(p for group in level for p in self._parents[group] if p not in found)

        return tuple(found)

    def extend(self, entity: str, parents: Sequence[str]) -> Taxonomy:
        """Return a copy that also knows a caller-defined `entity` under `parents`.

        Extending a caller-defined entity again adds the new parents to it. Raises `ValueError` for
        a built-in entity, for no parents, for an unknown parent, or for a parent chain that loops.
        """

        if isinstance(parents, str):
            message = f"parents is a sequence of entity ids, not one string; pass [{parents!r}]"

            raise TypeError(message)

        if entity in _default_parents():
            message = f"{entity!r} is a built-in entity; extend adds caller-defined entities only"

            raise ValueError(message)

        groups = tuple(parents)

        if not groups:
            message = f"{entity!r} needs at least one parent group"

            raise ValueError(message)

        held = self._parents.get(entity, ())
        merged = {**self._parents, entity: (*held, *(p for p in groups if p not in held))}
        _validate(merged)
        extended = copy.copy(self)
        extended._parents = MappingProxyType(merged)

        return extended


@cache
def _default_parents() -> Mapping[str, tuple[str, ...]]:
    parents = {
        entity: tuple(spec["parents"])
        for source in (resources.files(__name__).joinpath("entities.toml"), _PROVIDER_ENTITIES)
        for entity, spec in tomllib.loads(source.read_text(encoding="utf-8")).items()
    }
    _validate(parents)

    return MappingProxyType(parents)


def _validate(parents: Mapping[str, tuple[str, ...]]) -> None:
    for entity, groups in parents.items():
        for group in groups:
            if group not in parents:
                message = f"unknown parent {group!r} for entity {entity!r}"

                raise ValueError(message)

    finished: set[str] = set()

    for entity in parents:
        _refuse_loops(parents, entity, [], finished)


def _refuse_loops(
    parents: Mapping[str, tuple[str, ...]],
    entity: str,
    chain: list[str],
    finished: set[str],
) -> None:
    if entity in finished:
        return

    if entity in chain:
        loop = [*chain[chain.index(entity) :], entity]
        message = f"parent chain loops: {' -> '.join(loop)}"

        raise ValueError(message)

    for group in parents[entity]:
        _refuse_loops(parents, group, [*chain, entity], finished)

    finished.add(entity)
