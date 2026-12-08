"""Labelled files load and score into per-entity metrics, exactly as a caller running them sees."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

import shtum
from shtum import Field, FieldVerdict, Finding
from shtum.eval import (
    LabelledField,
    LabelledString,
    Metrics,
    Span,
    load_fields,
    load_strings,
    score_fields,
    score_strings,
    write_fields,
    write_strings,
)


def labelled(name: str, entity: str | None) -> LabelledField:
    """A labelled field named `name` in a table `t`."""

    return LabelledField(Field(path=("t", name)), entity)


def verdict(name: str, entity: str | None) -> FieldVerdict:
    """A verdict for the field `name` in table `t`, with no evidence attached."""

    return FieldVerdict(path=("t", name), entity=entity, score=0.5, alternates=(), support=())


def finding(start: int, end: int, entity: str) -> Finding:
    """A finding of `entity` over `start`-`end`."""

    return Finding(entity=entity, start=start, end=end, score=0.5, detector="probe")


SPANS = st.lists(
    st.tuples(st.integers(0, 12), st.integers(0, 6)).map(lambda pair: (pair[0], sum(pair))),
    max_size=6,
)


def largest_pairing(expected: list[tuple[int, int]], found: list[tuple[int, int]]) -> int:
    """The most pairs of overlapping spans, each span in at most one, by trying every pairing."""

    if not found:
        return 0

    (start, end), rest = found[0], found[1:]
    best = largest_pairing(expected, rest)

    for index, (other_start, other_end) in enumerate(expected):
        if start < other_end and other_start < end:
            remaining = expected[:index] + expected[index + 1 :]
            best = max(best, 1 + largest_pairing(remaining, rest))

    return best


class TestFieldScore:
    def test_precision_recall_f1_and_confusion(self) -> None:
        expected = ["email_address", "email_address", None, "phone_number", "phone_number", None]
        predicted = ["email_address", None, "email_address", "phone_number", "email_address", None]
        names = "abcdef"
        report = score_fields(
            [labelled(n, e) for n, e in zip(names, expected, strict=True)],
            [verdict(n, p) for n, p in zip(names, predicted, strict=True)],
        )
        email, phone = report.entities["email_address"], report.entities["phone_number"]

        assert (email.support, email.predicted, email.correct) == (2, 3, 1)
        assert (email.precision, email.recall, email.f1) == pytest.approx((1 / 3, 0.5, 0.4))
        assert (phone.support, phone.predicted, phone.correct) == (2, 1, 1)
        assert (phone.precision, phone.recall, phone.f1) == pytest.approx((1.0, 0.5, 2 / 3))
        assert report.confusion == (
            (None, "email_address", 1),
            ("email_address", None, 1),
            ("phone_number", "email_address", 1),
        )

    def test_a_verdict_for_another_field_is_refused(self) -> None:
        with pytest.raises(ValueError) as error:
            score_fields([labelled("a", None)], [verdict("b", None)])

        assert "'a'" in str(error.value)
        assert "'b'" in str(error.value)

    def test_one_verdict_per_field_is_required(self) -> None:
        with pytest.raises(ValueError) as error:
            score_fields([labelled("a", None), labelled("b", None)], [verdict("a", None)])

        assert {"1", "2"} <= set(re.findall(r"\d+", str(error.value)))

    def test_disagreements_are_counted_and_listed_most_frequent_first(self) -> None:
        pairs = [
            ("email_address", "username"),
            ("phone_number", "email_address"),
            ("email_address", "phone_number"),
            ("phone_number", "email_address"),
        ]
        report = score_fields(
            [labelled(str(i), expected) for i, (expected, _) in enumerate(pairs)],
            [verdict(str(i), got) for i, (_, got) in enumerate(pairs)],
        )

        assert report.confusion == (
            ("phone_number", "email_address", 2),
            ("email_address", "phone_number", 1),
            ("email_address", "username", 1),
        )

    def test_an_entity_only_expected_or_only_predicted_is_scored(self) -> None:
        report = score_fields(
            [labelled("a", "iban"), labelled("b", None)],
            [verdict("a", None), verdict("b", "jwt")],
        )

        assert dict(report.entities) == {
            "iban": Metrics(support=1, predicted=0, correct=0),
            "jwt": Metrics(support=0, predicted=1, correct=0),
        }


class TestSpanScore:
    def test_exact_and_overlapping_spans(self) -> None:
        text = LabelledString(
            "aaaa bbbb cccc dddd",
            (Span(0, 4, "x"), Span(5, 9, "x"), Span(10, 14, "y")),
        )
        found = [finding(0, 4, "x"), finding(4, 9, "x"), finding(15, 19, "y"), finding(10, 14, "x")]
        report = score_strings([text], [found])

        assert report.exact["x"] == Metrics(support=2, predicted=3, correct=1)
        assert report.overlap["x"] == Metrics(support=2, predicted=3, correct=2)
        assert (
            report.exact["y"] == report.overlap["y"] == Metrics(support=1, predicted=1, correct=0)
        )
        assert (report.exact["y"].precision, report.exact["y"].f1) == (0.0, 0.0)

    def test_a_chain_deeper_than_the_recursion_limit_is_matched(self) -> None:
        n = 3000
        text = LabelledString(
            "x" * (2 * n + 1),
            tuple(Span(2 * i, 2 * i + 2, "x") for i in range(n)),
        )
        found = [finding(2 * i + 1, 2 * i + 3, "x") for i in range(n)] + [finding(0, 1, "x")]

        assert score_strings([text], [found]).overlap["x"].correct == n

    def test_counts_add_up_across_strings(self) -> None:
        first = LabelledString("x" * 10, (Span(0, 4, "x"),))
        second = LabelledString("x" * 10, (Span(0, 4, "x"), Span(5, 9, "x")))
        report = score_strings(
            [first, second],
            [[finding(0, 4, "x")], [finding(0, 4, "x"), finding(6, 9, "x")]],
        )

        assert report.exact["x"] == Metrics(support=3, predicted=3, correct=2)
        assert report.overlap["x"] == Metrics(support=3, predicted=3, correct=3)

    @given(expected=SPANS.filter(bool), found=SPANS)
    def test_overlaps_are_credited_as_the_largest_one_to_one_pairing(
        self,
        expected: list[tuple[int, int]],
        found: list[tuple[int, int]],
    ) -> None:
        text = LabelledString("x" * 20, tuple(Span(start, end, "x") for start, end in expected))
        report = score_strings([text], [[finding(start, end, "x") for start, end in found]])

        assert report.overlap["x"].correct == largest_pairing(expected, found)

    def test_an_entity_only_predicted_has_no_recall(self) -> None:
        metrics = score_strings([LabelledString("abc", ())], [[finding(0, 3, "x")]]).exact["x"]

        assert (metrics.precision, metrics.recall, metrics.f1) == (0.0, None, None)


class TestCallersMeasureToo:
    def test_a_callers_own_file_scores_and_renders(self, tmp_path: Path) -> None:
        rows = [
            {
                "path": ["crm", "contact", "mail"],
                "values": ["x@example.org"],
                "entity": "email_address",
            },
            {"path": ["crm", "contact", "alt_mail"], "entity": "email_address"},
            {"path": ["crm", "contact", "notes"], "type_hint": "text", "entity": None},
        ]
        source = tmp_path / "mine.jsonl"
        source.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        fields = load_fields(source)
        verdicts = [
            FieldVerdict(path=item.field.path, entity=e, score=0.9, alternates=(), support=())
            for item, e in zip(fields, ["email_address", None, None], strict=True)
        ]

        assert score_fields(fields, verdicts).render() == (
            "entity           support  predicted    correct  precision     recall         f1\n"
            "email_address          2          1          1     1.0000     0.5000     0.6667\n"
            "\n"
            "confusion (expected -> predicted: fields)\n"
            "  email_address -> (none): 1"
        )


class TestFiles:
    def test_fields_survive_a_round_trip(self, tmp_path: Path) -> None:
        fields = [
            LabelledField(Field(("s", "t", "c"), ("a", 1, None), "varchar(8)", "a column"), "pin"),
            LabelledField(Field(("s", "t", "d")), None),
        ]
        write_fields(fields, tmp_path / "f.jsonl")

        assert load_fields(tmp_path / "f.jsonl") == fields

    def test_strings_survive_a_round_trip_with_code_point_offsets(self, tmp_path: Path) -> None:
        name = "Zo" + chr(0xEB)
        strings = [
            LabelledString(f"{name} wrote", (Span(0, 3, "person_name"),)),
            LabelledString("", ()),
        ]
        write_strings(strings, tmp_path / "s.jsonl")
        loaded = load_strings(tmp_path / "s.jsonl")

        assert loaded == strings
        assert loaded[0].text[0:3] == name

    def test_files_are_written_as_utf8_whatever_the_locale(self, tmp_path: Path) -> None:
        target = tmp_path / "s.jsonl"
        script = (
            "import sys\n"
            "from shtum.eval import LabelledString, write_strings\n"
            "write_strings([LabelledString('Zo' + chr(0xEB), ())], sys.argv[1])\n"
        )
        ascii_locale = {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
        subprocess.run(
            [sys.executable, "-c", script, str(target)],
            env={
                **os.environ,
                **ascii_locale,
                "PYTHONPATH": str(Path(shtum.__file__).resolve().parents[1]),
            },
            check=True,
        )

        assert target.read_bytes() == b'{"text": "Zo\xc3\xab", "spans": []}\n'

    def test_lines_ending_in_a_lone_carriage_return_load(self, tmp_path: Path) -> None:
        source = tmp_path / "mac.jsonl"
        source.write_bytes(b'{"text": "a", "spans": []}\r{"text": "b", "spans": []}\r')

        assert [item.text for item in load_strings(source)] == ["a", "b"]


FIELD_LINES = [
    "[1, 2]",
    "{nope",
    '{"path": ["t", "c"]}',
    '{"path": ["t", "c"], "entity": null, "label": "x"}',
    '{"path": [], "entity": null}',
    '{"path": ["t", 3], "entity": null}',
    '{"path": "t", "entity": null}',
    '{"path": ["t"], "values": "abc", "entity": null}',
    '{"path": ["t"], "entity": 7}',
    '{"path": ["t"], "type_hint": 5, "entity": null}',
    '{"path": ["t"], "description": [], "entity": null}',
]
STRING_LINES = [
    '{"text": "abc"}',
    '{"text": "abc", "spans": "x"}',
    '{"text": "abc", "spans": [{"start": 0, "end": 1}]}',
    '{"text": 1, "spans": []}',
    '{"text": "abc", "spans": [[0, 1]]}',
    '{"text": "abc", "spans": [{"start": 0, "end": 4, "entity": "x"}]}',
    '{"text": "abc", "spans": [{"start": 2, "end": 2, "entity": "x"}]}',
    '{"text": "abc", "spans": [{"start": true, "end": 2, "entity": "x"}]}',
    '{"text": "abc", "spans": [{"start": 0, "end": 1, "entity": null}]}',
]
MALFORMED = [
    *(
        (load_fields, ('{"path": ["t"], "entity": null}\n\n' + line + "\n").encode(), 3)
        for line in FIELD_LINES
    ),
    *((load_strings, (line + "\n").encode(), 1) for line in STRING_LINES),
    (load_strings, b'{"text": "ok", "spans": []}\n{"text": "\xff"}\n', 2),
]
EMPTY_SPANS = [
    pytest.param(
        (Span(0, 10, "x"), Span(10, 20, "x")),
        [(5, 5), (10, 10)],
        Metrics(support=2, predicted=2, correct=1),
        id="an empty finding overlaps only a span strictly around it",
    ),
    pytest.param(
        (Span(0, 10, "x"),),
        [(10, 10)],
        Metrics(support=1, predicted=1, correct=0),
        id="an empty finding at the end of a span",
    ),
    pytest.param(
        (Span(5, 5, "x"), Span(10, 10, "x")),
        [(0, 10)],
        Metrics(support=2, predicted=1, correct=1),
        id="an empty span overlaps only a finding strictly around it",
    ),
]


@pytest.mark.parametrize(("spans", "found", "expected"), EMPTY_SPANS)
def test_an_empty_span_or_finding_overlaps_only_what_is_strictly_around_it(
    spans: tuple[Span, ...],
    found: list[tuple[int, int]],
    expected: Metrics,
) -> None:
    report = score_strings(
        [LabelledString("x" * 20, spans)],
        [[finding(start, end, "x") for start, end in found]],
    )

    assert report.overlap["x"] == expected


@pytest.mark.parametrize(
    ("load", "content", "lineno"),
    MALFORMED,
    ids=[content.decode(errors="replace")[:60] for _, content, _ in MALFORMED],
)
def test_a_malformed_line_names_its_file_and_line(
    tmp_path: Path,
    load: Callable[[Path], object],
    content: bytes,
    lineno: int,
) -> None:
    source = tmp_path / "bad.jsonl"
    source.write_bytes(content)

    with pytest.raises(ValueError, match=rf"bad\.jsonl:{lineno}:"):
        load(source)
