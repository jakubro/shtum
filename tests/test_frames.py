"""Scan and classify take pandas, polars and pyarrow data and answer in the caller's library."""

from __future__ import annotations

import base64
import datetime as dt
import importlib
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import pandas as pd
import polars as pl
import pyarrow as pa
import pytest

import shtum
from shtum import Field, Finding, Scanner


VALUES = [
    "ada@example.org",
    None,
    "call +1 202 555 0142 or mail bo@example.com",
    "ada@example.org",
    "nothing here",
    "",
]
COLUMNS = [
    "value_index",
    "entity",
    "start",
    "end",
    "score",
    "detector",
    "special_use",
    "decoded",
]
ROW = COLUMNS[:-1]
LIBRARIES: dict[str, Callable[[list[Any]], Any]] = {
    "pandas": pd.Series,
    "polars": pl.Series,
    "pyarrow array": pa.array,
    "pyarrow chunked array": lambda values: pa.chunked_array([values[:2], values[2:]]),
    "pyarrow large string": lambda values: pa.array(values, pa.large_string()),
    "pyarrow string view": lambda values: pa.array(values, pa.string_view()),
    "polars to arrow": lambda values: pl.Series(values).to_arrow(),
}


def rows(frame: object) -> list[tuple[object, ...]]:
    """A findings frame's rows as tuples but for `decoded`, a missing cell as None, any library."""

    if isinstance(frame, pd.DataFrame):
        return [
            tuple(None if pd.isna(cell) else cell for cell in row)
            for row in frame[ROW].itertuples(index=False)
        ]

    if isinstance(frame, pl.DataFrame):
        return frame.select(ROW).rows()

    assert isinstance(frame, pa.Table), type(frame)

    return [tuple(record[c] for c in ROW) for record in frame.to_pylist()]


def flattened(found: list[list[Finding]]) -> list[tuple[object, ...]]:
    """The list path's findings as findings-frame rows."""

    return [
        (index, f.entity, f.start, f.end, f.score, f.detector, f.special_use)
        for index, findings in enumerate(found)
        for f in findings
    ]


