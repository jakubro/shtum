"""The readers of each file format: the fields a file's bytes hold, by its name's suffix."""

from __future__ import annotations

import configparser
import csv
import io
import json
import re
import tomllib
from collections.abc import Callable, Iterator, Sequence
from pathlib import PurePosixPath
from typing import Any
from xml.parsers import expat

from ..types import Field


__all__ = ["decoded", "reader_for"]

_TABLES: dict[str, dict[str, Any]] = {
    ".csv": {"delimiter": ","},
    ".tsv": {"delimiter": "\t", "quoting": csv.QUOTE_NONE},
}
_FIELD_LIMIT = 2**31 - 1


def reader_for(lower: str) -> Callable[[bytes, str], Iterator[Field]] | None:
    """Return the reader for the lowercased file name `lower`, or None when its format has none."""

    return _READERS.get(PurePosixPath(lower).suffix) or (_dotenv if _is_dotenv(lower) else None)


def decoded(data: bytes) -> str:
    """Return `data` as UTF-8 text, a byte order mark dropped; raise for non-UTF-8 bytes."""

    return data.decode("utf-8-sig")


def _table(data: bytes, stem: str, options: dict[str, Any]) -> Iterator[Field]:
    csv.field_size_limit(_FIELD_LIMIT)
    rows = list(csv.reader(io.StringIO(decoded(data), newline=""), **options))
    header = rows[0] if rows else []
    names = _column_names(header, max(map(len, rows), default=0))
    columns: dict[str, list[object]] = {name: [] for name in names[: len(header)]}

    for row in rows[1:]:
        for name, cell in zip(names, row, strict=False):
            if cell:
                columns.setdefault(name, []).append(cell)

    yield from (Field((stem, name), tuple(values)) for name, values in columns.items())


def _json(data: bytes, stem: str) -> Iterator[Field]:
    yield from _fields(stem, [json.loads(decoded(data), object_pairs_hook=tuple)])


def _json_lines(data: bytes, stem: str) -> Iterator[Field]:
    yield from _fields(
        stem,
        [
            json.loads(line, object_pairs_hook=tuple)
            for line in decoded(data).split("\n")
            if line.strip()
        ],
    )


def _fields(stem: str, documents: Sequence[Any]) -> Iterator[Field]:
    columns: dict[tuple[str, ...], list[object]] = {}

    for document in documents:
        _flatten(document, (), columns)

    yield from (Field((stem, *key), tuple(values)) for key, values in columns.items())


def _flatten(
    value: Any,
    key: tuple[str, ...],
    columns: dict[tuple[str, ...], list[object]],
) -> None:
    # An object is a tuple of its pairs, so a repeated key keeps every value. A key holding
    # nothing - null, an empty object or list - is a field without values, so its name is read.
    if isinstance(value, tuple) and value:
        for name, inner in value:
            _flatten(inner, (*key, str(name)), columns)
    elif isinstance(value, list) and value:
        for inner in value:
            _flatten(inner, key, columns)
    elif key:
        values = columns.setdefault(key, [])
        values += [] if value is None or value in ((), []) else [value]


def _parquet(data: bytes, stem: str) -> Iterator[Field]:
    try:
        import pyarrow.parquet
    except ImportError as error:
        message = "reading Parquet needs its extra: pip install shtum[parquet]"

        raise ImportError(message) from error

    from ..frames import frame_fields

    fields, _ = frame_fields(pyarrow.parquet.read_table(io.BytesIO(data)), (stem,))

    yield from fields


def _yaml(data: bytes, stem: str) -> Iterator[Field]:
    try:
        from ruamel.yaml import YAML
        from ruamel.yaml.error import YAMLError
    except ImportError as error:
        message = "reading YAML needs its extra: pip install shtum[yaml]"

        raise ImportError(message) from error

    try:
        documents = list(YAML(typ="safe").load_all(decoded(data)))
    except YAMLError as error:
        message = f"not YAML: {error}"

        raise ValueError(message) from error

    yield from _fields(stem, [_pairs_of(document) for document in documents])


def _toml(data: bytes, stem: str) -> Iterator[Field]:
    yield from _fields(stem, [_pairs_of(tomllib.loads(decoded(data)))])


