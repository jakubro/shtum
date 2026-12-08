"""A local model's answers, recorded once and replayed: adjudication measured with no server.

`adjudicated.tsv` holds one row per model and question: the model's label, the sha256 of the
messages it was sent, and the answer as its position among the answers the request allowed, or, for
one outside them, its content as a JSON string. The endpoint below speaks the chat completions API on
127.0.0.1: it replays the recorded answers, or records new ones by asking a model served elsewhere
on this machine.
"""

from __future__ import annotations

import hashlib
import json
import threading
import urllib.request
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import TracebackType
from typing import Any, Self


ANSWERS = Path(__file__).with_name("adjudicated.tsv")
MODELS = {
    "qwen3-4b": "Qwen3-4B Instruct 2507, Q4_K_M",
    "qwen3-14b": "Qwen3-14B, Q4_K_M, thinking off",
}


class Endpoint:
    """Answers `model`'s recorded questions; with `upstream`, asks it the others and records them."""

    def __init__(self, model: str, upstream: str | None = None) -> None:
        self.model = model
        self.missing: list[str] = []
        self.recorded: dict[str, str] = {}
        known = {key: content for (label, key), content in read().items() if label == model}
        endpoint = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                body = json.loads(raw)
                question = question_key(body)
                allowed = body["response_format"]["json_schema"]["schema"]["properties"]["entity"]
                stored = known.get(question) or endpoint.recorded.get(question)

                if stored is None and upstream is not None:
                    stored = _stored(_ask(upstream, raw), allowed["enum"])
                    endpoint.recorded[question] = stored

                if stored is None:
                    endpoint.missing.append(question)
                    self.send_error(503, "no recorded answer")

                    return

                content = _content(stored, allowed["enum"])

                payload = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format: str, *args: object) -> None:
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def __enter__(self) -> Self:
        """Serve until the block ends."""

        return self

    def __exit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """Stop serving."""

        self._server.shutdown()
        self._server.server_close()

    @property
    def url(self) -> str:
        """The API base, for `LocalModel(url, ...)`."""

        return f"http://127.0.0.1:{self._server.server_address[1]}/v1"


def question_key(body: Mapping[str, Any]) -> str:
    """The sha256 of a request's messages, which hold the instruction and the whole question."""

    messages = json.dumps(body["messages"], ensure_ascii=False, sort_keys=True)

    return hashlib.sha256(messages.encode()).hexdigest()


def read() -> dict[tuple[str, str], str]:
    """Every recorded answer, by model label and question."""

    if not ANSWERS.exists():
        return {}

    rows = (line.split("\t") for line in ANSWERS.read_text(encoding="utf-8").splitlines())

    return {(model, key): answer for model, key, answer in rows}


def write(model: str, answers: Mapping[str, str]) -> None:
    """Add `model`'s `answers` to the recording, keeping it sorted."""

    rows = {**read(), **{(model, key): answer for key, answer in answers.items()}}
    lines = [f"{label}\t{key}\t{answer}" for (label, key), answer in sorted(rows.items())]
    ANSWERS.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _stored(content: str, allowed: list[str]) -> str:
    try:
        entity = json.loads(content)["entity"]
    except (ValueError, KeyError, TypeError):
        entity = None

    return str(allowed.index(entity)) if entity in allowed else json.dumps(content)


def _content(stored: str, allowed: list[str]) -> str:
    if stored.isdigit():
        return json.dumps({"entity": allowed[int(stored)]})

    return json.loads(stored)


def _ask(upstream: str, raw: bytes) -> str:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        upstream.rstrip("/") + "/chat/completions",
        data=raw,
        headers={"Content-Type": "application/json"},
    )

    with opener.open(request, timeout=1800) as response:
        return json.loads(response.read())["choices"][0]["message"]["content"]