@dataclass
class Counting:
    """Reports nothing and remembers every text it was given."""

    name: str = "counting"
    entities: frozenset[str] = frozenset({"email_address"})
    seen: list[str] = field(default_factory=list)

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Record the texts."""

        self.seen.extend(texts)

        return [[] for _ in texts]


class TestSeries:
    @pytest.mark.parametrize("library", LIBRARIES)
    def test_a_series_gives_the_findings_the_same_values_as_a_list_give(self, library: str) -> None:
        frame = Scanner().scan_values(LIBRARIES[library](VALUES))

        assert rows(frame) == flattened(Scanner().scan_values(VALUES))
        assert len(rows(frame)) == 4

    @pytest.mark.parametrize(
        ("library", "kind"),
        [("pandas", pd.DataFrame), ("polars", pl.DataFrame), ("pyarrow array", pa.Table)],
    )
    def test_the_answer_comes_in_the_caller_s_library(self, library: str, kind: type) -> None:
        frame = Scanner().scan_values(LIBRARIES[library](VALUES))

        assert isinstance(frame, kind)
        assert (
            list(frame.columns if not isinstance(frame, pa.Table) else frame.column_names)
            == COLUMNS
        )

    @pytest.mark.parametrize("library", LIBRARIES)
    def test_a_series_with_nothing_found_gives_an_empty_frame_with_every_column(
        self,
        library: str,
    ) -> None:
        frame = Scanner().scan_values(LIBRARIES[library](["nothing", None, "here"]))

        assert rows(frame) == []
        assert len(frame.columns if not isinstance(frame, pa.Table) else frame.column_names) == 8

    @pytest.mark.parametrize("library", LIBRARIES)
    def test_a_decoded_finding_names_its_encodings_in_its_row(self, library: str) -> None:
        encoded = base64.b64encode(b"reach ana.ruiz@mail.test today").decode()
        frame = Scanner().scan_values(LIBRARIES[library](["plain", encoded]))

        assert _decoded(frame) == ["base64"]

    def test_the_value_index_is_the_row_s_position_whatever_the_series_index(self) -> None:
        series = pd.Series(["x", "ada@example.org"], index=["first", "second"])

        assert rows(Scanner().scan_values(series))[0][0] == 1

    def test_each_distinct_value_reaches_a_detector_once(self) -> None:
        counting = Counting()
        values = [f"value {index % 25}" for index in range(10_000)]
        Scanner([counting]).scan_values(pl.Series(values))

        assert sorted(counting.seen) == sorted({*values})

    def test_a_pyarrow_without_view_types_is_read(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delattr(pa, "string_view")

        assert rows(Scanner().scan_values(pa.array(VALUES))) == flattened(
            Scanner().scan_values(VALUES),
        )

    @pytest.mark.parametrize("api", ["narwhals", "narwhals.stable.v1", "narwhals.stable.v2"])
    @pytest.mark.parametrize("kind", [pa.string(), pa.string_view()], ids=["string", "view"])
    def test_a_narwhals_series_gets_a_frame_of_its_own_narwhals_api(
        self,
        api: str,
        kind: pa.DataType,
    ) -> None:
        nw = importlib.import_module(api)
        series = nw.from_native(pa.chunked_array([pa.array(VALUES, kind)]), series_only=True)
        frame = Scanner().scan_values(series)

        assert type(frame) is nw.DataFrame
        assert rows(frame.to_native()) == flattened(Scanner().scan_values(VALUES))

    @pytest.mark.parametrize("api", ["narwhals", "narwhals.stable.v1", "narwhals.stable.v2"])
    def test_a_subclass_of_a_narwhals_series_gets_a_frame_of_its_api(self, api: str) -> None:
        nw = importlib.import_module(api)
        series = nw.from_native(pa.chunked_array([VALUES]), series_only=True)
        series.__class__ = type("Tagged", (type(series),), {})

        assert type(Scanner().scan_values(series)) is nw.DataFrame


class TestFrameClassify:
    @pytest.mark.parametrize(
        "build",
        [pd.DataFrame, pl.DataFrame, pa.table],
        ids=["pandas", "polars", "pyarrow"],
    )
    def test_one_verdict_per_column_equal_to_classifying_the_columns_as_fields(
        self,
        build: Callable[[dict[str, list[object]]], Any],
    ) -> None:
        data: dict[str, list[object]] = {
            "email": ["ada@example.org", "bo@example.com", "ada@example.org"],
            "opted_in_email": [True, False, True],
            "phone": [12025550142, 13125550199, 12025550142],
            "notes": ["clear sky", "the dome opens", "clear sky"],
        }
        hints = {
            "email": "String",
            "opted_in_email": "Boolean",
            "phone": "Int64",
            "notes": "String",
        }
        expected = Scanner().classify(
            [
                Field(("crm", "people", column), tuple(values), hints[column])
                for column, values in data.items()
            ],
        )
        verdicts = Scanner().classify(build(data), prefix=("crm", "people"))

        assert verdicts == expected
        assert [v.entity for v in verdicts] == ["email_address", None, "phone_number", None]

    def test_a_column_lists_what_leaked_into_it_as_its_fields_do(self) -> None:
        notes = [f"called back about order {n}" for n in range(30)] + ["ssn 536-90-4417"]
        (verdict,) = Scanner().classify(pd.DataFrame({"notes": notes}), prefix=("crm",))
        (expected,) = Scanner().classify([Field(("crm", "notes"), tuple(notes), "String")])

        assert verdict == expected
        assert [leak.entity for leak in verdict.leaks] == ["us_ssn"]

    def test_missing_values_are_not_values(self) -> None:
        values = ["ada@example.org", None, None]
        (verdict,) = Scanner().classify(pd.DataFrame({"contact": values}), prefix=("t",))
        (expected,) = Scanner().classify([Field(("t", "contact"), ("ada@example.org",), "String")])

        assert verdict == expected

    def test_a_record_batch_is_read_as_a_table(self) -> None:
        batch = pa.RecordBatch.from_pydict({"email": ["ada@example.org"]})

        assert Scanner().classify(batch, prefix=("t",))[0].entity == "email_address"

    def test_view_columns_and_their_nulls_are_read(self) -> None:
        table = pa.table(
            {
                "email": pa.array(["ada@example.org", None], pa.string_view()),
                "notes": pa.array([["ada@example.org"], None], pa.list_(pa.string_view())),
            },
        )
        email, notes = Scanner().classify(table, prefix=("t",))
        (expected,) = Scanner().classify([Field(("t", "email"), ("ada@example.org",), "String")])

        assert email == expected
        assert notes.path == ("t", "notes")

    def test_integer_column_labels_become_text_path_parts(self) -> None:
        verdicts = Scanner().classify(
            pd.DataFrame({0: ["ada@example.org"], 1: ["nothing"]}),
            prefix=("t",),
        )

        assert [v.path for v in verdicts] == [("t", "0"), ("t", "1")]
        assert verdicts[0].entity == "email_address"


def findings_of(result: object) -> list[tuple[object, ...]]:
    """A scan's findings as rows, whether it answered with lists or with a frame."""

    if isinstance(result, list):
        return flattened(cast("list[list[Finding]]", result))

    return rows(result)


