"""The taxonomy as tables: every built-in entity with its groups, and the provider family."""

from __future__ import annotations

import tomllib
from collections import Counter
from importlib import resources

from .tables import code, number, table


def entities() -> str:
    """Return every built-in entity with the groups it belongs to and its description."""

    spec = tomllib.loads(
        resources.files("shtum.taxonomy").joinpath("entities.toml").read_text(encoding="utf-8"),
    )
    rows = [
        (
            f"`{name}`",
            code(held["parents"]) or "none, a top-level group",
            held["description"].replace("|", "\\|"),
        )
        for name, held in spec.items()
    ]

    return table(["Entity", "Groups", "Description"], rows)


def provider_keys() -> str:
    """Return how many provider entities the rule corpus reports and the groups they sit under."""

    corpus = tomllib.loads(
        resources.files("shtum")
        .joinpath("detectors", "rules", "corpus", "entities.toml")
        .read_text(encoding="utf-8"),
    )
    groups = Counter(group for held in corpus.values() for group in held["parents"])
    placed = ", ".join(f"{number(count)} under `{group}`" for group, count in groups.most_common())

    return (
        f"The vendored rule corpus reports {number(len(corpus))} provider entities, one for each "
        f"kind of key or token a rule recognises: {placed}. Each is named after its provider, and "
        "[`entities.toml` in the corpus folder](../../src/shtum/detectors/rules/corpus/entities.toml) "
        "lists every one with its description."
    )
