"""Count what shtum and each compared tool find on every dataset, as head-to-head table rows and per-item outcomes."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from typing import Any

from scripts import progress
from .tools import (
    ner_findings,
    ner_verdicts,
    presidio_findings,
    presidio_verdicts,
    scanner_spans,
)
from .work import offloaded, parallel


FIELD_SETS = (
    "synthetic-fields",
    "nemotron-pii:fields",
    "sotab",
    "sotab-markup",
    "uci",
    "trl-gittables",
)
COMPARED = (*FIELD_SETS, "tab", "creddata", "secrets-bench")
SHTUM, NER = "shtum", "shtum, NER extra"
STRUCTURED = "presidio-structured, default strategy"
MAJORITY = "Presidio, most values' finding, field name as context"
PRESIDIO = "Presidio, en_core_web_lg"
SCANNERS = ("Betterleaks", "gitleaks", "Kingfisher")
# A worker holds the NER model and every text of its chunk at once; CredData rows reach 0.7 MB
NER_CHARACTERS = 200_000
_PERSON = "person_name"
Counts = dict[str, int]
Rows = list[tuple[str, Counts]]
Outcomes = dict[str, dict[str, list[bool]]]
Measured = tuple[Rows, Outcomes]
_SHTUM_STEP = "shtum"
_NER_STEP = "NER extra"
_PRESIDIO_STEP = "Presidio"
_SCANNERS_STEP = "secret scanners"
_STEPS: dict[str, tuple[str, ...]] = {
    **dict.fromkeys(FIELD_SETS, (_SHTUM_STEP, _PRESIDIO_STEP, _NER_STEP)),
    "tab": (_SHTUM_STEP, _NER_STEP, _PRESIDIO_STEP),
    "creddata": (_SHTUM_STEP, _NER_STEP, _SCANNERS_STEP),
    "secrets-bench": (_NER_STEP, _SCANNERS_STEP, _SHTUM_STEP),
}


def steps(name: str) -> tuple[str, ...]:
    """Return the progress steps measuring dataset `name` runs, one per tool."""

    return tuple(f"{name}: {tool}" for tool in _STEPS[name])


def field_rows(name: str, recorded: Mapping[str, Counts]) -> Measured:
    """Return the field verdict counts and per-field outcomes of shtum and each compared tool on the field set `name`.

    A field is right when its verdict names the entity it is labelled with, or names none where none is labelled.
    """

    from tests.eval._harness import field_verdicts

    with _step(name, _SHTUM_STEP):
        pairs = offloaded(field_verdicts, name)

    fields = [item.field for item, _ in pairs]
    expected = [item.entity for item, _ in pairs]

    with _step(name, _PRESIDIO_STEP):
        presidio = presidio_verdicts(fields)

    with _step(name, _NER_STEP):
        ner = parallel(ner_verdicts, fields)

    predicted = {
        SHTUM: [verdict.entity for _, verdict in pairs],
        NER: ner,
        STRUCTURED: [structured for structured, _ in presidio],
        MAJORITY: [majority for _, majority in presidio],
    }
    rows = [(label, _fields(expected, found)) for label, found in predicted.items()]
    _agrees(name, rows[0][1], _summed(recorded))
    right = {
        label: [e == p for e, p in zip(expected, found, strict=True)]
        for label, found in predicted.items()
    }

    return rows, {"right": right}


def tab_rows(recorded: Counts) -> Measured:
    """Return the person-name counts and per-span outcomes of shtum and each compared tool on TAB.

    A labelled span is found exactly when a finding has its offsets, and by overlap when a finding shares a
    character with it.
    """

    from shtum.eval import score_strings
    from tests.eval._harness import predict_strings, public_strings

    labelled = public_strings("tab")
    texts = [item.text for item in labelled]
    with _step("tab", _SHTUM_STEP):
        shtum_found = parallel(predict_strings, texts)

    with _step("tab", _NER_STEP):
        ner_found = parallel(ner_findings, texts, NER_CHARACTERS)

    with _step("tab", _PRESIDIO_STEP):
        presidio_found = presidio_findings(texts, NER_CHARACTERS)

    found = {SHTUM: shtum_found, NER: ner_found, PRESIDIO: presidio_found}
    outcomes = {label: _spans(labelled, findings) for label, findings in found.items()}
    shtum = {
        "support": len(outcomes[SHTUM]["exact"]),
        "predicted": sum(f.entity == _PERSON for each in found[SHTUM] for f in each),
        "exact": sum(outcomes[SHTUM]["exact"]),
    }
    _agrees("tab", shtum, {key: recorded[key] for key in shtum})
    rows: Rows = [(SHTUM, dict(recorded))]

    for label in (NER, PRESIDIO):
        report = score_strings(labelled, found[label])
        exact, overlap = report.exact[_PERSON], report.overlap[_PERSON]
        rows.append(
            (
                label,
                {
                    "support": exact.support,
                    "predicted": exact.predicted,
                    "exact": exact.correct,
                    "overlap": overlap.correct,
                },
            ),
        )

    return rows, {
        rule: {label: outcome[rule] for label, outcome in outcomes.items()}
        for rule in ("exact", "overlap")
    }


def creddata_rows() -> Measured:
    """Return the credential counts and per-row outcomes of shtum and each compared tool on CredData.

    A row is right when it is flagged exactly when it is true.
    """

    from tests.eval._harness import counted, creddata_hits

    with _step("creddata", _SHTUM_STEP):
        hits = offloaded(creddata_hits)

    rows = [row for row, _ in hits]
    texts = [row["text"] for row in rows]
    found = _texts_found("creddata", texts, counted)
    flagged = {SHTUM: [hit for _, hit in hits]}

    for label in (NER, *SCANNERS):
        flagged[label] = [
            any(
                row["start"] is None or (start < row["end"] and row["start"] < end)
                for start, end in spans
            )
            for row, spans in zip(rows, found[label], strict=True)
        ]

    table: Rows = [(label, _rows(rows, hit)) for label, hit in flagged.items()]
    right = {
        label: [hit == bool(row["truth"]) for row, hit in zip(rows, hit, strict=True)]
        for label, hit in flagged.items()
    }

    return table, {"right": right}


def bench_rows() -> Measured:
    """Return shtum's and each tool's credential and look-alike counts and per-line outcomes on the secrets bench.

    A line is right when it is flagged exactly when it holds a secret.
    """

    from tests.eval._bench import secrets_bench
    from tests.eval._harness import bench_hits, counted

    files = secrets_bench()
    texts = [file.text for file in files]
    found = _texts_found("secrets-bench", texts, counted)

    with _step("secrets-bench", _SHTUM_STEP):
        lines = {SHTUM: list(offloaded(bench_hits))}

    for label in (NER, *SCANNERS):
        hits = []

        for file, spans in zip(files, found[label], strict=True):
            flagged = {file.text.count("\n", 0, start) + 1 for start, _ in spans}
            hits += [(item, item.line in flagged) for item in file.lines]

        lines[label] = hits

    table: Rows = [(label, _bench(hits)) for label, hits in lines.items()]
    right = {
        label: [hit == (item.kind == "positive") for item, hit in hits]
        for label, hits in lines.items()
    }

    return table, {"right": right}


def _texts_found(
    name: str,
    texts: list[str],
    counted: Callable[[Any], bool],
) -> dict[str, list[list[tuple[int, int]]]]:
    with _step(name, _NER_STEP):
        ner = [
            [(f.start, f.end) for f in findings if counted(f)]
            for findings in parallel(ner_findings, texts, NER_CHARACTERS)
        ]

    with _step(name, _SCANNERS_STEP):
        scanned = scanner_spans(texts)

    return {NER: ner, **scanned}


def _step(name: str, tool: str) -> AbstractContextManager[None]:
    return progress.step(f"{name}: {tool}")


def _summed(counts: Mapping[str, Counts]) -> Counts:
    keys = ("support", "predicted", "correct")

    return {key: sum(entity[key] for entity in counts.values()) for key in keys}


def _fields(expected: Sequence[str | None], predicted: Sequence[str | None]) -> Counts:
    return {
        "support": sum(1 for entity in expected if entity),
        "predicted": sum(1 for entity in predicted if entity),
        "correct": sum(1 for e, p in zip(expected, predicted, strict=True) if p and p == e),
    }


def _rows(rows: Sequence[Mapping[str, Any]], hits: Sequence[bool]) -> Counts:
    return {
        "support": sum(1 for row in rows if row["truth"]),
        "predicted": sum(hits),
        "correct": sum(1 for row, hit in zip(rows, hits, strict=True) if hit and row["truth"]),
    }


def _bench(lines: Sequence[tuple[Any, bool]]) -> Counts:
    positive = [hit for item, hit in lines if item.kind == "positive"]
    negative = [hit for item, hit in lines if item.kind == "negative"]

    return {
        "support": len(positive),
        "found": sum(positive),
        "alike": len(negative),
        "flagged": sum(negative),
    }


def _agrees(name: str, derived: Mapping[str, int], recorded: Mapping[str, int]) -> None:
    if dict(derived) != dict(recorded):
        raise SystemExit(
            f"{name}: shtum's own outcomes count {dict(derived)} but the baseline records {dict(recorded)}; "
            "run `just baseline` first",
        )


def _spans(
    labelled: Sequence[Any],
    findings: Sequence[Sequence[Any]],
) -> dict[str, list[bool]]:
    exact: list[bool] = []
    overlap: list[bool] = []

    for item, found in zip(labelled, findings, strict=True):
        got = [(f.start, f.end) for f in found if f.entity == _PERSON]
        unmatched = Counter(got)

        for span in (s for s in item.spans if s.entity == _PERSON):
            same = unmatched[span.start, span.end] > 0
            unmatched[span.start, span.end] -= same
            exact.append(same)
            overlap.append(any(start < span.end and span.start < end for start, end in got))

    return {"exact": exact, "overlap": overlap}
