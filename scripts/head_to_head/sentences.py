"""Count the characters shtum masks in each PIIMB sentence, with and without the NER extra."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from scripts import progress
from scripts.datasets.piimb import TASKS
from tests.eval._masking import masking_counts
from .rows import NER_CHARACTERS, Counts
from .section import BASELINE
from .tools import default_findings, ner_sentences
from .work import parallel


CONFIGURATIONS = ("Default install", "NER extra")
_ENTITY = "pii"
_KEYS = ("support", "predicted", "correct", "text")
Sentences = dict[str, dict[str, list[tuple[int, int, int, int]]]]
STEPS = tuple(f"piimb {task}: {name}" for task in TASKS for name in CONFIGURATIONS)


def sentence_counts() -> Sentences:
    """Return, per configuration and PIIMB task, each sentence's characters to mask, masked, masked rightly and in total.

    The default install's counts summed over a task must equal the baseline's, else this exits naming the task.
    """

    from tests.eval._harness import MASKED, piimb_lines

    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    held: Sentences = {name: {} for name in CONFIGURATIONS}
    lines = {task: piimb_lines(task) for task in TASKS}

    with ThreadPoolExecutor(len(TASKS)) as threads:
        found_by_task = dict(zip(TASKS, threads.map(_findings, TASKS, lines.values()), strict=True))

    for task in TASKS:
        texts = [row["text"] for row in lines[task]]

        for name, found in found_by_task[task].items():
            held[name][task] = [
                _counted(row, texts[index], [(f.start, f.end) for f in each if f.score >= MASKED])
                for index, (row, each) in enumerate(zip(lines[task], found, strict=True))
            ]

        recorded = baseline[f"piimb:{task}"][_ENTITY]

        if (summed := totals(held["Default install"][task])) != recorded:
            raise SystemExit(
                f"piimb:{task}: the default install's sentences count {summed} but the baseline records {recorded}; run `just baseline` first",
            )

    return held


def totals(sentences: Sequence[Sequence[int]]) -> Counts:
    """Return the counts of a task: its sentences' counts added up."""

    return {key: sum(sentence[index] for sentence in sentences) for index, key in enumerate(_KEYS)}


def _counted(
    row: Mapping[str, Any],
    text: str,
    masked: Sequence[tuple[int, int]],
) -> tuple[int, int, int, int]:
    counts = masking_counts([[(start, end) for start, end in row["spans"]]], [masked], [text])

    return counts["support"], counts["predicted"], counts["correct"], counts["text"]


def _findings(task: str, lines: Sequence[Mapping[str, Any]]) -> dict[str, list[list[Any]]]:
    texts = [row["text"] for row in lines]
    default, ner = CONFIGURATIONS

    with progress.step(f"piimb {task}: {default}"):
        defaults = parallel(default_findings, texts)

    with progress.step(f"piimb {task}: {ner}"):
        named = parallel(ner_sentences, texts, NER_CHARACTERS)

    return {default: defaults, ner: named}
