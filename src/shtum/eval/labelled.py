"""Labelled fields and strings, and the JSON Lines files that hold them."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from ..types import Field


_FIELD_KEYS = frozenset({"path", "values", "type_hint", "description", "entity"})
_FIELD_REQUIRED = frozenset({"path", "entity"})
_STRING_KEYS = frozenset({"text", "spans"})
_SPAN_KEYS = frozenset({"start", "end", "entity"})

_T = TypeVar("_T")


@dataclass(frozen=True)
class Span:
    """An expected finding: `start` and `end` count code points into the labelled string."""

    start: int
    end: int
    entity: str


@dataclass(frozen=True)
class LabelledField:
    """A field and the entity it holds, or None for a field holding nothing sensitive."""

    field: Field
    entity: str | None


@dataclass(frozen=True)
class LabelledString:
    """A string and every span in it a detector should find."""

    text: str
    spans: tuple[Span, ...]


def load_fields(path: str | Path) -> list[LabelledField]:
    """Read labelled fields, one JSON object per line.

    Each object holds `path` (a list of strings) and `entity` (a string or null), and may hold
    `values`, `type_hint` and `description`. Raises `ValueError` naming the file and line of the
    first malformed object.
    """

    return [_field(record, where) for record, where in _records(Path(path))]


def load_strings(path: str | Path) -> list[LabelledString]:
    """Read labelled strings: per line, `text` and `spans` of `start`, `end` and `entity`.

    Raises `ValueError` naming the file and line of the first malformed object.
    """

    return [_string(record, where) for record, where in _records(Path(path))]


def write_fields(fields: Iterable[LabelledField], path: str | Path) -> None:
    """Write labelled fields in the format `load_fields` reads; values must be JSON values."""

    records = (
        {
            "path": list(item.field.path),
            "values": list(item.field.values),
            "type_hint": item.field.type_hint,
            "description": item.field.description,
            "entity": item.entity,
        }
        for item in fields
    )
    _write(records, Path(path))


def write_strings(strings: Iterable[LabelledString], path: str | Path) -> None:
    """Write labelled strings in the format `load_strings` reads."""

    records = (
        {
            "text": item.text,
            "spans": [{"start": s.start, "end": s.end, "entity": s.entity} for s in item.spans],
        }
        for item in strings
    )
    _write(records, Path(path))


def _records(path: Path) -> Iterable[tuple[dict[str, object], str]]:
    for number, raw in enumerate(path.read_bytes().splitlines(), 1):
        where = f"{path}:{number}"

        try:
            line = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            message = f"{where}: not UTF-8 text ({error.reason} at byte {error.start})"

            raise ValueError(message) from error

        if not line.strip():
            continue

        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            message = f"{where}: not a JSON object ({error.msg})"

            raise ValueError(message) from error

        yield _typed(record, dict, "each line must be a JSON object", where), where


def _field(record: dict[str, object], where: str) -> LabelledField:
    _require_keys(record, _FIELD_KEYS, _FIELD_REQUIRED, where)
    path = _typed(record["path"], list, "`path` must be a list", where)

    if not path or not all(isinstance(segment, str) for segment in path):
        message = f"{where}: `path` must be a non-empty list of strings"

        raise ValueError(message)

    field = Field(
        path=tuple(path),
        values=tuple(_typed(record.get("values", []), list, "`values` must be a list", where)),
        type_hint=_optional_string(record.get("type_hint"), "type_hint", where),
        description=_optional_string(record.get("description"), "description", where),
    )

    return LabelledField(field=field, entity=_optional_string(record["entity"], "entity", where))


def _string(record: dict[str, object], where: str) -> LabelledString:
    _require_keys(record, _STRING_KEYS, _STRING_KEYS, where)
    text = _typed(record["text"], str, "`text` must be a string", where)
    spans = _typed(record["spans"], list, "`spans` must be a list", where)

    return LabelledString(text=text, spans=tuple(_span(span, text, where) for span in spans))


def _span(item: object, text: str, where: str) -> Span:
    span = _typed(item, dict, "every span must be a JSON object", where)
    _require_keys(span, _SPAN_KEYS, _SPAN_KEYS, where)
    start, end = span["start"], span["end"]
    entity = _typed(span["entity"], str, "a span's `entity` must be a string", where)

    if not (
        isinstance(start, int)
        and isinstance(end, int)
        and not isinstance(start, bool)
        and not isinstance(end, bool)
        and 0 <= start < end <= len(text)
    ):
        message = f"{where}: span {start!r}-{end!r} is not inside a text of {len(text)} code points"

        raise ValueError(message)

    return Span(start=start, end=end, entity=entity)


def _typed(value: object, kind: type[_T], requirement: str, where: str) -> _T:
    if isinstance(value, kind):
        return value

    message = f"{where}: {requirement}"

    raise ValueError(message)


def _optional_string(value: object, key: str, where: str) -> str | None:
    return None if value is None else _typed(value, str, f"`{key}` must be a string or null", where)


def _require_keys(
    record: dict[str, object],
    allowed: frozenset[str],
    required: frozenset[str],
    where: str,
) -> None:
    if unknown := sorted(set(record) - allowed):
        message = f"{where}: unknown keys {unknown!r}; expected some of {sorted(allowed)!r}"

        raise ValueError(message)

    if missing := sorted(required - set(record)):
        message = f"{where}: missing keys {missing!r}"

        raise ValueError(message)


def _write(records: Iterable[Mapping[str, object]], path: Path) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
