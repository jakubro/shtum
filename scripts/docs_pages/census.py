"""Every number the package and its fit scripts write, found in the code and the data files."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

import shtum


ROOT = Path(shtum.__file__).parent
SCRIPTS = Path(__file__).resolve().parents[1]
FITTED = {"classify/weights.toml", "classify/calibration.toml"}
UNCOUNTED = {0, 1, -1}
BLOCKS = ast.If | ast.Try | ast.TryStar | ast.With | ast.For | ast.While


def constants(root: Path = ROOT) -> set[tuple[str, str]]:
    """Return each module-level upper-case constant written with a number, by place.

    A place is the module's path under the package and the constant's name. An assignment inside a
    module-level `if`, `try`, `with`, `match` or loop counts as the module's own. A 0 or 1 used as
    an index, as in `parents[1]`, does not count.
    """

    found = set()

    for path, tree in _modules(root):
        for node in _statements(tree.body):
            value = _assigned(node)

            if value is not None and _has_number(value):
                found |= {(_relative(path, root), name) for name in _names(node)}

    return found


def inline(root: Path = ROOT) -> dict[tuple[str, str], tuple[float, ...]]:
    """Return the numbers written inside code but outside a named constant, by place.

    The key is the module's path under the package and the qualified name of the innermost function
    or class holding them, `<module>` for a module's own statements and for what a function or class
    writes outside its body, such as an annotation, a default or a decorator; the value holds each
    number as often as it is written. 0, 1 and -1 are not counted. An assignment binding any name
    that is not an upper-case constant, as in `LOW, high = 3, 4`, counts here as well as in
    `constants`, and so does a constant's annotation.
    """

    found: dict[tuple[str, str], list[float]] = {}

    for path, tree in _modules(root):
        _collect(tree, _relative(path, root), "<module>", found)

    return {place: tuple(sorted(values)) for place, values in found.items()}


def files(root: Path = ROOT) -> set[str]:
    """Return the path under the package of each shipped file that is neither Python nor TOML."""

    return {
        _relative(path, root)
        for path in root.rglob("*")
        if path.is_file()
        and path.suffix not in {".py", ".pyc", ".toml"}
        and "__pycache__" not in path.parts
    }


def data(root: Path = ROOT) -> dict[tuple[str, str], list[float]]:
    """Return the numbers in the shipped TOML files other than the fitted ones, by place.

    The key is the file's path under the package and the key path of the number, `[]` standing for
    an array's elements.
    """

    found: dict[tuple[str, str], list[float]] = {}

    for path in sorted(root.rglob("*.toml")):
        if _relative(path, root) not in FITTED:
            _leaves(
                tomllib.loads(path.read_text(encoding="utf-8")),
                "",
                _relative(path, root),
                found,
            )

    return found


def script_constants(*names: str, scripts: Path = SCRIPTS) -> set[tuple[str, str]]:
    """Return the script and name of each upper-case constant written with a number in `scripts`."""

    found = set()

    for name in names:
        tree = ast.parse((scripts / f"{name}.py").read_text(encoding="utf-8"))

        for node in _statements(tree.body):
            value = _assigned(node)

            if value is not None and _has_number(value):
                found |= {(name, constant) for constant in _names(node)}

    return found


def where(path: str, name: str) -> str:
    """Return the page's way of naming the constant `name` of the module at `path`."""

    return f"`{name}` in `{path}`"


def _modules(root: Path) -> list[tuple[Path, ast.Module]]:
    return [
        (path, ast.parse(path.read_text(encoding="utf-8"))) for path in sorted(root.rglob("*.py"))
    ]


def _statements(body: list[ast.stmt]) -> list[ast.stmt]:
    found = []

    for node in body:
        found.append(node)

        if isinstance(node, BLOCKS):
            for block in ("body", "orelse", "finalbody"):
                found += _statements(getattr(node, block, []))

            for handler in getattr(node, "handlers", []):
                found += _statements(handler.body)

        if isinstance(node, ast.Match):
            for case in node.cases:
                found += _statements(case.body)

    return found


def _relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _assigned(node: ast.stmt) -> ast.expr | None:
    if isinstance(node, ast.Assign):
        return node.value

    if isinstance(node, ast.AnnAssign):
        return node.value

    return None


def _names(node: ast.stmt) -> list[str]:
    return [e.id for e in _targets(node) if isinstance(e, ast.Name) and e.id.isupper()]


def _targets(node: ast.stmt) -> list[ast.expr]:
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, ast.AnnAssign):
        targets = [node.target]
    else:
        return []

    return [
        element
        for target in targets
        for element in (target.elts if isinstance(target, ast.Tuple) else [target])
    ]


def _binds_only_constants(node: ast.stmt) -> bool:
    return bool(_targets(node)) and len(_names(node)) == len(_targets(node))


def _has_number(node: ast.expr) -> bool:
    indexes = {
        id(child.slice)
        for child in ast.walk(node)
        if isinstance(child, ast.Subscript) and _number(child.slice) in UNCOUNTED
    }

    return any(_number(child) is not None for child in ast.walk(node) if id(child) not in indexes)


def _number(node: ast.AST) -> float | None:
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, int | float)
        and not isinstance(node.value, bool)
    ):
        return node.value

    return None


def _collect(
    node: ast.AST,
    path: str,
    owner: str,
    found: dict[tuple[str, str], list[float]],
) -> None:
    if (
        isinstance(node, ast.Assign | ast.AnnAssign)
        and owner == "<module>"
        and _binds_only_constants(node)
    ):
        if isinstance(node, ast.AnnAssign):
            _collect(node.annotation, path, owner, found)

        return

    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        value = _number(node.operand)

        if value is not None:
            _record(-value, path, owner, found)

            return

    value = _number(node)

    if value is not None:
        _record(value, path, owner, found)

    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        inner = node.name if owner == "<module>" else f"{owner}.{node.name}"
        body = {id(statement) for statement in node.body}

        for child in ast.iter_child_nodes(node):
            _collect(child, path, inner if id(child) in body else owner, found)

        return

    for child in ast.iter_child_nodes(node):
        _collect(child, path, owner, found)


def _record(value: float, path: str, owner: str, found: dict[tuple[str, str], list[float]]) -> None:
    if value not in UNCOUNTED:
        found.setdefault((path, owner), []).append(value)


def _leaves(
    node: object,
    key: str,
    path: str,
    found: dict[tuple[str, str], list[float]],
) -> None:
    if isinstance(node, dict):
        for name, held in node.items():
            _leaves(held, f"{key}.{name}" if key else name, path, found)
    elif isinstance(node, list):
        for held in node:
            _leaves(held, f"{key}[]", path, found)
    elif isinstance(node, int | float) and not isinstance(node, bool):
        found.setdefault((path, key), []).append(node)
