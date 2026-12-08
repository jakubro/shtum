"""Files read as fields or as text: what a file holds, by its name, for `classify` and `scan`.

`read` turns a file into documents: one per file, per archive member, per notebook cell. A
structured file - CSV, TSV, JSON, JSON Lines, Parquet, YAML, TOML, `.env`, INI, `.properties`, an
SQL dump, XLSX, XML - gives fields, each named by its key path; any other UTF-8 file gives text.
"""

from __future__ import annotations

import gzip
import io
import json
import os
import tarfile
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from ._formats import decoded, reader_for
from ..types import Field


__all__ = ["Document", "read"]

MAX_MEMBER = 256 * 1024 * 1024
MAX_ARCHIVE = 1024 * 1024 * 1024
MAX_DEPTH = 3
MAX_MEMBERS = 100_000

_BINARY_PROBE = 8192
_ARCHIVES = (".zip", ".tar", ".tar.gz", ".tgz", ".gz")


@dataclass(frozen=True)
class Document:
    """One file, archive member or notebook cell: its fields when structured, else its text.

    `name` locates it: the file's path as given, an archive member after the archive's name and a
    colon (`exports.zip:people.csv`), a notebook cell after a colon (`analysis.ipynb:cell-3`).
    `text` is None for a structured document, whose `fields` each carry the file's stem, then the
    key path naming the field: `people.csv` gives `("people", "email")`.
    """

    name: str
    fields: tuple[Field, ...] = ()
    text: str | None = None


def read(path: str | os.PathLike[str], name: str | None = None) -> list[Document]:
    """The documents the file at `path` holds, named from `name`, or the path as given.

    A binary file, one that is not UTF-8 or a member of an archive that is neither, gives no
    document. Raises `ValueError` for a file its format cannot parse, an XML file declaring an
    entity, or an archive past its limits - members of 256 MiB, 1 GiB in all, 100,000 members,
    three archives deep - `ImportError` naming the extra a format needs, and `OSError` when it
    cannot be read.
    """

    path = Path(path)

    return list(_documents(path.read_bytes(), path.name, str(path) if name is None else name, 0))


def _documents(data: bytes, filename: str, name: str, depth: int) -> Iterator[Document]:
    lower = filename.lower()
    archive = next((suffix for suffix in _ARCHIVES if lower.endswith(suffix)), None)

    if archive is not None:
        if depth >= MAX_DEPTH:
            message = f"archives nested more than {MAX_DEPTH} deep"

            raise ValueError(message)

        for member, content in _members(data, archive, filename):
            yield from _documents(
                content,
                PurePosixPath(member).name,
                f"{name}:{member}",
                depth + 1,
            )

        return

    suffix = PurePosixPath(lower).suffix
    stem = PurePosixPath(filename).stem

    if reader := reader_for(lower):
        yield Document(name, tuple(reader(data, stem)))
    elif suffix == ".ipynb":
        yield from _notebook(data, name)
    elif (text := _text(data)) is not None:
        yield Document(name, (), text)


def _members(data: bytes, archive: str, filename: str) -> Iterator[tuple[str, bytes]]:
    budget = _Budget(filename)

    if archive == ".zip":
        with zipfile.ZipFile(io.BytesIO(data)) as opened:
            for info in opened.infolist():
                if not info.is_dir():
                    budget.member(info.filename)

                    with opened.open(info) as handle:
                        yield info.filename, budget.read(handle)

    elif archive == ".gz":
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as handle:
            inner = filename[: -len(".gz")]
            budget.member(inner)

            yield PurePosixPath(inner).name, budget.read(handle)

    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as opened:
            for info in opened:
                if info.isfile() and (handle := opened.extractfile(info)) is not None:
                    budget.member(info.name)

                    yield info.name, budget.read(handle)


class _Budget:
    def __init__(self, archive: str) -> None:
        self._archive = archive
        self._members = 0
        self._total = 0

    def member(self, name: str) -> None:
        self._members += 1

        if self._members > MAX_MEMBERS:
            message = f"{self._archive} holds more than {MAX_MEMBERS} members"

            raise ValueError(message)

    def read(self, handle: io.BufferedIOBase | Any) -> bytes:
        content = handle.read(MAX_MEMBER + 1)
        self._total += len(content)

        if len(content) > MAX_MEMBER or self._total > MAX_ARCHIVE:
            message = (
                f"{self._archive} decompresses past {MAX_MEMBER >> 20} MiB a member or "
                f"{MAX_ARCHIVE >> 20} MiB in all, so it is refused rather than read"
            )

            raise ValueError(message)

        return content


def _text(data: bytes) -> str | None:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None

    return None if "\0" in text[:_BINARY_PROBE] else text


_TEXT_OUTPUTS = ("text/plain", "text/markdown", "text/html", "application/json")


def _notebook(data: bytes, name: str) -> Iterator[Document]:
    try:
        notebook = json.loads(decoded(data))
    except json.JSONDecodeError as error:
        message = f"not a notebook: {error}"

        raise ValueError(message) from error

    for number, cell in enumerate(notebook.get("cells", []), 1):
        parts = [_joined(cell.get("source", ""))]

        for output in cell.get("outputs", []):
            parts.append(_joined(output.get("text", "")))
            parts += [
                _joined(value)
                for kind, value in output.get("data", {}).items()
                if kind in _TEXT_OUTPUTS
            ]

        text = "\n".join(part.rstrip("\n") for part in parts if part.strip())
        yield Document(f"{name}:cell-{number}", (), text)


def _joined(value: object) -> str:
    if isinstance(value, list):
        return "".join(map(str, value))

    return value if isinstance(value, str) else json.dumps(value)
