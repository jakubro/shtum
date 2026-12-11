"""The numbers in the code and the shipped data: what each is, how it was set and where it lives."""

from __future__ import annotations

import gzip
import tomllib
from collections import Counter
from collections.abc import Iterable
from importlib import import_module
from pathlib import Path
from typing import Any

from . import census
from .tables import number, table


SET = {
    "hand": "set by hand",
    "sweep": "chosen from the adjudication sweep over the training splits and typed in",
    "file": "hand-kept file",
    "corpus": "taken from the vendored rule file",
    "fetched": "written by the script that fetched the file",
    "format": "as the format, standard or issuer defines it",
    "definition": "follows from a definition: a formula, a unit, the size of a character set or an integer type",
    "layout": "follows from the layout of what the code reads: a position, a slice bound or a width",
}
SPEC = tomllib.loads(Path(__file__).with_name("fixed.toml").read_text(encoding="utf-8"))
CONTAINERS = dict | tuple | list | set | frozenset | bytes | range
BYTE_VALUES = 256


def constant(module: str, name: str) -> Any:
    """Return the constant `name` of `module`."""

    return getattr(import_module(module), name)


def fixed() -> str:
    """Return each named number setting a score, threshold, share, length or reach, with its role.

    Raises `SystemExit` when the numbers the code and the shipped data write and the rows of
    `fixed.toml` differ.
    """

    _complete()
    rows = []

    for row in SPEC["number"]:
        held = constant(row["module"], row["constant"])
        value = held[row["key"]] if "key" in row else held
        where = _where(row["module"], row["constant"])
        rows.append((row["label"], f"`{number(value)}`", SET[row["set"]], where, row["meaning"]))

    return table(["Number", "Value", "How it was set", "Where", "What it does"], rows)


def bounds() -> str:
    """Return every other named number: what it bounds, presents or restates, with its value."""

    rows = []

    for row in SPEC["bound"]:
        held = constant(row["module"], row["constant"])

        if isinstance(held, range):
            value = f"{held.start} to {held.stop - 1}"
        elif isinstance(held, CONTAINERS):
            value = f"{len(held)} entries"
        else:
            value = number(held)

        rows.append(
            (
                _where(row["module"], row["constant"]),
                f"`{value}`",
                SET[row["set"]],
                row["meaning"],
            ),
        )

    return table(["Constant", "Value", "How it was set", "What it is"], rows)


def collections() -> str:
    """Return every value each named collection holds, folded."""

    rows = []

    for row in SPEC["number"] + SPEC["bound"]:
        held = constant(row["module"], row["constant"])

        if isinstance(held, CONTAINERS) and "key" not in row:
            rows.append((_where(row["module"], row["constant"]), _cell(_written(held))))

    return _folded("Every value of every named collection", table(["Constant", "Values"], rows))


def inline() -> str:
    """Return the numbers written inside code that no named constant holds, with their values."""

    rows = [
        (
            "; ".join(
                f"{_inside(place)}: `{_tally(values)}`" for place, values in row["places"].items()
            ),
            SET[row["set"]],
            row["meaning"],
        )
        for row in SPEC["inline"]
    ]

    return _folded(
        "Every number written inside a function",
        table(["Where, with its numbers", "How it was set", "What they are"], rows),
    )


def data() -> str:
    """Return the numbers in the shipped TOML files other than the fitted ones, with their roles."""

    found = census.data()
    rows = [
        (
            row["label"],
            f"`{_tally(found[(row['file'], row['key'])])}`",
            SET[row["set"]],
            f"`{row['key']}` in `{row['file']}`",
            row["meaning"],
        )
        for row in SPEC["data"]
    ]

    return table(["Number", "Values", "How it was set", "Where", "What it does"], rows)


def files() -> str:
    """Return every other shipped file with the numbers it holds."""

    rows = [
        (f"`{row['path']}`", _held(row), SET.get(row["set"], "-"), row["meaning"])
        for row in SPEC["file"]
    ]

    return table(["File", "Numbers it holds", "How they were set", "What it holds"], rows)


