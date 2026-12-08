"""The evaluation the gate runs: every dataset, scored with the detectors the package ships.

`tests/eval/baseline.json` records, per dataset, the counts behind the scores of every entity, or
of every category of line, labelled or emitted there: how many spans, fields or lines were expected,
how many were predicted, how many were right. A PIIMB task counts characters instead: those to
mask, those masked and those in both. The gate fails when a precision, recall or F1 falls,
when predictions where nothing is correct rise or stop, when a dataset it records is no longer
evaluated or an entity it records no longer measured, and on an entity it does not record; a rise,
or other counts that move without lowering a score, passes.
`just baseline` rewrites the file from the measurement saved for the tree.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
import tomllib
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from functools import cache
from importlib import resources
from pathlib import Path
from types import ModuleType
from typing import Any

from scripts.datasets.piimb import TASKS as PIIMB_TASKS
from shtum import Field, FieldVerdict, Finding, Scanner, Taxonomy
from shtum.detectors import PersonNames
from shtum.eval import (
    FieldReport,
    LabelledField,
    LabelledString,
    Span,
    StringReport,
    load_fields,
    load_strings,
    score_fields,
    score_strings,
)
from shtum.extras.llm import LocalModel
from ._bench import BenchLine, secrets_bench
from ._disputed import disputed_fields
from ._masking import masking_counts
from ._replay import Endpoint
from ._synthetic import synthetic_fields, synthetic_strings


BASELINE = Path(__file__).with_name("baseline.json")
ADJUDICATOR = "qwen3-4b"
COUNTED = 0.5
MASKED = 0.5
PIIMB_PII = "pii"
CREDDATA_POOLED = 50
POOLED_CATEGORIES = "categories with fewer than 50 true rows"
REPO_ROOT = Path(__file__).resolve().parents[2]
SCANNER = Scanner()
PEOPLE = Scanner([PersonNames()])
TAXONOMY = Taxonomy()
BUILT_IN = frozenset(
    tomllib.loads(
        resources.files("shtum.taxonomy").joinpath("entities.toml").read_text(encoding="utf-8"),
    ),
)

Counts = Mapping[str, Mapping[str, int]]
Baseline = Mapping[str, Counts]


@dataclass(frozen=True)
class Measured:
    """One dataset's counts per entity, and the entities a detector emitted on it."""

    counts: Counts
    emitted: frozenset[str]


def predict_fields(fields: Sequence[Field]) -> list[FieldVerdict]:
    """The default scanner's verdicts, a provider entity counted as the built-in group above it."""

    return [
        replace(verdict, entity=verdict.entity and built_in_entity(verdict.entity))
        for verdict in SCANNER.classify(fields)
    ]


def predict_strings(texts: Sequence[str]) -> list[list[Finding]]:
    """Findings from the default scanner, which runs the detectors the package ships.

    A provider entity of the vendored rule corpus counts as the built-in group above it, so the
    baseline names no provider.
    """

    return [[built_in(f) for f in found] for found in SCANNER.scan_values(texts)]


def predict_people(texts: Sequence[str]) -> list[list[Finding]]:
    """Findings from the opt-in person-name detector alone, which the default scanner leaves out."""

    return PEOPLE.scan_values(texts)


def built_in(finding: Finding) -> Finding:
    """`finding` under its own entity if built in, else under its nearest built-in group."""

    return replace(finding, entity=built_in_entity(finding.entity))


def built_in_entity(entity: str) -> str:
    """`entity` if built in, else its nearest built-in group."""

    if entity in BUILT_IN:
        return entity

    return next(group for group in TAXONOMY.ancestors(entity) if group in BUILT_IN)