def same_findings_cases() -> list[Any]:
    """Each kind of sequence a dataframe library holds, beside the plain values it stands for."""

    from pandas.core.arraylike import OpsMixin

    dicts: list[object] = [{"mail": "ada@example.org"}, None, {"mail": "ada@example.org"}]
    numbers: list[object] = [4111111111111111, 4111111111111111.0, "4111111111111111"]
    pair: list[object] = ["ada@example.org", "nothing here"]
    notes: list[object] = [*(f"note {index}" for index in range(100)), {"mail": "ada@example.org"}]
    integers: list[object] = [41111111, 4111111111111111, None, 4111111111111111]
    dates: list[object] = [dt.date(2026, 10, 23), None]
    surrogate: list[object] = ["\ud800 ada@example.org", "nothing here", None]
    views = pa.chunked_array([pa.array(VALUES, pa.string_view())])

    return [
        pytest.param(pd.Series(dicts, dtype=object), dicts, id="dicts"),
        pytest.param(
            pd.Series(numbers, dtype=object),
            numbers,
            id="equal numbers of different types",
        ),
        pytest.param(pd.Index(pair), pair, id="index"),
        pytest.param(pd.array(pair), pair, id="extension array"),
        pytest.param(pd.Categorical(pair), pair, id="categorical"),
        pytest.param(type("Measured", (OpsMixin, list), {})(pair), pair, id="pandas mixin"),
        pytest.param(type("Measured", (pd.Series,), {})(VALUES), VALUES, id="series subclass"),
        pytest.param(
            pd.Series(notes, dtype=object),
            notes,
            id="object column typed by its first values",
        ),
        pytest.param(pd.Series(surrogate, dtype=object), surrogate, id="lone surrogate"),
        pytest.param(
            pl.Series(VALUES, dtype=pl.Categorical).to_arrow(compat_level=pl.CompatLevel.newest()),
            VALUES,
            id="arrow dictionary of views",
        ),
        pytest.param(
            pd.Series(pd.arrays.ArrowExtensionArray(views)),
            VALUES,
            id="pandas arrow views",
        ),
        pytest.param(
            pd.Series(VALUES, dtype=pd.ArrowDtype(pa.string())),
            VALUES,
            id="arrow-backed pandas strings",
        ),
        pytest.param(pd.Series(integers, dtype="Int64"), integers, id="integers"),
        pytest.param(pl.Series(dates), dates, id="dates"),
        pytest.param(pa.array([None, None]), [None, None], id="all null"),
    ]


