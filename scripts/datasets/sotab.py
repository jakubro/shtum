"""Convert the SOTAB V2 column-type annotation tables into labelled fields."""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import zipfile
from collections import defaultdict
from collections.abc import Callable, Iterator
from pathlib import Path

from shtum.eval import LabelledField
from .labels import SOTAB_LANGUAGES, text_key, tsv_rows
from .members import copy_range, open_member
from .records import EXCLUDED, Outputs, field_record, split_of
from .remote import RangeFile


URL = "https://zenodo.org/records/8422037/files/SOTAB%20V2%20for%20SemTab%202023.zip?download=1"
_SOTAB_LABELS = "SOTAB V2 for SemTab 2023/Round2-SOTAB-CTA-SCH-DatasetsAndGroundTruth.zip"
_SOTAB_TABLES = "SOTAB V2 for SemTab 2023/Round2-SOTAB-CTA-Tables.zip"
PINS = {_SOTAB_LABELS: 0xDC6DCC4A, _SOTAB_TABLES: 0xEDEB5B49}
_SOTAB_SPLITS = {
    "fields-train": "sotab_cta_train_round2.csv",
    "fields-holdout": "gt/sotab_cta_test_round2.csv",
}
_SOTAB_SAMPLE = {"positive": 300, "negative": 150}
_SOTAB_MARKUP_SAMPLE = {"positive": 6000, "negative": 3000}
_SOTAB_MARKUP_LABELS = "sotab_cta_train_round2.csv"
_SOTAB_VALUES = 100


DIGEST = hashlib.sha256(
    ",".join(f"{name}={crc:08x}" for name, crc in sorted(PINS.items())).encode(),
).hexdigest()


# Any other schema.org type holds nothing sensitive; an excluded one holds people and groups alike.
_SOTAB_ENTITIES = {
    "CoordinateAT": "geo_coordinates",
    "GenderType": "gender",
    "Person/name": "person_name",
    "PostalAddress": "postal_address",
    "email": "email_address",
    "postalCode": "postal_code",
    "streetAddress": "postal_address",
    "telephone": "phone_number",
    "MusicArtistAT": EXCLUDED,
}


def download(source: Path) -> str:
    """Fetch the labels and the sampled tables into `source`; return the pinned members' digest."""

    source.mkdir(parents=True, exist_ok=True)
    archive = zipfile.ZipFile(io.BufferedReader(RangeFile(URL), buffer_size=1 << 16))
    crcs = {name: archive.getinfo(name).CRC for name in PINS}
    labels = zipfile.ZipFile(io.BytesIO(archive.read(_SOTAB_LABELS)))
    chosen: dict[str, list[list[str]]] = {}

    for split, member in _SOTAB_SPLITS.items():
        rows = list(csv.reader(io.StringIO(labels.read(member).decode("utf-8"))))[1:]
        (source / f"{split}.csv").write_text(
            "".join(f"{t},{c},{label}\n" for t, c, label in rows),
            encoding="utf-8",
        )
        chosen[split] = rows

    tables = zipfile.ZipFile(
        io.BufferedReader(open_member(archive, _SOTAB_TABLES), buffer_size=1 << 16),
    )
    members = {info.filename.rsplit("/", 1)[-1]: info for info in tables.infolist()}
    (source / "tables").mkdir(exist_ok=True)

    for name in sorted(_sotab_tables(chosen)):
        target = source / "tables" / name

        if not target.is_file():
            target.write_bytes(tables.read(members[name]))

    pins = ",".join(f"{name}={crcs[name]:08x}" for name in sorted(crcs))
    expected = ",".join(f"{name}={crc:08x}" for name, crc in sorted(PINS.items()))

    return hashlib.sha256(pins.encode()).hexdigest() if pins == expected else pins


def convert(source: Path) -> tuple[Outputs, dict[str, object]]:
    """Convert the sampled tables into labelled fields, train and hold-out."""

    outputs: Outputs = {}

    for split in _SOTAB_SPLITS:
        rows = list(csv.reader((source / f"{split}.csv").read_text(encoding="utf-8").splitlines()))
        outputs[split] = [record for _, record in _sotab_records(source, rows)]

    conversion = {
        "label_map": {label: entity for label, entity in sorted(_SOTAB_ENTITIES.items())},
        "other_labels": "every other schema.org type holds nothing sensitive",
        "sample": f"train: the first {_SOTAB_SAMPLE} tables by sha256 of their name; test: every table",
    }

    return outputs, conversion


def download_markup(source: Path) -> str:
    """Fetch the markup set labels and tables into `source`; return the pinned members' digest."""

    return _sotab_train_download(source, _sotab_markup_tables)


def convert_markup(source: Path) -> tuple[Outputs, dict[str, object]]:
    """Convert the markup set into labelled fields, dev and hold-out."""

    rows = list(csv.reader((source / "fields.csv").read_text(encoding="utf-8").splitlines()))
    outputs: Outputs = {"fields-dev": [], "fields-holdout": []}

    for table, record in _sotab_records(source, rows):
        outputs[split_of(table, 5, "fields-dev")].append(record)

    conversion = {
        "label_map": {label: entity for label, entity in sorted(_SOTAB_ENTITIES.items())},
        "other_labels": "every other schema.org type holds nothing sensitive",
        "sample": (
            f"the training split's tables after the {_SOTAB_SAMPLE} calibration fits on, "
            f"the next {_SOTAB_MARKUP_SAMPLE} by sha256 of their name"
        ),
        "split": "dev and hold-out halves by table name",
    }

    return outputs, conversion


