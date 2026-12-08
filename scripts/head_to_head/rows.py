"""Count what shtum and each compared tool find on every dataset, as head-to-head table rows."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .tools import (
    ner_findings,
    ner_verdicts,
    presidio_findings,
    presidio_verdicts,
    scanner_spans,
)
from .work import parallel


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
Counts = dict[str, int]
Rows = list[tuple[str, Counts]]


def field_rows(name: str, recorded: Mapping[str, Counts]) -> Rows:
    """Return the field verdict counts of shtum and each compared tool on the field set `name`."""

    from tests.eval._harness import FIELD_SETS as LOADERS

    labelled = LOADERS[name]()
    fields = [item.field for item in labelled]
    expected = [item.entity for item in labelled]
    presidio = parallel(presidio_verdicts, fields)

    return [
        (SHTUM, _summed(recorded)),
        (NER, _fields(expected, parallel(ner_verdicts, fields))),
        (STRUCTURED, _fields(expected, [structured for structured, _ in presidio])),
        (MAJORITY, _fields(expected, [majority for _, majority in presidio])),
    ]


def tab_rows(recorded: Counts) -> Rows:
    """Return the person-name counts of shtum and each compared tool on TAB."""

    from shtum.eval import score_strings
    from tests.eval._harness import public_strings

    labelled = public_strings("tab")
    texts = [item.text for item in labelled]
    rows: Rows = [(SHTUM, dict(recorded))]

    for label, work in ((NER, ner_findings), (PRESIDIO, presidio_findings)):
        report = score_strings(labelled, parallel(work, texts, NER_CHARACTERS))
        exact, overlap = report.exact["person_name"], report.overlap["person_name"]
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

    return rows


def creddata_rows() -> Rows:
    """Return the credential counts of shtum and each compared tool on CredData."""

    from tests.eval._harness import counted, creddata_hits

    hits = creddata_hits()
    rows = [row for row, _ in hits]
    texts = [row["text"] for row in rows]
    found: dict[str, list[list[tuple[int, int]]]] = {
        NER: [
            [(f.start, f.end) for f in findings if counted(f)]
            for findings in parallel(ner_findings, texts, NER_CHARACTERS)
        ],
        **scanner_spans(texts),
    }
    table: Rows = [(SHTUM, _rows(rows, [hit for _, hit in hits]))]

    for label in (NER, *SCANNERS):
        covered = [
            any(
                row["start"] is None or (start < row["end"] and row["start"] < end)
                for start, end in spans
            )
            for row, spans in zip(rows, found[label], strict=True)
        ]
        table.append((label, _rows(rows, covered)))

    return table


def bench_rows() -> Rows:
    """Return shtum's and each tool's credential and look-alike counts on the secrets bench."""

    from tests.eval._bench import secrets_bench
    from tests.eval._harness import bench_hits, counted

    files = secrets_bench()
    texts = [file.text for file in files]
    found = {
        NER: [
            [(f.start, f.end) for f in findings if counted(f)]
            for findings in parallel(ner_findings, texts, NER_CHARACTERS)
        ],
        **scanner_spans(texts),
    }
    table: Rows = [(SHTUM, _bench(list(bench_hits())))]

    for label in (NER, *SCANNERS):
        hits = []

        for file, spans in zip(files, found[label], strict=True):
            flagged = {file.text.count("\n", 0, start) + 1 for start, _ in spans}
            hits += [(item, item.line in flagged) for item in file.lines]

        table.append((label, _bench(hits)))

    return table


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
