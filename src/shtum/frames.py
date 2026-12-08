"""Dataframe inputs through narwhals (the `frames` extra): series to findings, columns to fields."""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from types import ModuleType
from typing import Any

from .types import Field, Finding


__all__ = ["frame_fields", "frame_kind", "scan_series"]

_LIBRARIES = frozenset(
    {
        "cudf",
        "dask",
        "dask_expr",
        "duckdb",
        "ibis",
        "modin",
        "narwhals",
        "pandas",
        "polars",
        "pyarrow",
        "pyspark",
        "sqlframe",
    },
)
_FRAMES = {
    "DuckDBPyRelation": frozenset({"duckdb"}),
    "LazyFrame": frozenset({"narwhals", "polars"}),
    "RecordBatch": frozenset({"pyarrow"}),
    "Table": frozenset({"ibis", "pyarrow"}),
}
_NARWHALS_APIS = frozenset({"narwhals.stable.v1", "narwhals.stable.v2"})
_SEQUENCES = ("Array", "Categorical", "Index")
_TEXTS = frozenset({"empty", "string"})
_SERIES_PROTOCOLS = ("__narwhals_series__", "__arrow_c_array__")
_FRAME_PROTOCOLS = ("__narwhals_dataframe__", "__narwhals_lazyframe__", "__arrow_c_stream__")
_COLUMNS = ("value_index", "entity", "start", "end", "score", "detector", "special_use", "decoded")
_ENGINES = {"pandas": "pyarrow", "polars": "polars", "pyarrow": "pyarrow"}


def frame_kind(obj: object) -> str | None:
    """`series`, `frame`, `other` or None for a plain sequence, judged without importing a library.

    The nearest class of a dataframe library in `obj`'s class hierarchy that names a kind decides:
    its series and pyarrow arrays are series, its dataframes and tables frames, its indexes,
    extension arrays and categoricals plain sequences. Any other object with a class of those
    libraries, such as a reader or a groupby, is `other`, unless it is a list or a tuple.
    """

    library = False

    for kind in type(obj).__mro__:
        if (package := kind.__module__.partition(".")[0]) not in _LIBRARIES:
            continue

        library, name = True, kind.__name__

        if name.endswith("Series") or (
            kind.__module__.startswith("pyarrow") and name.endswith("Array")
        ):
            return "series"

        if name.endswith("DataFrame") or package in _FRAMES.get(name, ()):
            return "frame"

        if name.endswith(_SEQUENCES):
            return None

    if library and not isinstance(obj, list | tuple):
        return "other"

    if any(hasattr(obj, protocol) for protocol in _SERIES_PROTOCOLS):
        return "series"

    return "frame" if any(hasattr(obj, protocol) for protocol in _FRAME_PROTOCOLS) else None


def scan_series(
    series: Any,
    scan: Callable[[list[object], str | None], list[list[Finding]]],
) -> Any:
    """Scan a series' distinct values with `scan` and return its findings frame, same library.

    One row per finding: `value_index` is the row's position, then entity, start, end, score,
    detector, special_use and decoded, the encodings joined by commas or null.
    Values of a nested type, or of an object type holding more than text,
    are scanned one by one, nulls holding nothing. `scan` is also given the engine of the series'
    library that detectors may run patterns in, or None. A narwhals series gets a frame of its own
    narwhals API.
    """

    nw = _narwhals()

    if isinstance(series, sys.modules["narwhals"].Series):
        module = next(
            (kind.__module__ for kind in type(series).__mro__ if kind.__module__ in _NARWHALS_APIS),
            "narwhals",
        )
        api = sys.modules[module]

        return api.from_native(scan_series(series.to_native(), scan), eager_only=True)

    values = nw.from_native(_readable(series), series_only=True).alias("value")
    found: dict[str, list[object]] = {column: [] for column in _COLUMNS}

    if _opaque(values, nw):
        nulls = values.is_null().to_list()
        texts = [
            None if null else value for value, null in zip(values.to_list(), nulls, strict=True)
        ]

        for index, findings in enumerate(scan(texts, None)):
            _append(found, index, findings)

        return nw.to_native(
            _findings_frame(found, values, nw).sort(["value_index", "start", "end", "entity"]),
        )

    distinct = values.unique().drop_nulls()

    for index, findings in enumerate(scan(distinct.to_list(), _engine(values))):
        _append(found, index, findings)

    if not found["entity"]:
        return nw.to_native(_findings_frame(found, values, nw))

    lookup = (
        distinct.to_frame()
        .with_row_index("distinct")
        .with_columns(nw.col("distinct").cast(nw.Int64()))
    )
    rows = values.to_frame().with_row_index("value_index").join(lookup, on="value")
    found["distinct"] = found.pop("value_index")
    matched = nw.from_dict(found, schema=_schema(nw, "distinct"), backend=values.implementation)
    joined = rows.join(matched, on="distinct").with_columns(nw.col("value_index").cast(nw.Int64()))

    return nw.to_native(joined.sort(["value_index", "start", "end", "entity"]).select(*_COLUMNS))