def download_languages(source: Path) -> str:
    """Fetch the language set labels and tables into `source`; return the pinned members' digest."""

    languages = _sotab_language_tables()

    return _sotab_train_download(
        source,
        lambda rows: {table for table, _, _ in rows if text_key(table) in languages},
    )


def convert_languages(source: Path) -> tuple[Outputs, dict[str, object]]:
    """Convert the language set into labelled fields, dev and hold-out per language."""

    languages = _sotab_language_tables()
    rows = list(csv.reader((source / "fields.csv").read_text(encoding="utf-8").splitlines()))
    outputs: Outputs = {
        f"{part}-{language}": []
        for part in ("fields-dev", "fields-holdout")
        for language in sorted(set(languages.values()))
    }

    for table, record in _sotab_records(source, rows):
        outputs[f"{split_of(table, 5, 'fields-dev')}-{languages[text_key(table)]}"].append(record)

    conversion = {
        "label_map": {label: entity for label, entity in sorted(_SOTAB_ENTITIES.items())},
        "other_labels": "every other schema.org type holds nothing sensitive",
        "tables": "the tables of the language list, which no other SOTAB set holds",
        "split": "dev and hold-out halves by table name, per language",
    }

    return outputs, conversion


def _sotab_tables(splits: dict[str, list[list[str]]]) -> set[str]:
    positive, negative = _sotab_ranked(splits["fields-train"])

    return {
        *positive[: _SOTAB_SAMPLE["positive"]],
        *negative[: _SOTAB_SAMPLE["negative"]],
        *(table for table, _, _ in splits["fields-holdout"]),
    }


def _sotab_train_download(source: Path, choose: Callable[[list[list[str]]], set[str]]) -> str:
    source.mkdir(parents=True, exist_ok=True)
    archive = zipfile.ZipFile(io.BufferedReader(RangeFile(URL), buffer_size=1 << 16))
    crcs = {name: archive.getinfo(name).CRC for name in PINS}
    labels = zipfile.ZipFile(io.BytesIO(archive.read(_SOTAB_LABELS)))
    rows = list(csv.reader(io.StringIO(labels.read(_SOTAB_MARKUP_LABELS).decode("utf-8"))))[1:]
    chosen = choose(rows)
    (source / "fields.csv").write_text(
        "".join(f"{t},{c},{label}\n" for t, c, label in rows if t in chosen),
        encoding="utf-8",
    )
    (source / "tables").mkdir(exist_ok=True)

    if missing := sorted(t for t in chosen if not (source / "tables" / t).is_file()):
        whole = source / "tables.zip"
        copy_range(URL, open_member(archive, _SOTAB_TABLES), whole)

        with zipfile.ZipFile(whole) as tables:
            members = {info.filename.rsplit("/", 1)[-1]: info for info in tables.infolist()}

            for name in missing:
                (source / "tables" / name).write_bytes(tables.read(members[name]))

        whole.unlink()

    pins = ",".join(f"{name}={crcs[name]:08x}" for name in sorted(crcs))
    expected = ",".join(f"{name}={crc:08x}" for name, crc in sorted(PINS.items()))

    return hashlib.sha256(pins.encode()).hexdigest() if pins == expected else pins


def _sotab_markup_tables(rows: list[list[str]]) -> set[str]:
    positive, negative = _sotab_ranked(rows)
    taken = {
        kind: (_SOTAB_SAMPLE[kind], _SOTAB_SAMPLE[kind] + _SOTAB_MARKUP_SAMPLE[kind])
        for kind in _SOTAB_SAMPLE
    }

    return {
        *positive[slice(*taken["positive"])],
        *negative[slice(*taken["negative"])],
    }


def _sotab_language_tables() -> dict[str, str]:
    return {key: language for key, language in tsv_rows(SOTAB_LANGUAGES, 2)}


def _sotab_ranked(rows: list[list[str]]) -> tuple[list[str], list[str]]:
    by_table: dict[str, set[str]] = defaultdict(set)

    for table, _, label in rows:
        by_table[table].add(label)

    positive = sorted(
        (t for t, ls in by_table.items() if any(_SOTAB_ENTITIES.get(label) for label in ls)),
        key=lambda t: hashlib.sha256(t.encode()).hexdigest(),
    )
    negative = sorted(
        (t for t, ls in by_table.items() if not any(_SOTAB_ENTITIES.get(label) for label in ls)),
        key=lambda t: hashlib.sha256(t.encode()).hexdigest(),
    )

    return positive, negative


def _sotab_records(source: Path, rows: list[list[str]]) -> Iterator[tuple[str, LabelledField]]:
    columns: dict[str, list[tuple[str, str]]] = defaultdict(list)

    for table, column, label in rows:
        columns[table].append((column, label))

    for table in sorted(columns):
        path = source / "tables" / table

        if not path.is_file():
            continue

        lines = gzip.decompress(path.read_bytes()).decode("utf-8").splitlines()
        cells = [json.loads(line) for line in lines if line.strip()]

        for column, label in sorted(columns[table], key=lambda pair: int(pair[0])):
            entity = _SOTAB_ENTITIES.get(label)

            if entity == EXCLUDED:
                continue

            values = (row.get(column) for row in cells)
            yield (
                table,
                field_record(
                    ("sotab", table.removesuffix(".json.gz"), column),
                    values,
                    entity,
                    None,
                    _SOTAB_VALUES,
                ),
            )