def _pairs_of(value: Any) -> Any:
    if isinstance(value, dict):
        return tuple((str(key), _pairs_of(inner)) for key, inner in value.items())

    if isinstance(value, list | tuple):
        return [_pairs_of(inner) for inner in value]

    return value


_DOTENV_RE = re.compile(
    r"^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_.-]*)[ \t]*=[ \t]*"
    r"(\"(?:[^\"\\]|\\.)*\"|'[^']*'|[^#\n]*?)[ \t]*(?:#.*)?$",
    re.MULTILINE,
)


def _dotenv(data: bytes, stem: str) -> Iterator[Field]:
    columns: dict[str, list[object]] = {}

    for key, value in _DOTENV_RE.findall(decoded(data)):
        unquoted = value[1:-1] if value[:1] in "\"'" and value[-1:] == value[:1] else value
        columns.setdefault(key, []).extend([unquoted] if unquoted else [])

    yield from (Field((stem, key), tuple(values)) for key, values in columns.items())


def _is_dotenv(lower: str) -> bool:
    name = PurePosixPath(lower).name

    return name == ".env" or name.startswith(".env.") or name.endswith(".env")


def _ini(data: bytes, stem: str) -> Iterator[Field]:
    parser = configparser.RawConfigParser(strict=False, delimiters=("=", ":"))

    try:
        parser.read_string(decoded(data))
    except configparser.Error as error:
        message = f"not INI: {error}"

        raise ValueError(message) from error

    for section in parser.sections():
        for key, value in parser.items(section):
            yield Field((stem, section, key), (value,) if value else ())


_PROPERTY_RE = re.compile(r"^[ \t]*([^\s=:#!][^=:]*?)[ \t]*[=:][ \t]*(.*)$")


def _properties(data: bytes, stem: str) -> Iterator[Field]:
    columns: dict[str, list[object]] = {}
    pending = ""

    for line in decoded(data).splitlines():
        line = pending + line.lstrip() if pending else line
        pending = ""

        if line.endswith("\\") and not line.endswith("\\\\"):
            pending = line[:-1]
            continue

        if line.lstrip().startswith(("#", "!")) or not (match := _PROPERTY_RE.match(line)):
            continue

        key, value = match.groups()
        columns.setdefault(key, []).extend([value] if value else [])

    yield from (Field((stem, key), tuple(values)) for key, values in columns.items())


_INSERT_RE = re.compile(
    r"\bINSERT\s+INTO\s+(?P<table>[\w.\"`\[\]]+)\s*(?:\((?P<columns>[^()]*)\)\s*)?VALUES\s*",
    re.IGNORECASE,
)
_COPY_RE = re.compile(
    r"^COPY\s+(?P<table>[\w.\"`\[\]]+)\s*\((?P<columns>[^()]*)\)\s+FROM\s+stdin;?[ \t]*\n",
    re.IGNORECASE | re.MULTILINE,
)
_SQL_LITERAL_RE = re.compile(r"\s*('(?:[^'\\]|''|\\.)*'|[^,()']+?)\s*(?=[,)])")
_COPY_ESCAPES = {"\\t": "\t", "\\n": "\n", "\\r": "\r", "\\\\": "\\"}


def _sql(data: bytes, stem: str) -> Iterator[Field]:
    text = decoded(data)
    columns: dict[tuple[str, str], list[object]] = {}

    for statement in _INSERT_RE.finditer(text):
        table = _identifier(statement.group("table"))
        names = [_identifier(c) for c in (statement.group("columns") or "").split(",") if c.strip()]
        position = statement.end()

        while position < len(text) and text[position] == "(":
            values, position = _tuple(text, position + 1)
            keys = names or [f"#{index + 1}" for index in range(len(values))]

            for name, value in zip(keys, values, strict=False):
                columns.setdefault((table, name), []).extend([] if value is None else [value])

            separator = re.compile(r"\s*,\s*").match(text, position)

            if separator is None:
                break

            position = separator.end()

    for block in _COPY_RE.finditer(text):
        table = _identifier(block.group("table"))
        names = [_identifier(c) for c in block.group("columns").split(",")]
        end = text.find("\n\\.", block.end())

        for line in text[block.end() : len(text) if end == -1 else end].split("\n"):
            for name, cell in zip(names, line.split("\t"), strict=False):
                if cell and cell != "\\N":
                    value = re.sub(r"\\[tnr\\]", lambda m: _COPY_ESCAPES[m.group()], cell)
                    columns.setdefault((table, name), []).append(value)

    yield from (Field((stem, *key), tuple(values)) for key, values in columns.items())


