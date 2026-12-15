"""Person names, street addresses and special categories in free text, found by a local model."""

from __future__ import annotations

import os
import re
import shlex
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING

from ._model import COMMAND, FILES, LABELS, MODEL, default_directory
from .._jit_warning import without_jit_script_warning
from ...types import Finding


if TYPE_CHECKING:
    from gliner import GLiNER
    from gliner.model import BaseEncoderGLiNER


__all__ = ["NER"]

_NAME = "ner"
_ENTITIES = frozenset(entity for entity in LABELS.values() if entity)
_WINDOW = 300
_STRIDE = 250
_BATCH = 16
_TEXT_RE = re.compile(r"[^\W\d_]{2,}\s+[^\W\d_]{2,}")
_WORD_RE = re.compile(r"\w+(?:[-_]\w+)*|\S")


class NER:
    """Finds person names, street addresses and special categories in free text; opt-in.

    The special categories are health, religion, political opinion, sexual orientation, ethnicity
    and biometric data.

    `model=None` reads the default model, nvidia/gliner-PII under the NVIDIA Open Model License,
    from `shtum/models/gliner-pii` under `$XDG_CACHE_HOME`, or `~/.cache` when it is unset; a path
    reads the model in that directory. Nothing is ever downloaded here: `python -m shtum.extras.ner`
    fetches the default model's pinned files, checking each one's SHA-256, and `--to DIR` writes
    them elsewhere. The model is read at the first text that reaches it, not when the detector is
    built. Only a value holding two words of letters in a row reaches the model, in windows
    of 300 words and punctuation marks, `batch_size` windows at a time. A finding scores the model's
    confidence, at least 0.5; parts of a name separated only by spaces become one name, and
    findings of one entity that overlap where two windows meet become one. Raises `ImportError`
    naming the extra when it is not installed, `FileNotFoundError` naming the command that fetches
    the model when the directory lacks one, and `ValueError` for a batch size under 1.
    """

    def __init__(
        self,
        model: str | os.PathLike[str] | None = None,
        *,
        batch_size: int = _BATCH,
    ) -> None:
        if batch_size < 1:
            raise ValueError(f"batch_size must be at least 1, not {batch_size!r}")

        try:
            with without_jit_script_warning():
                from gliner import GLiNER
        except ImportError as error:
            raise ImportError("the NER detector needs its extra: pip install shtum[ner]") from error

        directory = default_directory() if model is None else Path(model)

        if missing := [str(f["path"]) for f in FILES if not (directory / str(f["path"])).is_file()]:
            fetch = COMMAND if model is None else f"{COMMAND} --to {shlex.quote(str(directory))}"

            raise FileNotFoundError(
                f"no NER model in {directory} (missing {', '.join(missing)}); "
                f"fetch it with: {fetch}",
            )

        self._gliner: type[GLiNER] = GLiNER
        self._directory = directory
        self._batch_size = batch_size

    @property
    def name(self) -> str:
        """`ner`."""

        return _NAME

    @property
    def entities(self) -> frozenset[str]:
        """Every entity the model's labels map to."""

        return _ENTITIES

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Return the names, addresses and special categories in each text, one list per text."""

        windows = [
            (index, start, text[start:end])
            for index, text in enumerate(texts)
            if _TEXT_RE.search(text)
            for start, end in _windows(text)
        ]
        windows.sort(key=lambda window: len(window[2]), reverse=True)
        best: list[dict[tuple[str, int, int], float]] = [{} for _ in texts]

        for at in range(0, len(windows), self._batch_size):
            batch = windows[at : at + self._batch_size]
            results = self._model.inference(
                [window for _, _, window in batch],
                list(LABELS),
                threshold=float(MODEL["threshold"]),
                batch_size=len(batch),
            )

            for (index, offset, _), found in zip(batch, results, strict=True):
                for item in found:
                    if entity := LABELS.get(item["label"]):
                        key = (entity, offset + item["start"], offset + item["end"])
                        best[index][key] = max(best[index].get(key, 0.0), item["score"])

        return [_joined(text, spans) for text, spans in zip(texts, best, strict=True)]

    @cached_property
    def _model(self) -> BaseEncoderGLiNER:
        return self._gliner.from_pretrained(str(self._directory), local_files_only=True)


def _windows(text: str) -> list[tuple[int, int]]:
    starts = [match.start() for match in _WORD_RE.finditer(text)]
    windows = []

    for first in range(0, len(starts), _STRIDE):
        last = first + _WINDOW
        windows.append((starts[first], starts[last] if last < len(starts) else len(text)))

        if last >= len(starts):
            break

    return windows


def _joined(text: str, spans: dict[tuple[str, int, int], float]) -> list[Finding]:
    found: list[Finding] = []

    for (entity, start, end), score in sorted(spans.items(), key=lambda item: item[0][1:]):
        last = found[-1] if found else None

        if (
            last is not None
            and entity == last.entity
            and (
                start < last.end
                or (entity == "person_name" and not text[last.end : start].strip(" "))
            )
        ):
            found[-1] = Finding(
                entity,
                last.start,
                max(last.end, end),
                max(last.score, score),
                _NAME,
            )
        else:
            found.append(Finding(entity, start, end, score, _NAME))

    return found
