"""The PIIMB section of `docs/ACCURACY.md`: its stamp, check and text, drawn from its recorded figures."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from scripts.accuracy_report.document import PIIMB, kept_section, with_kept_section
from scripts.datasets.piimb import ENGLISH_TASKS, MAPA, TASKS
from scripts.docs_pages import compare_charts
from scripts.docs_pages.folded import CHART_FOLDER, fold
from .bootstrap import AVERAGE, METRICS
from .recorded import PIIMB as RECORDED
from .recorded import load
from .section import BASELINE, COMPUTING, NER_EXTRA, TARGET
from .sentences import CONFIGURATIONS


_SETS = tuple(f"piimb:{task}" for task in TASKS)
_ORDER = (*ENGLISH_TASKS, AVERAGE, *(task for task in TASKS if task not in ENGLISH_TASKS))
_PLACES = (3, 3, 3, 3, 4)
REGION = "piimb"
CHARTS = (
    f"{CHART_FOLDER}/piimb-tasks.svg",
    f"{CHART_FOLDER}/piimb-default-install.svg",
    f"{CHART_FOLDER}/piimb-ner-extra.svg",
)


def stamp() -> str:
    """The sha256 of the PIIMB counts the section repeats, the NER extra and the code measuring."""

    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    digest = hashlib.sha256(
        json.dumps({name: baseline[name] for name in _SETS}, sort_keys=True).encode(),
    )

    for path in (*NER_EXTRA, *COMPUTING):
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
            f"{TARGET.name}'s PIIMB section was measured against other shtum counts, another "
            "NER extra or other measuring code; run `python scripts/compare.py run` again",
        )

        return 1

    return 0


def section(data: Mapping[str, Any]) -> list[str]:
    """Return the lines of the PIIMB section, its generated region holding the text drawn from `data`."""

    return [
        PIIMB,
        "",
        f"<!-- piimb: {stamp()} -->",
        "",
        f"<!-- generated:{REGION} -->",
        body(data),
        f"<!-- /generated:{REGION} -->",
    ]


def body(data: Mapping[str, Any]) -> str:
    """Return the text of the section's generated region: its prose, each task's chart and table."""

    return _drawn(data)[0]


def charts(data: Mapping[str, Any]) -> dict[str, str]:
    """Return the SVG of each chart of the section by its path beside `docs/ACCURACY.md`."""

    return _drawn(data)[1]


def region() -> str:
    """Return the region's text as `docs/piimb.json` gives it."""

    return body(load(RECORDED))


def write(lines: list[str]) -> None:
    """Write `lines` into `docs/ACCURACY.md` in place of its PIIMB section."""

    text = TARGET.read_text(encoding="utf-8")
    TARGET.write_text(
        with_kept_section(text, PIIMB, "\n".join(lines) + "\n\n"),
        encoding="utf-8",
    )


def _drawn(data: Mapping[str, Any]) -> tuple[str, dict[str, str]]:
    tasks = data["tasks"]
    dropped = data["dropped"]
    bounds = data.get("intervals", {})
    drawn: dict[str, str] = {}
    lines = [
        (
            "How much personal data shtum masks in the sentences of PIIMB, the PII Masking Benchmark, scored "
            f"with PIIMB's own metrics by `scripts/compare.py` on {data['measured_on']}. "
            f"The data is revision `{data['revision'][:12]}` of piimb/pii-masking-benchmark under the licence "
            f"{data['license']}: it is fetched to be measured on, never packaged, and no text of it is "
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
        *_bootstrap_prose(data.get("bootstrap")),
        "### Tasks",
        "",
    ]
    table = [
        "| Task | Source | Labelled by | Sentences | Characters | Characters to mask |",
        "|---|---|---|---|---|---|",
        *(
            f"| {_name(task)} | {held['source']} | {held['labelled_by']} | {held['sentences']} | "
            f"{held['characters']} | {held['support']} |"
            for task, held in tasks.items()
        ),
    ]
    chart = compare_charts.tasks([(_name(task), held) for task, held in tasks.items()])
    lines += fold(drawn, "piimb-tasks", chart, table)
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
    held = {name: _marks(data["scores"][name]) for name in CONFIGURATIONS}

    for name in CONFIGURATIONS:
        title = f"Precision and recall of each PIIMB task, {name.lower()}"
        before = held["Default install"] if name == "NER extra" else ()
        named = {_name(task): each for task, each in bounds.get(name, {}).items()}
        chart = compare_charts.scores(title, held[name], before, named or None)
        lines += [
            "",
            f"### {name}",
            "",
            *fold(
                drawn,
                f"piimb-{_slug(name)}",
                chart,
                _table(data["scores"][name], bounds.get(name)),
            ),
        ]

    return "\n".join(lines), drawn


def _marks(scores: Mapping[str, Mapping[str, float]]) -> list[tuple[str, str, Mapping[str, float]]]:
    return [(_name(task), _group(task), scores[task]) for task in _ORDER]


def _group(task: str) -> str:
    if task in ENGLISH_TASKS:
        return "English tasks"

    return "average" if task == AVERAGE else "mapa" if task == MAPA else "multilingual"


def _slug(heading: str) -> str:
    return heading.lower().replace(" ", "-")


def _table(
    scores: Mapping[str, Mapping[str, float]],
    bounds: Mapping[str, Mapping[str, Sequence[float]]] | None,
) -> list[str]:
    lines = [
        "| Task | Precision | Recall | F1 | F2 | False-positive rate |",
        "|---|---|---|---|---|---|",
    ]

    for task in _ORDER:
        cells = [
            _cell(scores[task][metric], bounds[task][metric] if bounds else None, places)
            for metric, places in zip(METRICS, _PLACES, strict=True)
        ]
        lines.append(f"| {_name(task)} | {' | '.join(cells)} |")

    return lines


def _cell(value: float, bounds: Sequence[float] | None, places: int) -> str:
    shown = f"{value:.{places}f}"

    return shown if bounds is None else f"{shown} ({bounds[0]:.{places}f}-{bounds[1]:.{places}f})"


def _bootstrap_prose(bootstrap: Mapping[str, Any] | None) -> list[str]:
    if bootstrap is None:
        return []

    return [
        (
            f"A figure in the tables below is followed by its {bootstrap['level']:.0%} interval: the 2.5th to the "
            f"97.5th percentile of the score over {bootstrap['resamples']} resamples of the task's sentences, each "
            "drawn with replacement to the task's size by numpy's default generator, seeded "
            f"{bootstrap['seed']} and spawned once per task in the order of the tasks table. Both configurations "
            "score the same draws, and the English average is the mean of its four tasks over each draw. The "
            "interval measures which sentences were drawn and leaves out the labels' own errors."
        ),
        "",
    ]


def _name(task: str) -> str:
    return f"{task} (English documents)" if task == MAPA else task