def frame_fields(frame: Any, prefix: Sequence[str]) -> tuple[list[Field], str | None]:
    """One field per column, its path `prefix` plus the column's name and its type the dtype's.

    The field holds the column's distinct values, or every value of a nested type or of an object
    type holding more than text, nulls left out. The engine of the frame's library that detectors
    may run patterns in, or None, comes beside the fields. Raises `TypeError` for a lazy frame,
    which the caller materialises.
    """

    nw = _narwhals()
    table = nw.from_native(_batched(frame))

    if isinstance(table, nw.LazyFrame):
        name = type(frame).__name__
        message = f"classify reads an eager frame, not a lazy {name}; materialise it first"

        raise TypeError(message)

    fields = []

    for name in table.columns:
        column = table.get_column(name)
        column = nw.from_native(_readable(column.to_native()), series_only=True)

        if _opaque(column, nw):
            nulls = column.is_null().to_list()
            values = [
                value for value, null in zip(column.to_list(), nulls, strict=True) if not null
            ]
        else:
            values = column.unique().drop_nulls().to_list()

        fields.append(Field((*prefix, str(name)), tuple(values), str(column.dtype)))

    return fields, _engine(table)


def _append(found: dict[str, list[object]], index: int, findings: Sequence[Finding]) -> None:
    for f in findings:
        for column, item in zip(
            _COLUMNS,
            (
                index,
                f.entity,
                f.start,
                f.end,
                f.score,
                f.detector,
                f.special_use,
                ",".join(f.decoded) or None,
            ),
            strict=True,
        ):
            found[column].append(item)


def _engine(data: Any) -> str | None:
    engine = _ENGINES.get(data.implementation.value)

    return engine if engine in sys.modules else None


def _findings_frame(found: dict[str, list[object]], values: Any, nw: ModuleType) -> Any:
    return nw.from_dict(found, schema=_schema(nw, "value_index"), backend=values.implementation)


def _schema(nw: ModuleType, index: str) -> dict[str, Any]:
    return {
        index: nw.Int64(),
        "entity": nw.String(),
        "start": nw.Int64(),
        "end": nw.Int64(),
        "score": nw.Float64(),
        "detector": nw.String(),
        "special_use": nw.String(),
        "decoded": nw.String(),
    }


def _opaque(column: Any, nw: ModuleType) -> bool:
    # narwhals names a pandas object column after its first hundred values alone.
    mixed = column.implementation.is_pandas_like() and str(nw.to_native(column).dtype) == "object"

    return mixed or column.dtype.is_nested() or column.dtype in (nw.Object, nw.Unknown)


def _readable(series: Any) -> Any:
    # narwhals refuses a bare pyarrow Array, and pyarrow joins on no view type. pandas rebuilds
    # object text as pyarrow strings, which cannot hold a lone surrogate; its python strings can.
    pyarrow = sys.modules.get("pyarrow")
    pandas = sys.modules.get("pandas")

    if (
        pandas is not None
        and isinstance(series, pandas.Series)
        and str(series.dtype) == "object"
        and pandas.api.types.infer_dtype(series, skipna=True) in _TEXTS
    ):
        return series.astype(pandas.StringDtype("python"))

    if pyarrow is not None and isinstance(series, pyarrow.Array | pyarrow.ChunkedArray):
        chunked = pyarrow.chunked_array([series]) if isinstance(series, pyarrow.Array) else series
        large = _large(pyarrow, chunked.type)

        return chunked if large is None else chunked.cast(large)

    if pandas is not None and isinstance(getattr(series, "dtype", None), pandas.ArrowDtype):
        large = _large(sys.modules["pyarrow"], series.dtype.pyarrow_dtype)

        if large is not None:
            cast = series.array.__arrow_array__().cast(large)

            return pandas.Series(pandas.arrays.ArrowExtensionArray(cast), index=series.index)

    return series


def _large(pyarrow: ModuleType, kind: Any) -> Any:
    if not hasattr(pyarrow, "string_view"):
        return None

    views = {
        pyarrow.string_view(): pyarrow.large_string(),
        pyarrow.binary_view(): pyarrow.large_binary(),
    }

    if pyarrow.types.is_dictionary(kind) and kind.value_type in views:
        return pyarrow.dictionary(kind.index_type, views[kind.value_type])

    return views.get(kind)


def _batched(frame: Any) -> Any:
    pyarrow = sys.modules.get("pyarrow")

    if pyarrow is not None and isinstance(frame, pyarrow.RecordBatch):
        return pyarrow.Table.from_batches([frame])

    return frame


def _narwhals() -> ModuleType:
    try:
        import narwhals.stable.v2 as narwhals
    except ImportError as error:
        message = "dataframe input needs narwhals: pip install shtum[frames]"

        raise ImportError(message) from error

    return narwhals