def _where(module: str, name: str) -> str:
    path = Path(import_module(module).__file__ or "").relative_to(census.ROOT)

    return census.where(path.as_posix(), name)


def _inside(place: str) -> str:
    path, _, function = place.partition(":")

    return f"`{function}` in `{path}`"


def _tally(values: Iterable[float]) -> str:
    counts = Counter(values)

    return ", ".join(
        number(value) if count == 1 else f"{number(value)} x{count}"
        for value, count in sorted(counts.items())
    )


def _held(row: dict[str, Any]) -> str:
    if row["set"] == "none":
        return "none"

    data = gzip.decompress((census.ROOT / row["path"]).read_bytes())

    if "column" in row:
        numbers = [
            int(line.split("\t")[row["column"] - 1]) for line in data.decode("utf-8").splitlines()
        ]
    else:
        numbers, offset = [], 0

        while offset < len(data):
            numbers.append(data[offset])
            offset += 1 + data[offset]

    return f"`{len(numbers)} values, {number(min(numbers))} to {number(max(numbers))}`"


def _written(value: object) -> str:
    if isinstance(value, bytes) and len(value) == BYTE_VALUES:
        moved = [f"{code} -> {byte}" for code, byte in enumerate(value) if code != byte]

        return "bytes translated: " + ", ".join(moved)

    if isinstance(value, dict):
        return "{" + ", ".join(f"{_written(k)}: {_written(v)}" for k, v in value.items()) + "}"

    if isinstance(value, set | frozenset):
        return "{" + ", ".join(map(_written, sorted(value))) + "}"

    if isinstance(value, list | tuple):
        return "(" + ", ".join(map(_written, value)) + ("," if len(value) == 1 else "") + ")"

    if isinstance(value, range):
        return f"{value.start} to {value.stop - 1}"

    if isinstance(value, int | float) and not isinstance(value, bool):
        return number(value)

    return repr(value)


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _folded(summary: str, body: str) -> str:
    return "\n".join(["<details>", f"<summary>{summary}</summary>", "", body, "", "</details>"])


def _complete() -> None:
    listed = {_where(row["module"], row["constant"]) for row in SPEC["number"] + SPEC["bound"]}
    found = {census.where(path, name) for path, name in census.constants()}
    problems = _differences("named numbers", found, listed)
    problems += _keys()

    listed_inline = {
        tuple(place.split(":", 1)): tuple(values)
        for row in SPEC["inline"]
        for place, values in row["places"].items()
    }
    found_inline = census.inline()
    problems += _differences("inline numbers", set(found_inline), set(listed_inline))
    problems += [
        f"inline numbers of {function} in {path} are {list(found_inline[(path, function)])}, "
        f"the page lists {list(values)}"
        for (path, function), values in sorted(listed_inline.items())
        if (path, function) in found_inline and found_inline[(path, function)] != values
    ]

    listed_data = {(row["file"], row["key"]) for row in SPEC["data"]}
    problems += _differences("numbers in data files", set(census.data()), listed_data)
    listed_files = {row["path"] for row in SPEC["file"]}
    problems += _differences("shipped files", census.files(), listed_files)

    if problems:
        raise SystemExit(
            "the numbers in the code and the shipped files differ from the numbers page: "
            + "; ".join(problems),
        )


def _keys() -> list[str]:
    keyed: dict[tuple[str, str], set[str]] = {}

    for row in SPEC["number"]:
        if "key" in row:
            keyed.setdefault((row["module"], row["constant"]), set()).add(row["key"])

    return [
        f"keys of {name} in {module} are {sorted(constant(module, name))}, the page lists {sorted(keys)}"
        for (module, name), keys in sorted(keyed.items())
        if set(constant(module, name)) != keys
    ]


def _differences(kind: str, found: set[Any], listed: set[Any]) -> list[str]:
    problems = []

    if found - listed:
        problems.append(f"unlisted {kind} {sorted(found - listed)}")

    if listed - found:
        problems.append(f"listed {kind} gone {sorted(listed - found)}")

    return problems
