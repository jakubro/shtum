"""Convert the UCI Machine Learning Repository datasets with demographic variables into fields."""

from __future__ import annotations

import csv
import hashlib
import io
from collections import defaultdict
from pathlib import Path

from .files import download_file, file_sha256
from .labels import UCI_VARIABLES
from .records import Outputs, field_record, split_of


# Income, Marital Status and Other tag no one kind of value (Adult's `workclass` is Income).
_UCI_ENTITIES = {
    "Age": "age",
    "Education Level": "education_level",
    "Ethnicity": "ethnicity",
    "Gender": "gender",
    "Nationality": "nationality",
    "Occupation": "occupation",
    "Race": "ethnicity",
    "Sex": "gender",
    "Sexual Orientation": "sexual_orientation",
}


def convert(source: Path) -> tuple[Outputs, dict[str, object]]:
    """Convert the downloaded tables into labelled fields, dev and hold-out by dataset."""

    by_dataset: dict[int, list[tuple[str, str, str]]] = defaultdict(list)

    for dataset, _, column, tag, kind in _uci_variables():
        by_dataset[dataset].append((column, tag, kind))

    outputs: Outputs = {"fields-dev": [], "fields-holdout": []}

    for dataset in sorted(by_dataset):
        text = (source / f"{dataset}.csv").read_text(encoding="utf-8", errors="replace")
        table = list(csv.DictReader(io.StringIO(text)))

        for column, tag, kind in by_dataset[dataset]:
            entity = _UCI_ENTITIES.get(tag)

            if entity is not None:
                values = (row.get(column) for row in table)
                outputs[split_of(str(dataset), 5, "fields-dev")].append(
                    field_record(("uci", str(dataset), column), values, entity, kind.lower()),
                )

    conversion = {
        "tag_map": dict(sorted(_UCI_ENTITIES.items())),
        "datasets": sorted(by_dataset),
        "left_out": "columns tagged Income, Marital Status or Other, and every untagged column",
        "split": "dev and hold-out by dataset, so a table's columns stay on one side",
    }

    return outputs, conversion


def download(source: Path) -> str:
    """Fetch each pinned table into `source`; return the digest of the files' hashes."""

    source.mkdir(parents=True, exist_ok=True)
    pins = sorted({(dataset, sha256) for dataset, sha256, *_ in _uci_variables()})

    for dataset, sha256 in pins:
        target = source / f"{dataset}.csv"

        if not (target.is_file() and file_sha256(target) == sha256):
            download_file(f"https://archive.ics.uci.edu/static/public/{dataset}/data.csv", target)

    found = "".join(f"{dataset}:{file_sha256(source / f'{dataset}.csv')}\n" for dataset, _ in pins)

    return hashlib.sha256(found.encode()).hexdigest()


def digest() -> str:
    """Return the digest of the pinned tables' hashes, as `download` returns it."""

    pins = sorted({(dataset, sha256) for dataset, sha256, *_ in _uci_variables()})

    return hashlib.sha256("".join(f"{d}:{s}\n" for d, s in pins).encode()).hexdigest()


def _uci_variables() -> list[tuple[int, str, str, str, str]]:
    rows = []

    for line in UCI_VARIABLES.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            dataset, sha256, column, tag, kind = line.split("\t")
            rows.append((int(dataset), sha256, column, tag, kind))

    return rows