@pytest.mark.parametrize(("series", "values"), same_findings_cases())
def test_any_sequence_of_a_dataframe_library_gives_the_findings_its_values_give(
    series: object,
    values: list[object],
) -> None:
    assert findings_of(Scanner().scan_values(cast("Any", series))) == flattened(
        Scanner().scan_values(values),
    )


def test_a_pyarrow_without_view_types_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(pa, "string_view")

    assert rows(Scanner().scan_values(pa.array(VALUES))) == flattened(Scanner().scan_values(VALUES))


REFUSALS = [
    pytest.param(
        lambda: Scanner().scan_values(
            cast(
                "Any",
                pa.RecordBatchReader.from_batches(pa.schema([("a", pa.string())]), []),
            ),
        ),
        "RecordBatchReader",
        id="a record batch reader",
    ),
    pytest.param(
        lambda: Scanner().scan_values(cast("Any", pd.DataFrame({"email": VALUES}))),
        "DataFrame",
        id="a dataframe for scan_values",
    ),
    pytest.param(
        lambda: Scanner().classify(cast("Any", pl.LazyFrame({"email": ["ada@example.org"]}))),
        "LazyFrame",
        id="a lazy frame",
    ),
    pytest.param(
        lambda: Scanner().classify(cast("Any", pl.Series(["ada@example.org"]))),
        "scan_values",
        id="a series for classify",
    ),
    pytest.param(
        lambda: Scanner().classify(cast("Any", [Field(("crm", "email"))]), prefix=("crm",)),
        "prefix",
        id="a prefix beside fields",
    ),
]


@pytest.mark.parametrize(("run", "subject"), REFUSALS)
def test_an_input_of_the_wrong_kind_is_refused_naming_the_subject(
    run: Callable[[], object],
    subject: str,
) -> None:
    with pytest.raises(TypeError, match=subject):
        run()


class TestWithoutTheExtra:
    @pytest.mark.parametrize(
        "call",
        [
            "Scanner([]).scan_values(pd.Series(['a']))",
            "Scanner([]).classify(pd.DataFrame({'a': ['b']}))",
        ],
    )
    def test_a_dataframe_without_narwhals_names_the_extra(self, call: str) -> None:
        result = _run(
            "import sys\n"
            "sys.modules['narwhals'] = None\n"
            "import pandas as pd\n"
            "from shtum import Scanner\n"
            "try:\n"
            f"    {call}\n"
            "except ImportError as error:\n"
            "    print(error)\n",
        )

        assert "pip install shtum[frames]" in result

    def test_dispatch_imports_no_dataframe_library_the_caller_did_not(self) -> None:
        result = _run(
            "import sys\n"
            "import polars as pl\n"
            "from shtum import Scanner\n"
            "Scanner().scan_values(['ada@example.org'])\n"
            "listed = sorted(m for m in ('narwhals', 'pandas', 'pyarrow') if m in sys.modules)\n"
            "Scanner().scan_values(pl.Series(['ada@example.org']))\n"
            "print(listed, 'pandas' in sys.modules)\n",
        )

        assert result == "[] False\n"


def _run(script: str) -> str:
    completed = subprocess.run(
        [sys.executable, "-c", script],
        env={**os.environ, "PYTHONPATH": str(Path(shtum.__file__).resolve().parents[1])},
        capture_output=True,
        text=True,
        check=True,
    )

    return completed.stdout


def _decoded(frame: object) -> list[object]:
    if isinstance(frame, pd.DataFrame):
        return frame["decoded"].tolist()

    if isinstance(frame, pl.DataFrame):
        return frame["decoded"].to_list()

    assert isinstance(frame, pa.Table), type(frame)

    return frame.column("decoded").to_pylist()
