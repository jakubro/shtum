"""The PIIMB section of `docs/ACCURACY.md`: its masking counts, its stamp, its check and text."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from scripts.accuracy_report.document import PIIMB, kept_section, with_kept_section
from scripts.datasets.piimb import ENGLISH_TASKS, MAPA, TASKS
from tests.eval._masking import masking_scores
from .rows import NER_CHARACTERS, Counts
from .section import BASELINE, NER_EXTRA, TARGET
from .tools import ner_sentences
from .work import parallel


_SETS = tuple(f"piimb:{task}" for task in TASKS)
_ENTITY = "pii"
_METRICS = ("precision", "recall", "f1", "f2", "fpr")
_ORDER = (*ENGLISH_TASKS, "English average", *(task for task in TASKS if task not in ENGLISH_TASKS))


def stamp() -> str:
    """The sha256 of the PIIMB counts the section repeats and of the NER extra it measures."""

    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    digest = hashlib.sha256(
        json.dumps({name: baseline[name] for name in _SETS}, sort_keys=True).encode(),
    )

    for path in NER_EXTRA:
        digest.update(path.read_bytes())

    return digest.hexdigest()


def check() -> int:
    """0 when the section was measured against the committed PIIMB counts and NER extra, else 1."""

    text = TARGET.read_text(encoding="utf-8")
    recorded = re.search(r"<!-- piimb: ([0-9a-f]{64}) -->", text)

    if recorded is None or not kept_section(text, PIIMB):
        print(f"{TARGET.name} has no PIIMB section; run `python scripts/compare.py run`")

        return 1

    if recorded.group(1) != stamp():
        print(
            f"{TARGET.name}'s PIIMB section was measured against other shtum counts or another "
            "NER extra; run `python scripts/compare.py run` again",
        )

        return 1

    return 0


def rows() -> dict[str, Counts]:
    """Return each PIIMB task's masking counts of the default detectors with the NER extra added."""

    from tests.eval._harness import piimb_counts, piimb_lines

    return {
        task: piimb_counts(
            task,
            parallel(ner_sentences, [row["text"] for row in piimb_lines(task)], NER_CHARACTERS),
        )
        for task in TASKS
    }


def default_rows() -> dict[str, Counts]:
    """Return the default install's masking counts per PIIMB task, as the baseline records them."""

    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))

    return {task: baseline[f"piimb:{task}"][_ENTITY] for task in TASKS}


def section(
    default: Mapping[str, Counts],
    ner: Mapping[str, Counts],
    provenance: Mapping[str, Any],
) -> list[str]:
    """Return the lines of the PIIMB section from each task's counts under both configurations."""

    tasks = provenance["tasks"]
    dropped = provenance["dropped"][MAPA]
    lines = [
        PIIMB,
        "",
        f"<!-- piimb: {stamp()} -->",
        "",
        (
            "How much personal data shtum masks in the sentences of PIIMB, the PII Masking Benchmark, scored "
            f"with PIIMB's own metrics by `scripts/compare.py` on {datetime.now(UTC).date().isoformat()}. "
            f"The data is revision `{provenance['revision'][:12]}` of piimb/pii-masking-benchmark under the licence "
            f"{provenance['license']}: it is fetched to be measured on, never packaged, and no text of it is "
            "published here. Its test sets are public and the benchmark runs on an honour system."
        ),
        "",
        (
            "PIIMB's metrics count characters and ignore labels. Overlapping and adjacent spans are merged first. "
            "Precision is the share of masked characters that were to be masked, recall the share of characters "
            "to be masked that were masked, F2 weights recall twice as much as precision, and the false-positive "
            "rate is the share of all other characters that were masked. A task adds its counts over all its "
            "sentences before dividing, and PIIMB ranks a board by the simple mean of its tasks' F2, as the English "
            "average here does over the four English tasks."
        ),
        "",
        (
            "A finding scoring 0.5 or more masks its span, a special-use value such as a loopback address or a "
            "test card number included, in both configurations. The default install is `Scanner()`. The NER extra "
            "adds `shtum.extras.ner.NER` to its detectors; its findings score the model's confidence, at least 0.5. "
            "PIIMB runs GLiNER models at a threshold of 0.3 and Presidio at 0.0, and shtum's scores are not "
            "adjusted to those."
        ),
        "",
        "### Tasks",
        "",
        "| Task | Source | Labelled by | Sentences | Characters | Characters to mask |",
        "|---|---|---|---|---|---|",
    ]

    for task in TASKS:
        held = tasks[task]
        lines.append(
            f"| {_name(task)} | {held['source']} | {held['labelled_by']} | {held['sentences']} | "
            f"{held['characters']} | {default[task]['support']} |",
        )

    lines += [
        "",
        (
            f"MAPA's English documents are the only ones scored. Its {dropped['sentences']} sentences in other "
            f"languages are left out: {dropped['reason']}. "
            "`ai4privacy-multi` is scored per task, with no multilingual average, since the average of PIIMB's "
            "multilingual board includes MAPA's other languages."
        ),
        "",
        (
            "nvidia/gliner-PII, the NER extra's model, names Nemotron-PII as its training dataset in its model "
            "card, so the NER extra's `nemotron-pii` row is measured on data from its model's training "
            "distribution. shtum's calibration was fitted on Nemotron-PII's training split."
        ),
    ]

    for heading, counts in (("Default install", default), ("NER extra", ner)):
        lines += ["", f"### {heading}", "", *_table(counts)]

    return lines


def write(lines: list[str]) -> None:
    """Write `lines` into `docs/ACCURACY.md` in place of its PIIMB section."""

    text = TARGET.read_text(encoding="utf-8")
    TARGET.write_text(
        with_kept_section(text, PIIMB, "\n".join(lines) + "\n\n"),
        encoding="utf-8",
    )


def _table(counts: Mapping[str, Counts]) -> list[str]:
    scores = {task: masking_scores(held) for task, held in counts.items()}
    scores["English average"] = {
        metric: sum(scores[task][metric] for task in ENGLISH_TASKS) / len(ENGLISH_TASKS)
        for metric in _METRICS
    }
    lines = [
        "| Task | Precision | Recall | F1 | F2 | False-positive rate |",
        "|---|---|---|---|---|---|",
    ]

    for task in _ORDER:
        held = scores[task]
        lines.append(
            f"| {_name(task)} | {held['precision']:.3f} | {held['recall']:.3f} | {held['f1']:.3f} | "
            f"{held['f2']:.3f} | {held['fpr']:.4f} |",
        )

    return lines


def _name(task: str) -> str:
    return f"{task} (English documents)" if task == MAPA else task
