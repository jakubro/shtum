"""Convert open-government CSV files of Poland and the Netherlands into labelled fields."""

from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path

from .files import download_file, file_sha256, remove_path
from .labels import OPENDATA_LANGUAGES, text_key, tsv_rows
from .records import Outputs, field_record


def convert(source: Path) -> tuple[Outputs, dict[str, object]]:
    """Convert the downloaded files into labelled dev fields per language."""

    resources = _opendata_resources()
    labelled = {key: entity for key, entity in tsv_rows(OPENDATA_LANGUAGES, 2)}

    outputs: Outputs = {f"fields-dev-{language}": [] for language, *_ in resources.values()}

    for sha256, (language, *_) in sorted(resources.items()):
        raw = (source / f"{sha256}.csv").read_bytes()
        text = raw.decode("utf-8-sig") if _is_utf8(raw) else raw.decode("cp1250")
        delimiter = max(";,\t|", key=text.splitlines()[0].count)
        header, *body = csv.reader(io.StringIO(text), delimiter=delimiter)
        body = [row for row in body if len(row) == len(header)]

        for position, column in enumerate(header):
            if (entity := labelled.get(text_key(f"{sha256}|{column}"))) is None:
                continue

            outputs[f"fields-dev-{language}"].append(
                field_record(
                    ("opendata", sha256[:12], column),
                    (row[position].strip() for row in body),
                    None if entity == "none" else entity,
                ),
            )

    conversion = {
        "labels": "assigned by an LLM (Claude) from each column's name, values and siblings",
        "left_out": "columns with no value, and unnamed columns",
        "split": "dev only: the labels are an LLM's, so no counts are published",
    }

    return outputs, conversion


def download(source: Path) -> str:
    """Fetch each pinned file into `source` from its url or snapshot; return the pins' digest."""

    source.mkdir(parents=True, exist_ok=True)

    for sha256, (_, _, url, snapshot) in sorted(_opendata_resources().items()):
        target = source / f"{sha256}.csv"

        if target.is_file() and file_sha256(target) == sha256:
            continue

        if not any(_pinned(where, target, sha256) for where in (url, snapshot)):
            remove_path(target)
            message = (
                f"opendata-languages: neither {url} nor its snapshot {snapshot} matches its pin "
                f"{sha256}; nothing kept"
            )

            raise SystemExit(message)

    return digest()


def digest() -> str:
    """Return the digest of the pinned files' hashes, as `download` returns it."""

    return hashlib.sha256(
        "".join(f"{sha256}\n" for sha256 in sorted(_opendata_resources())).encode(),
    ).hexdigest()


def _opendata_resources() -> dict[str, tuple[str, str, str, str]]:
    return {
        sha256: (language, licence, base + name, snapshot)
        for language, sha256, licence, base, name, snapshot in tsv_rows(OPENDATA_LANGUAGES, 6)
    }


def _pinned(url: str, target: Path, sha256: str) -> bool:
    try:
        digest = download_file(url, target)
    except OSError as error:
        print(f"opendata-languages: {url}: {error}")

        return False

    if digest != sha256:
        print(f"opendata-languages: {url} no longer matches its pin {sha256}")

    return digest == sha256


def _is_utf8(raw: bytes) -> bool:
    try:
        raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return False

    return True