@cache
def fetch_script() -> ModuleType:
    """The dataset fetch script, loaded by path: it is a script, not part of the package."""

    path = REPO_ROOT / "scripts" / "fetch_dataset.py"
    spec = importlib.util.spec_from_file_location("fetch_dataset", path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    return module


@cache
def public_strings(name: str) -> tuple[LabelledString, ...]:
    """A fetched public dataset's labelled strings; raises naming the recipe if absent or stale."""

    return tuple(load_strings(fetch_script().cached_strings(name)))


def counted(finding: Finding) -> bool:
    """Whether `shtum scan` counts `finding` as a credential at its default threshold."""

    return (
        finding.score >= COUNTED
        and finding.special_use is None
        and (finding.entity == "credential" or "credential" in TAXONOMY.ancestors(finding.entity))
    )


@cache
def bench_hits() -> tuple[tuple[BenchLine, bool], ...]:
    """Each labelled line of the secrets bench beside whether a counted finding starts on it."""

    files = secrets_bench()
    hits = []

    for file, found in zip(files, SCANNER.scan_values([f.text for f in files]), strict=True):
        flagged = {file.text.count("\n", 0, f.start) + 1 for f in found if counted(f)}
        hits += [(item, item.line in flagged) for item in file.lines]

    return tuple(hits)


@cache
def creddata_hits() -> tuple[tuple[dict[str, Any], bool], ...]:
    """Each labelled CredData row beside whether a counted finding covers its value or line.

    A row naming its value's span is found by a counted finding overlapping that span; any other
    row by a counted finding anywhere in its lines.
    """

    rows = fetch_script().cached_lines("creddata")
    found = SCANNER.scan_values([row["text"] for row in rows])

    return tuple(
        (
            row,
            any(
                counted(f)
                and (row["start"] is None or (f.start < row["end"] and row["start"] < f.end))
                for f in findings
            ),
        )
        for row, findings in zip(rows, found, strict=True)
    )


@cache
def piimb_lines(task: str) -> tuple[dict[str, Any], ...]:
    """The fetched lines of PIIMB task `task`: each its text and the spans to mask."""

    return tuple(row for row in fetch_script().cached_lines("piimb") if row["task"] == task)


def piimb_counts(task: str, findings: Sequence[Sequence[Finding]]) -> dict[str, int]:
    """PIIMB's masking counts for task `task`, a finding of `MASKED` or more masking its span."""

    lines = piimb_lines(task)

    return masking_counts(
        [[(start, end) for start, end in row["spans"]] for row in lines],
        [[(f.start, f.end) for f in found if f.score >= MASKED] for found in findings],
        [row["text"] for row in lines],
    )


def measure() -> dict[str, Measured]:
    """Score every dataset the gate holds."""

    return {name: run() for name, run in DATASETS.items()}


def compare(baseline: Baseline, measured: Mapping[str, Measured]) -> list[str]:
    """Every fall from the recorded counts and every dataset or entity unrecorded or unmeasured."""

    problems = [
        f"{name}: recorded in the baseline but not evaluated"
        for name in baseline
        if name not in measured
    ]

    for name, result in measured.items():
        recorded = baseline.get(name, {})

        for entity, before in sorted(recorded.items()):
            if entity not in result.counts:
                problems.append(f"{name}: {entity} is recorded in the baseline but not measured")
            else:
                problems += [
                    f"{name}: {entity} {fall}" for fall in _falls(before, result.counts[entity])
                ]

        labelled = {e for e, counts in result.counts.items() if counts.get("support")}
        problems += [
            f"{name}: {entity} is emitted or labelled but has no baseline; run `just baseline` to record it"
            for entity in sorted((result.emitted | labelled) - set(recorded))
        ]

    return problems


def scores(counts: Mapping[str, int]) -> dict[str, Fraction | None]:
    """Exact precision, recall and F1 from counts of fields, or of exact and overlap spans."""

    support, predicted = counts.get("support", 0), counts.get("predicted", 0)
    found: dict[str, Fraction | None] = {}

    for prefix, correct in _correct(counts).items():
        found |= {
            f"{prefix}precision": Fraction(correct, predicted) if predicted else None,
            f"{prefix}recall": Fraction(correct, support) if support else None,
            f"{prefix}f1": Fraction(2 * correct, predicted + support)
            if predicted and support
            else None,
        }

    return found


def recorded(measured: Mapping[str, Measured]) -> Baseline:
    """What a measurement records: the counts of every entity labelled or emitted in a dataset."""

    return {
        name: {
            entity: dict(counts)
            for entity, counts in sorted(result.counts.items())
            if counts.get("support") or entity in result.emitted
        }
        for name, result in sorted(measured.items())
        if result.counts
    }


def record_baseline(measured: Mapping[str, Measured]) -> None:
    """Rewrite the baseline file from a measurement."""

    BASELINE.write_text(
        json.dumps(recorded(measured), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def read_baseline() -> Baseline:
    """The recorded baseline."""

    return json.loads(BASELINE.read_text(encoding="utf-8"))


def public_fields(name: str, output: str) -> tuple[LabelledField, ...]:
    """A fetched public dataset's labelled fields; raises naming the recipe if absent or stale."""

    return tuple(load_fields(fetch_script().cached(name, output)))


@cache
def column_labels() -> tuple[LabelledString, ...]:
    """Real column names as title-, lower- and upper-case labels, and their words as lone values."""

    labels = _labels()
    words = {word for label in labels for word in label.split() if len(word) > 1}
    cased = {variant for text in labels | words for variant in (text, text.lower(), text.upper())}

    return tuple(LabelledString(text, ()) for text in sorted(cased - {""}))


@cache
def comma_names() -> tuple[LabelledString, ...]:
    """Two-word Nemotron person names and column labels as `Family, Given`, bare and initialled."""

    names = {
        item.text[span.start : span.end]
        for item in public_strings("nemotron-pii")
        for span in item.spans
        if span.entity == "person_name"
    }
    labelled: dict[str, LabelledString] = {}

    for texts, entity in ((names, "person_name"), (_labels(), None)):
        for given, family in (text.split() for text in texts if len(text.split()) == 2):
            if not (given.isalpha() and family.isalpha()):
                continue

            for text in (f"{family}, {given}", f"{family}, {given} {given[0]}"):
                spans = (Span(0, len(text), entity),) if entity else ()
                labelled.setdefault(text, LabelledString(text, spans))

    return tuple(labelled[text] for text in sorted(labelled))


@cache
def field_verdicts(name: str) -> tuple[tuple[LabelledField, FieldVerdict], ...]:
    """Each labelled field of field dataset `name` beside its verdict.

    The default scanner judges every set but a language's, which a scanner reading English and that
    language judges.
    """

    if name in LANGUAGE_FIELD_SETS:
        language, load = LANGUAGE_FIELD_SETS[name]
        labelled = load()
        verdicts = _scanner(language).classify([item.field for item in labelled])
        built = [replace(v, entity=v.entity and built_in_entity(v.entity)) for v in verdicts]

        return tuple(zip(labelled, built, strict=True))

    labelled = {**FIELD_SETS, **DEV_FIELD_SETS, **LLM_FIELD_SETS}[name]()

    return tuple(zip(labelled, predict_fields([item.field for item in labelled]), strict=True))


def measured_languages() -> frozenset[str]:
    """The languages whose packs a dev set of labelled columns measures."""

    return frozenset(language for language, _ in LANGUAGE_FIELD_SETS.values())


@cache
def _scanner(language: str) -> Scanner:
    return Scanner(language=("en", language))


@cache
def judged_verdicts(
    name: str,
    model: str = ADJUDICATOR,
) -> tuple[tuple[LabelledField, FieldVerdict], ...]:
    """Each labelled field of hold-out set `name` beside its verdict with `model`'s recorded answers.

    `name` is a field dataset or `disputed-fields`; raises naming the script that records answers
    when one is missing.
    """

    labelled = disputed_fields("holdout") if name == "disputed-fields" else FIELD_SETS[name]()

    with Endpoint(model) as endpoint:
        scanner = Scanner(adjudicator=LocalModel(endpoint.url, model, limit=None))
        verdicts = scanner.classify([item.field for item in labelled])

    if endpoint.missing:
        message = (
            f"{name}: {len(endpoint.missing)} questions have no recorded answer from {model}; "
            "run `python scripts/adjudicate.py record`"
        )

        raise AssertionError(message)

    built = [replace(v, entity=v.entity and built_in_entity(v.entity)) for v in verdicts]

    return tuple(zip(labelled, built, strict=True))


@cache
def fused_again(
    name: str,
    model: str = ADJUDICATOR,
) -> tuple[tuple[LabelledField, FieldVerdict], ...]:
    """The pairs of `judged_verdicts` the answer changed: fused again, on the adjudicated curves."""

    pairs = judged_verdicts(name, model)
    deterministic = predict_fields([item.field for item, _ in pairs])

    return tuple(
        pair
        for pair, verdict in zip(pairs, deterministic, strict=True)
        if answered(pair[1]) not in (None, "none")
        and (pair[1].entity, pair[1].score) != (verdict.entity, verdict.score)
    )


def answered(verdict: FieldVerdict) -> str | None:
    """The adjudicator's answer a verdict shows in its support, or None if it was not asked."""

    return next(
        (s.detector.split(":", 1)[1] for s in verdict.support if s.detector.startswith("llm:")),
        None,
    )


@cache
def _labels() -> frozenset[str]:
    columns = {
        item.field.path[-1]
        for name, output in _COLUMN_SOURCES
        for item in public_fields(name, output)
    }

    return frozenset(
        " ".join(part.capitalize() for part in _NAME_PART.findall(column)) for column in columns
    )


def _cached_field_dataset(name: str) -> Callable[[], Measured]:
    def run() -> Measured:
        pairs = field_verdicts(name)

        return _from_fields(score_fields([p[0] for p in pairs], [p[1] for p in pairs]))

    return run


def _disputed_dataset(model: str | None) -> Callable[[], Measured]:
    def run() -> Measured:
        if model is None:
            labelled = disputed_fields("holdout")
            pairs = list(
                zip(labelled, predict_fields([item.field for item in labelled]), strict=True),
            )
        else:
            pairs = list(judged_verdicts("disputed-fields", model))

        return _from_fields(score_fields([p[0] for p in pairs], [p[1] for p in pairs]))

    return run


def _bench_dataset() -> Measured:
    counts: dict[str, dict[str, int]] = {}

    for item, hit in bench_hits():
        for key in (f"{item.kind}/{item.category}", f"context/{item.context}/{item.kind}"):
            held = counts.setdefault(key, {"support": 0, "predicted": 0, "correct": 0})
            held["support"] += 1
            held["predicted"] += hit
            held["correct"] += hit and item.kind == "positive"

    return Measured(counts, frozenset())


def _creddata_dataset() -> Measured:
    hits = creddata_hits()
    true_rows = Counter(
        category for row, _ in hits if row["truth"] for category in row["categories"]
    )
    counts: dict[str, dict[str, int]] = {}

    for row, hit in hits:
        for category in row["categories"]:
            key = category if true_rows[category] >= CREDDATA_POOLED else POOLED_CATEGORIES
            held = counts.setdefault(key, {"support": 0, "predicted": 0, "correct": 0})
            held["support"] += bool(row["truth"])
            held["predicted"] += hit
            held["correct"] += hit and bool(row["truth"])

    return Measured(
        counts,
        frozenset(category for category, held in counts.items() if held["predicted"]),
    )


def _string_dataset(
    load: Callable[[], Sequence[LabelledString]],
    predict: Callable[[Sequence[str]], list[list[Finding]]] = predict_strings,
) -> Callable[[], Measured]:
    def run() -> Measured:
        labelled = load()
        report = score_strings(labelled, predict([item.text for item in labelled]))

        return _from_strings(report)

    return run


def _piimb_dataset(task: str) -> Callable[[], Measured]:
    def run() -> Measured:
        counts = piimb_counts(task, SCANNER.scan_values([row["text"] for row in piimb_lines(task)]))

        return Measured({PIIMB_PII: counts}, frozenset({PIIMB_PII}))

    return run


def _from_fields(report: FieldReport) -> Measured:
    counts = {
        entity: {"support": m.support, "predicted": m.predicted, "correct": m.correct}
        for entity, m in report.entities.items()
    }

    return Measured(counts, frozenset(e for e, m in report.entities.items() if m.predicted))


def _from_strings(report: StringReport) -> Measured:
    counts = {
        entity: {
            "support": m.support,
            "predicted": m.predicted,
            "exact": m.correct,
            "overlap": report.overlap[entity].correct,
        }
        for entity, m in report.exact.items()
    }

    return Measured(counts, frozenset(e for e, m in report.exact.items() if m.predicted))


def _correct(counts: Mapping[str, int]) -> dict[str, int]:
    if "correct" in counts:
        return {"": counts["correct"]}

    return {"exact.": counts.get("exact", 0), "overlap.": counts.get("overlap", 0)}


def _falls(before: Mapping[str, int], now: Mapping[str, int]) -> list[str]:
    changed = ", ".join(
        f"{key} {before.get(key, 0)} -> {now.get(key, 0)}"
        for key in sorted(set(before) | set(now))
        if before.get(key, 0) != now.get(key, 0)
    )
    falls = []
    after = scores(now)

    for metric, old in scores(before).items():
        new = after[metric]

        if old is not None and old > 0 and (new is None or new < old):
            falls.append(f"{metric} fell {_shown(old, new)} ({changed})")

    was, is_now = before.get("predicted", 0), now.get("predicted", 0)
    correct_now = _correct(now)

    for prefix, correct in _correct(before).items():
        if correct == 0 and correct_now[prefix] == 0 and is_now > was:
            falls.append(
                f"{prefix}precision: predictions rose {was} -> {is_now} with nothing correct",
            )

    if was > 0 and is_now == 0 and not any(_correct(before).values()):
        falls.append(
            f"predictions stopped {was} -> 0 where none was correct; run `just baseline` to record it",
        )

    return falls


def _shown(old: Fraction | None, new: Fraction | None) -> str:
    digits = 4

    while (
        digits < 16
        and old is not None
        and new is not None
        and f"{float(old):.{digits}f}" == f"{float(new):.{digits}f}"
    ):
        digits += 1

    return " -> ".join(
        "none" if value is None else f"{float(value):.{digits}f}" for value in (old, new)
    )


FIELD_SETS: dict[str, Callable[[], Sequence[LabelledField]]] = {
    "synthetic-fields": synthetic_fields,
    "nemotron-pii:fields": lambda: public_fields("nemotron-pii", "fields-holdout"),
    "sotab": lambda: public_fields("sotab", "fields-holdout"),
    "sotab-markup": lambda: public_fields("sotab-markup", "fields-holdout"),
    "uci": lambda: public_fields("uci", "fields-holdout"),
    "trl-gittables": lambda: public_fields("trl-gittables", "fields-holdout"),
}
REAL_FIELD_SETS = frozenset({"sotab", "sotab-markup", "uci", "trl-gittables"})
DEV_FIELD_SETS: dict[str, Callable[[], Sequence[LabelledField]]] = {
    "sotab-markup:dev": lambda: public_fields("sotab-markup", "fields-dev"),
    "uci:dev": lambda: public_fields("uci", "fields-dev"),
    "trl-gittables:dev": lambda: public_fields("trl-gittables", "fields-dev"),
    "schemapile:dev": lambda: public_fields("schemapile", "fields-dev"),
}
LLM_FIELD_SETS: dict[str, Callable[[], Sequence[LabelledField]]] = {
    "schemapile": lambda: public_fields("schemapile", "fields-holdout"),
}
LANGUAGE_FIELD_SETS: dict[str, tuple[str, Callable[[], Sequence[LabelledField]]]] = {
    **{
        f"schemapile-{language}:dev": (
            language,
            lambda language=language: public_fields("schemapile", f"fields-dev-{language}"),
        )
        for language in ("de", "fr", "es", "pt", "it", "cs", "sk")
    },
    **{
        f"{dataset}-languages-{language}{suffix}": (
            language,
            lambda dataset=dataset, language=language, split=split: public_fields(
                f"{dataset}-languages",
                f"fields-{split}-{language}",
            ),
        )
        for dataset, language, split, suffix in (
            *(("sotab", language, "holdout", "") for language in ("de", "nl", "pl")),
            *(("sotab", language, "dev", ":dev") for language in ("de", "nl", "pl")),
            *(("opendata", language, "dev", ":dev") for language in ("nl", "pl")),
        )
    },
}
LANGUAGE_HOLDOUT_SETS = tuple(
    name
    for name in LANGUAGE_FIELD_SETS
    if name.startswith("sotab-languages-") and not name.endswith(":dev")
)
_COLUMN_SOURCES = (
    ("schemapile", "fields-train"),
    ("schemapile", "fields-dev"),
    ("uci", "fields-dev"),
    ("uci", "fields-holdout"),
)
_NAME_PART = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|[0-9]+")

DATASETS: dict[str, Callable[[], Measured]] = {
    **{
        name: _cached_field_dataset(name)
        for name in (*FIELD_SETS, *DEV_FIELD_SETS, *LLM_FIELD_SETS, *LANGUAGE_FIELD_SETS)
    },
    "disputed-fields": _disputed_dataset(None),
    f"disputed-fields:{ADJUDICATOR}": _disputed_dataset(ADJUDICATOR),
    "synthetic-strings": _string_dataset(synthetic_strings),
    "nemotron-pii": _string_dataset(lambda: public_strings("nemotron-pii")),
    "synthetic-strings:person-names": _string_dataset(synthetic_strings, predict_people),
    "nemotron-pii:person-names": _string_dataset(
        lambda: public_strings("nemotron-pii"),
        predict_people,
    ),
    "column-labels:person-names": _string_dataset(column_labels, predict_people),
    "comma-names:person-names": _string_dataset(comma_names, predict_people),
    "tab": _string_dataset(lambda: public_strings("tab")),
    "tab:person-names": _string_dataset(lambda: public_strings("tab"), predict_people),
    **{f"piimb:{task}": _piimb_dataset(task) for task in PIIMB_TASKS},
    "creddata": _creddata_dataset,
    "secrets-bench": _bench_dataset,
}
