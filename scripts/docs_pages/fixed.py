"""The fixed numbers in the code: what each is, how it was set and where it lives."""

from __future__ import annotations

import ast
import tomllib
from importlib import import_module, resources
from pathlib import Path
from typing import Any

import shtum
from .tables import number, table


SET = {
    "hand": "set by hand",
    "sweep": "chosen from the adjudication sweep and typed in",
    "file": "hand-kept file",
}
SPEC = tomllib.loads(Path(__file__).with_name("fixed.toml").read_text(encoding="utf-8"))
ROOT = Path(shtum.__file__).parent


def constant(module: str, name: str) -> Any:
    """Return the constant `name` of `module`."""

    return getattr(import_module(module), name)


def fixed() -> str:
    """Return each named number setting a score, threshold, share, length or reach, with its role.

    Raises `SystemExit` when the package's named numbers and this page's tables differ.
    """

    _complete()
    rows = []

    for row in SPEC["number"]:
        held = constant(row["module"], row["constant"])
        value = held[row["key"]] if "key" in row else held
        where = _where(row["module"], row["constant"])
        rows.append((row["label"], f"`{number(value)}`", SET[row["set"]], where, row["meaning"]))

    rows.extend((_confidence(), _codes()))

    return table(["Number", "Value", "How it was set", "Where", "What it does"], rows)


def bounds() -> str:
    """Return every other named number: what it bounds, presents or restates, with its value."""

    rows = []

    for row in SPEC["bound"]:
        held = constant(row["module"], row["constant"])

        if isinstance(held, range):
            value = f"{held.start} to {held.stop - 1}"
        elif isinstance(held, dict | tuple | list | set | frozenset):
            value = f"{len(held)} entries"
        else:
            value = number(held)

        rows.append((_where(row["module"], row["constant"]), f"`{value}`", row["meaning"]))

    return table(["Constant", "Value", "What it is"], rows)


def _where(module: str, name: str) -> str:
    place = Path(import_module(module).__file__ or "").relative_to(ROOT)

    return f"`{name}` in `{place}`"


def _complete() -> None:
    listed = {_where(row["module"], row["constant"]) for row in SPEC["number"] + SPEC["bound"]}
    found = {f"`{name}` in `{path.relative_to(ROOT)}`" for path, name in _named_numbers()}

    if found != listed:
        message = (
            "named numbers in the code and on the numbers page differ: "
            f"unlisted {sorted(found - listed)}, gone {sorted(listed - found)}"
        )

        raise SystemExit(message)


def _named_numbers() -> list[tuple[Path, str]]:
    found = []

    for path in sorted(ROOT.rglob("*.py")):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            pairs: list[tuple[ast.expr, ast.expr]] = []

            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple):
                        pairs += zip(target.elts, node.value.elts, strict=True)
                    else:
                        pairs.append((target, node.value))
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                pairs.append((node.target, node.value))

            found += [
                (path, target.id)
                for target, value in pairs
                if isinstance(target, ast.Name) and target.id.isupper() and _numeric(value)
            ]

    return found


def _numeric(node: ast.expr) -> bool:
    if isinstance(node, ast.BinOp):
        return _numeric(node.left) and _numeric(node.right)

    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id == "range":
            return True

        return node.func.id in {"frozenset", "tuple", "set"} and all(map(_numeric, node.args))

    if isinstance(node, ast.Tuple | ast.List | ast.Set):
        return bool(node.elts) and all(
            _numeric(e.value if isinstance(e, ast.Starred) else e) for e in node.elts
        )

    if isinstance(node, ast.Dict):
        return bool(node.values) and all(_numeric(v) for v in node.values)

    try:
        value = ast.literal_eval(node)
    except ValueError:
        return False

    return _number_value(value)


def _number_value(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _confidence() -> tuple[str, str, str, str, str]:
    spec = tomllib.loads(
        resources.files("shtum.extras").joinpath("ner.toml").read_text(encoding="utf-8"),
    )

    return (
        "NER confidence floor",
        f"`{number(spec['model']['threshold'])}`",
        SET["hand"],
        "`[model] threshold` in `extras/ner.toml`",
        "A model finding scores the model's confidence and is reported only at or above this.",
    )


def _codes() -> tuple[str, str, str, str, str]:
    spec = tomllib.loads(
        resources.files("shtum.classify").joinpath("kinds.toml").read_text(encoding="utf-8"),
    )

    return (
        "Coded categories",
        f"`{number(spec['categories']['codes'])}`",
        SET["file"],
        "`[categories] codes` in `classify/kinds.toml`",
        "A boolean field, or an integer field of at most this many distinct values, may hold a category its name names.",
    )