def _tuple(text: str, position: int) -> tuple[list[str | None], int]:
    values: list[str | None] = []

    while (match := _SQL_LITERAL_RE.match(text, position)) is not None:
        literal = match.group(1)

        if literal.startswith("'"):
            values.append(literal[1:-1].replace("''", "'"))
        else:
            values.append(None if literal.upper() == "NULL" else literal)

        position = match.end()

        if text[position : position + 1] == ",":
            position += 1
            continue

        break

    return values, position + 1


def _identifier(name: str) -> str:
    return name.strip().split(".")[-1].strip('"`[]')


def _xlsx(data: bytes, stem: str) -> Iterator[Field]:
    try:
        from python_calamine import CalamineWorkbook
    except ImportError as error:
        message = "reading XLSX needs its extra: pip install shtum[xlsx]"

        raise ImportError(message) from error

    workbook = CalamineWorkbook.from_filelike(io.BytesIO(data))

    for sheet in workbook.sheet_names:
        rows = workbook.get_sheet_by_name(sheet).to_python(skip_empty_area=True)
        header = [str(cell) if cell not in (None, "") else "" for cell in (rows[0] if rows else [])]
        names = _column_names(header, max(map(len, rows), default=0))
        columns: dict[str, list[object]] = {name: [] for name in names[: len(header)]}

        for row in rows[1:]:
            for name, cell in zip(names, row, strict=False):
                if cell not in (None, ""):
                    columns.setdefault(name, []).append(cell)

        yield from (Field((stem, sheet, name), tuple(values)) for name, values in columns.items())


def _xml(data: bytes, stem: str) -> Iterator[Field]:
    columns: dict[tuple[str, ...], list[object]] = {}
    path: list[str] = []
    texts: list[list[str]] = []

    def refuse(*_: object) -> int:
        message = "an XML file declaring an entity is refused rather than expanded"

        raise ValueError(message)

    def start(name: str, attributes: dict[str, str]) -> None:
        path.append(name)
        texts.append([])

        for attribute, value in attributes.items():
            columns.setdefault((*path, f"@{attribute}"), []).extend([value] if value else [])

    def end(_: str) -> None:
        text = "".join(texts.pop()).strip()

        if text:
            columns.setdefault(tuple(path), []).append(text)

        path.pop()

    parser = expat.ParserCreate()
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    parser.EntityDeclHandler = refuse
    parser.ExternalEntityRefHandler = refuse
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = lambda text: texts[-1].append(text) if texts else None

    try:
        parser.Parse(data, True)
    except expat.ExpatError as error:
        message = f"not XML: {error}"

        raise ValueError(message) from error

    yield from (Field((stem, *key), tuple(values)) for key, values in columns.items())


def _column_names(header: Sequence[str], width: int) -> list[str]:
    taken = set(header)
    first = {name: position for position, name in reversed(list(enumerate(header)))}
    names = []

    for position in range(width):
        name = header[position] if position < len(header) else ""

        if not name or first[name] != position:
            name = f"{name}#{position + 1}"

            while name in taken:
                name += f"#{position + 1}"

        taken.add(name)
        names.append(name)

    return names


_READERS: dict[str, Callable[[bytes, str], Iterator[Field]]] = {
    ".csv": lambda data, stem: _table(data, stem, _TABLES[".csv"]),
    ".tsv": lambda data, stem: _table(data, stem, _TABLES[".tsv"]),
    ".json": _json,
    ".jsonl": _json_lines,
    ".ndjson": _json_lines,
    ".parquet": _parquet,
    ".yaml": _yaml,
    ".yml": _yaml,
    ".toml": _toml,
    ".ini": _ini,
    ".cfg": _ini,
    ".properties": _properties,
    ".sql": _sql,
    ".xlsx": _xlsx,
    ".xml": _xml,
}
