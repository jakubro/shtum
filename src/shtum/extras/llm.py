"""A language model on this machine that settles fields whose evidence disagrees."""

from __future__ import annotations

import http.client
import ipaddress
import json
import tomllib
import urllib.request
from collections.abc import Sequence
from importlib import resources
from urllib.parse import urlsplit

from ..taxonomy import Taxonomy
from ..types import Field


__all__ = ["LocalModel"]

_NAME = "llm"
_NONE = "none"
_VALUE_CHARACTERS = 80
_TAXONOMY = Taxonomy()
_SIBLINGS = 40
_LIMIT = 50
_VALUES = 10
_TIMEOUT = 60.0
_MAX_TOKENS = 32
_DESCRIPTIONS = {
    entity: spec["description"]
    for entity, spec in tomllib.loads(
        resources.files("shtum.taxonomy").joinpath("entities.toml").read_text(encoding="utf-8"),
    ).items()
}
_INSTRUCTION = (
    "You classify one field of a dataset by what its values are. Read the sample values first; the "
    "field's name, its table and the fields beside it help only when the values do not settle it, "
    "and a name is often stale or wrong. When the values are of one candidate, answer it even if the "
    "name says another. When the values fit several candidates, answer the most specific one. When "
    "the values hold more than one of the candidates a group covers, answer the group. Answer "
    f'"{_NONE}" only when no candidate describes the values. Answer with JSON: '
    '{"entity": "<candidate>"}.'
)


class LocalModel:
    """Asks a model served on this machine, over the OpenAI-compatible chat completions API.

    `url` is the API's base, such as llama.cpp's `http://127.0.0.1:8080/v1` or Ollama's
    `http://localhost:11434/v1`, and `model` the name it serves the model under. A field is sent
    with its name, its parent path, its siblings' names (40 at most), its type hint, its
    description, and up to `values` of its distinct values, bytes read as UTF-8 as the scanner reads
    them, each cut to 80 characters; candidates go with their descriptions, a group's naming the
    candidates it covers, and the answer is constrained to one of them or `none`. No proxy is used,
    so nothing leaves the machine. At most
    `limit` fields are asked about per `classify` call; None asks about all. Raises `ValueError`
    for a URL whose host is not `localhost`, in 127.0.0.0/8 or `::1`, or whose scheme is not http
    or https, and for a negative `limit` or `values`.
    """

    def __init__(
        self,
        url: str = "http://127.0.0.1:8080/v1",
        model: str = "local",
        *,
        limit: int | None = _LIMIT,
        values: int = _VALUES,
        timeout: float = _TIMEOUT,
    ) -> None:
        parts = urlsplit(url)

        if parts.scheme not in ("http", "https") or not _loopback(parts.hostname or ""):
            raise ValueError(
                f"{url!r} is not on this machine: the URL must be http or https to localhost, "
                "127.0.0.0/8 or ::1, so sampled values never leave it",
            )

        if (limit is not None and limit < 0) or values < 0:
            raise ValueError(f"limit and values must not be negative, not {limit!r} and {values!r}")

        self._endpoint = url.rstrip("/") + "/chat/completions"
        self._model = model
        self._limit = limit
        self._values = values
        self._timeout = timeout
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._asked = 0
        self._unparseable = 0

    @property
    def name(self) -> str:
        """`llm`, the detector its signals name."""

        return _NAME

    @property
    def limit(self) -> int | None:
        """The most fields one `classify` call asks about; None for all of them."""

        return self._limit

    @property
    def asked(self) -> int:
        """How many fields it has been asked about."""

        return self._asked

    @property
    def unparseable(self) -> int:
        """How many answers named no candidate and no `none`, or were not the JSON asked for."""

        return self._unparseable

    def settle(
        self,
        field: Field,
        siblings: Sequence[Field],
        candidates: Sequence[str],
    ) -> str | None:
        """Return the candidate the model picks for `field`, `none`, or None when it misanswers.

        Raises `OSError` when the model does not answer, answers with an HTTP error, or sends a
        reply that is not well-formed HTTP.
        """

        self._asked += 1
        allowed = [*candidates, _NONE]
        body = {
            "model": self._model,
            "temperature": 0,
            "max_tokens": _MAX_TOKENS,
            "messages": [
                {"role": "system", "content": _INSTRUCTION},
                {"role": "user", "content": self._question(field, siblings, candidates)},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "field",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {"entity": {"type": "string", "enum": allowed}},
                        "required": ["entity"],
                        "additionalProperties": False,
                    },
                },
            },
        }
        request = urllib.request.Request(
            self._endpoint,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )

        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                raw = response.read()
        except http.client.HTTPException as error:
            raise ConnectionError(
                f"{self._endpoint} sent a broken HTTP reply: {error!r}",
            ) from error

        try:
            answer = json.loads(json.loads(raw)["choices"][0]["message"]["content"])["entity"]
        except (ValueError, KeyError, IndexError, TypeError):
            answer = None

        if answer not in allowed:
            self._unparseable += 1

            return None

        return answer

    def _question(self, field: Field, siblings: Sequence[Field], candidates: Sequence[str]) -> str:
        distinct = dict.fromkeys(
            _text(value)[:_VALUE_CHARACTERS] for value in field.values if value is not None
        )
        sample = [value for value in distinct if value.strip()][: self._values]
        lines = [
            f"Field: {field.path[-1]}",
            f"Table: {'.'.join(field.path[:-1]) or '-'}",
            f"Fields beside it: {', '.join(s.path[-1] for s in siblings[:_SIBLINGS]) or '-'}",
            f"Type: {field.type_hint or '-'}",
            f"Description: {field.description or '-'}",
            f"Sample values: {json.dumps(sample, ensure_ascii=False)}",
            "Candidates:",
            *(f"- {entity}: {_described(entity, candidates)}" for entity in candidates),
            f"- {_NONE}: none of the above",
        ]

        return "\n".join(lines)


def _described(entity: str, candidates: Sequence[str]) -> str:
    described = _DESCRIPTIONS.get(entity, entity)
    covered = [other for other in candidates if entity in _ancestors(other)]

    return f"{described} A group covering {', '.join(covered)}." if covered else described


def _ancestors(entity: str) -> tuple[str, ...]:
    try:
        return _TAXONOMY.ancestors(entity)
    except KeyError:
        # A caller's own entity, which only the scanner's extended taxonomy holds.
        return ()


def _text(value: object) -> str:
    if isinstance(value, bytes | bytearray | memoryview):
        return bytes(value).decode(errors="replace")

    return str(value)


def _loopback(host: str) -> bool:
    if host == "localhost":
        return True

    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
