"""Convert PIIMB's sentences into lines of expected masked spans, MAPA's English documents only."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from .records import Outputs


REVISION = "5f47fff823b3fd7138cfed39e25ca24af8549e25"
URL = f"https://huggingface.co/datasets/piimb/pii-masking-benchmark/resolve/{REVISION}/data/test_sentences.jsonl"
DIGEST = "5ff46f3a80316318794f94596fa374060d70f2f32a85909f958cbabc70bae41f"
MAPA = "mapa-eur-lex"
ENGLISH_TASKS = ("ai4privacy-en", "gretel", "nemotron-pii", "privy")
_ENGLISH = "en"
_GENERATOR = "the dataset's generator"
TASKS = {
    "ai4privacy-en": ("Ai4Privacy OpenPII 1M", _GENERATOR),
    "ai4privacy-multi": ("Ai4Privacy OpenPII 1M", _GENERATOR),
    "nemotron-pii": ("NVIDIA Nemotron-PII", _GENERATOR),
    "gretel": ("Gretel PII Masking EN v1", _GENERATOR),
    "privy": ("Privy", _GENERATOR),
    MAPA: ("MAPA EUR-LEX PII", "PIIMB's maintainer, by hand, on the English documents"),
}
_MAPA_REASON = (
    "the other 20 languages are labelled by an LLM projecting two hand-annotated English documents, "
    "and published numbers count only labels from people or the data's own markup"
)


def convert(source: Path) -> tuple[Outputs, dict[str, object]]:
    """Convert the sentences file into lines of text and spans, MAPA's other languages dropped."""

    lines: list[dict[str, Any]] = []
    dropped: Counter[str] = Counter()

    with source.open(encoding="utf-8", newline="\n") as handle:
        for raw in handle:
            row = json.loads(raw)
            task = row["task_name"]

            if task not in TASKS:
                message = f"piimb: task with no decision: {task!r}"

                raise SystemExit(message)

            if task == MAPA and row["language"] != _ENGLISH:
                dropped[row["language"]] += 1

                continue

            spans = [[entity["start"], entity["end"]] for entity in row["entities"]]
            lines.append(
                {"task": task, "language": row["language"], "text": row["text"], "spans": spans},
            )

    conversion = {
        "revision": REVISION,
        "tasks": {
            task: {
                "source": source_name,
                "labelled_by": labelled_by,
                "sentences": sum(line["task"] == task for line in lines),
                "characters": sum(len(line["text"]) for line in lines if line["task"] == task),
            }
            for task, (source_name, labelled_by) in TASKS.items()
        },
        "dropped": {
            MAPA: {
                "languages": sorted(dropped),
                "sentences": sum(dropped.values()),
                "reason": _MAPA_REASON,
            },
        },
    }

    return {"lines": lines}, conversion
