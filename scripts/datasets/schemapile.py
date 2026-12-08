"""Convert SchemaPile-Perm's columns, labelled by an LLM, into value-less labelled fields."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

from .labels import SCHEMAPILE_LABELS, SCHEMAPILE_LANGUAGES
from .records import Outputs, field_record, split_of


def convert(source: Path) -> tuple[Outputs, dict[str, object]]:
    """Convert the schemas into labelled fields, train, dev and hold-out, plus dev per language."""

    labels = {}

    for line in SCHEMAPILE_LABELS.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            key, entity = line.split("\t")
            labels[key] = None if entity == "none" else entity

    languages = {}

    for line in SCHEMAPILE_LANGUAGES.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            key, language, entity = line.split("\t")
            languages[key] = (language, None if entity == "none" else entity)

    schemas = json.loads(gzip.decompress(source.read_bytes()))
    outputs: Outputs = {"fields-train": [], "fields-dev": [], "fields-holdout": []}
    outputs |= {f"fields-dev-{language}": [] for language, _ in languages.values()}
    found = 0

    for file in sorted(schemas):
        for table, spec in sorted((schemas[file].get("TABLES") or {}).items()):
            for column, details in (spec.get("COLUMNS") or {}).items():
                key = hashlib.sha256(f"{file}|{table}|{column}".encode()).hexdigest()
                path = ("schemapile", hashlib.sha256(file.encode()).hexdigest()[:12], table, column)

                if key in languages:
                    found += 1
                    language, entity = languages[key]
                    outputs[f"fields-dev-{language}"].append(
                        field_record(path, (), entity, details.get("TYPE")),
                    )

                if key in labels:
                    found += 1
                    record = field_record(path, (), labels[key], details.get("TYPE"))
                    outputs[_schemapile_split(table)].append(record)

    if found != len(labels) + len(languages):
        missing = len(labels) + len(languages) - found
        message = f"schemapile: {missing} labelled columns are not in the pinned file"

        raise SystemExit(message)

    conversion = {
        "labels": "assigned by an LLM (Claude) from each column's name, type and siblings",
        "values": "none: the dataset replaced personal values with placeholders",
        "split": (
            "train, dev and hold-out by table name, so a schema copied between repositories stays on one side"
        ),
    }

    return outputs, conversion


def _schemapile_split(table: str) -> str:
    if split_of(table.casefold(), 5) == "fields-train":
        return "fields-train"

    return split_of(table.casefold(), 7, "fields-dev")
