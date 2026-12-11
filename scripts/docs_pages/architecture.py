"""The architecture page as tables: layers, modules, libraries, data files, scripts."""

from __future__ import annotations

import ast
import fnmatch
import re
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

from .tables import table


REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE = REPO_ROOT / "src" / "shtum"
SCRIPTS = REPO_ROOT / "scripts"
UNREAD = {
    "LICENSE": "The licence of the data beside it; no module reads it",
    "source.toml": "Where the data beside it came from, pinned; no module reads it",
    "py.typed": "The marker that the package ships type hints; no module reads it",
}
CONTEXTS = ("module", "function", "types")
_OTHER_READERS = {"pkgutil", "pkg_resources", "importlib_resources"}
CODE_SPAN_RE = re.compile(r"(`[^`]*`)")


def layers(pyproject: Path = REPO_ROOT / "pyproject.toml", package: Path = PACKAGE) -> str:
    """Return the layers contract of `pyproject`, highest layer first, as a numbered list.

    Raises `SystemExit` unless the contract is the only layers contract and names every top-level
    module and package of `package`.
    """

    contracts = tomllib.loads(pyproject.read_text(encoding="utf-8"))["tool"]["importlinter"][
        "contracts"
    ]
    stacks = [contract["layers"] for contract in contracts if contract["type"] == "layers"]

    if len(stacks) != 1:
        raise SystemExit(f"{pyproject} declares {len(stacks)} layers contracts, not one")

    ordered = [[name.strip() for name in layer.split("|")] for layer in stacks[0]]
    listed = {name for layer in ordered for name in layer}
    present = {
        path.name.removesuffix(".py")
        for path in package.iterdir()
        if (path.is_dir() and (path / "__init__.py").is_file())
        or (path.suffix == ".py" and path.name != "__init__.py")
    }

    if listed != present:
        raise SystemExit(
            f"the layers contract and the top-level modules differ: "
            f"unlayered {sorted(present - listed)}, gone {sorted(listed - present)}",
        )

    return "\n".join(f"{number}. {_named(layer)}" for number, layer in enumerate(ordered, 1))


def modules(package: Path = PACKAGE) -> str:
    """Return each module of `package` with its docstring's first line and importers if internal.

    Raises `SystemExit` for a module whose docstring's first line is not a sentence.
    """

    found = _modules(package)
    importers: dict[tuple[str, ...], set[str]] = {}

    for dotted, path in found.items():
        for node, _ in _imports(_parse(path)):
            for name in _imported(node, _own_package(dotted, path)):
                if name in found and name != dotted:
                    importers.setdefault(name, set()).add(_shown(package, path))

    rows = []

    for dotted, path in sorted(found.items(), key=lambda item: _shown(package, item[1])):
        internal = any(
            part.startswith("_") and not part.startswith("__")
            for part in path.relative_to(package).with_suffix("").parts
        )
        who = ", ".join(f"`{name}`" for name in sorted(importers.get(dotted, ()))) or "none"
        rows.append((f"`{_shown(package, path)}`", _summary(path), who if internal else ""))

    return table(["Module", "Holds", "Imported by, when internal"], rows)


def libraries(package: Path = PACKAGE) -> str:
    """Return each third-party library `package` imports, by the modules importing it and where."""

    used: dict[str, dict[str, set[str]]] = {}

    for path in _sources(package):
        for node, context in _imports(_parse(path)):
            if isinstance(node, ast.ImportFrom):
                names = [] if node.level else [node.module or ""]
            else:
                names = [alias.name for alias in node.names]

            for top in {name.split(".")[0] for name in names}:
                if top not in sys.stdlib_module_names and top != package.name:
                    used.setdefault(top, {}).setdefault(context, set()).add(_shown(package, path))

    rows = [
        (
            f"`{top}`",
            *(
                ", ".join(f"`{name}`" for name in sorted(held.get(context, ())))
                for context in CONTEXTS
            ),
        )
        for top, held in sorted(used.items())
    ]

    return table(
        [
            "Library",
            "Imported at module level by",
            "Imported inside a function by",
            "Imported for type checking by",
        ],
        rows,
    )


def data_files(package: Path = PACKAGE) -> str:
    """Return each data file of `package` with the modules that read it.

    Raises `SystemExit` for a read it cannot place on a data file or a package folder, a package
    folder put to any use but `joinpath`, `iterdir` or a name, a data-reading call other than
    `importlib.resources.files`, a path built from `__file__`, a module naming a data file it does
    not read through `files`, and a data file nothing reads that `UNREAD` does not excuse.
    """

    files = sorted(
        path.relative_to(package).as_posix()
        for path in package.rglob("*")
        if path.is_file() and path.suffix not in {".py", ".pyc"} and "__pycache__" not in path.parts
    )
    readers = _readers(package, files)
    rows = []

    for name in files:
        held = ", ".join(f"`{reader}`" for reader in sorted(readers[name]))

        if not held:
            if Path(name).name not in UNREAD:
                raise SystemExit(f"no module reads data file {name}")

            held = UNREAD[Path(name).name]

        rows.append((f"`{name}`", held))

    return table(["File", "Read by"], rows)


def scripts(root: Path = SCRIPTS) -> str:
    """Return each entry script of `root` with its docstring's first line and helper packages."""

    helpers = {path.name for path in root.iterdir() if (path / "__init__.py").is_file()}
    rows = []

    for path in sorted(root.glob("*.py")):
        used = set()

        for node, _ in _imports(_parse(path)):
            for name in _imported(node, ()):
                if len(name) > 1 and name[0] == root.name and name[1] in helpers:
                    used.add(name[1])

        rows.append(
            (f"`{path.name}`", _summary(path), ", ".join(f"`{name}/`" for name in sorted(used))),
        )

    return table(["Script", "Does", "Helper packages"], rows)


class _Scope(NamedTuple):
    package: Path
    dotted: tuple[str, ...]
    initial: bool
    assigned: dict[str, list[ast.expr]]
    where: str


def _modules(package: Path) -> dict[tuple[str, ...], Path]:
    return {_dotted(package, path): path for path in _sources(package)}


def _sources(package: Path) -> list[Path]:
    return sorted(path for path in package.rglob("*.py") if "__pycache__" not in path.parts)


def _dotted(package: Path, path: Path) -> tuple[str, ...]:
    parts = (package.name, *path.relative_to(package).with_suffix("").parts)

    return parts[:-1] if parts[-1] == "__init__" else parts


def _shown(package: Path, path: Path) -> str:
    shown = path.relative_to(package).as_posix()

    return shown.removesuffix("__init__.py") if shown.endswith("/__init__.py") else shown


def _own_package(dotted: tuple[str, ...], path: Path) -> tuple[str, ...]:
    return dotted if path.name == "__init__.py" else dotted[:-1]


def _parse(path: Path) -> ast.Module:
    return ast.parse(path.read_text(encoding="utf-8"))


def _summary(path: Path) -> str:
    docstring = ast.get_docstring(_parse(path)) or ""
    line = docstring.splitlines()[0] if docstring else ""

    if not line.endswith("."):
        raise SystemExit(
            f"{path}: the docstring's first line is not a sentence ending in a full stop",
        )

    return _prose(line)


def _prose(text: str) -> str:
    parts = CODE_SPAN_RE.split(text)
    spaced = "".join(
        part if index % 2 else part.replace(" - ", " — ") for index, part in enumerate(parts)
    )

    return spaced.replace("|", "\\|")


def _named(names: list[str]) -> str:
    spans = [f"`{name}`" for name in names]

    return spans[0] if len(spans) == 1 else f"{', '.join(spans[:-1])} and {spans[-1]}"


def _imports(
    node: ast.AST,
    context: str = "module",
) -> Iterator[tuple[ast.Import | ast.ImportFrom, str]]:
    if isinstance(node, ast.Import | ast.ImportFrom):
        yield node, context

        return

    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        context = "function"

    if isinstance(node, ast.If) and _type_checking(node.test):
        for child in node.body:
            yield from _imports(child, "types")

        for child in node.orelse:
            yield from _imports(child, context)

        return

    for child in ast.iter_child_nodes(node):
        yield from _imports(child, context)


def _type_checking(test: ast.expr) -> bool:
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
    )


def _imported(node: ast.Import | ast.ImportFrom, own: tuple[str, ...]) -> list[tuple[str, ...]]:
    if isinstance(node, ast.Import):
        return [tuple(alias.name.split(".")) for alias in node.names]

    base = tuple(node.module.split(".")) if node.module else ()

    if node.level:
        base = (*own[: len(own) - node.level + 1], *base)

    return [base, *((*base, alias.name) for alias in node.names)]


def _readers(package: Path, files: list[str]) -> dict[str, set[str]]:
    readers: dict[str, set[str]] = {name: set() for name in files}
    basenames = {Path(name).name for name in files}
    folders = {
        "/".join(name.split("/")[:end]) for name in files for end in range(name.count("/") + 1)
    }

    for path in _sources(package):
        tree = _parse(path)
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
        assigned: dict[str, list[ast.expr]] = {}

        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        assigned.setdefault(target.id, []).append(node.value)
            elif (
                isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value
            ):
                assigned.setdefault(node.target.id, []).append(node.value)

        read: set[str] = set()

        for node in ast.walk(tree):
            where = f"{path}:{getattr(node, 'lineno', 0)}"
            _refuse_other_reads(node, where)
            scope = _Scope(
                package,
                _dotted(package, path),
                path.name == "__init__.py",
                assigned,
                where,
            )
            place = _place(node, scope, ())

            if place is None:
                continue

            pattern = "/".join(place)
            use = _use(node, parents)

            if matched := fnmatch.filter(files, pattern):
                pass
            elif not any(fnmatch.fnmatchcase(folder, pattern) for folder in folders):
                raise SystemExit(
                    f"{where}: reads {pattern or '.'}, which is no data file or folder",
                )
            elif use == "iterdir":
                depth = pattern.count("/") + 1 if pattern else 0
                matched = [
                    name
                    for name in fnmatch.filter(files, f"{pattern}/*" if pattern else "*")
                    if name.count("/") == depth
                ]
            elif use not in {"joinpath", "bound"}:
                raise SystemExit(
                    f"{where}: the package folder {pattern or '.'} is put to a use the data-file "
                    "table cannot follow; read a file through files(...).joinpath(...)",
                )

            for name in matched:
                readers[name].add(_shown(package, path))
                read.add(Path(name).name)

        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and node.value in basenames
                and node.value not in read
            ):
                raise SystemExit(
                    f"{path}:{node.lineno}: names data file {node.value} "
                    "without reading it through importlib.resources",
                )

    return readers


def _refuse_other_reads(node: ast.AST, where: str) -> None:
    if isinstance(node, ast.Name) and node.id == "__file__":
        raise SystemExit(f"{where}: a path built from __file__; read data through files()")

    if isinstance(node, ast.Import | ast.ImportFrom):
        modules = [alias.name for alias in node.names] if isinstance(node, ast.Import) else []
        module = node.module if isinstance(node, ast.ImportFrom) else None
        names = {alias.name for alias in node.names} if module else set()

        renamed = any(
            alias.asname
            and (
                alias.name == "importlib.resources"
                or (module, alias.name) == ("importlib", "resources")
            )
            for alias in node.names
        )

        if (
            renamed
            or any(name.split(".")[0] in _OTHER_READERS for name in [*modules, module or ""])
            or (module == "importlib.resources" and names - {"files"})
        ):
            raise SystemExit(f"{where}: reads data other than through importlib.resources.files")

    if (
        isinstance(node, ast.Attribute)
        and _is_resources(node.value)
        and node.attr not in {"files", "abc"}
    ):
        raise SystemExit(f"{where}: resources.{node.attr}; read data through files()")


def _use(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str:
    parent = parents.get(node)

    if isinstance(parent, ast.Attribute):
        call = parents.get(parent)

        return parent.attr if isinstance(call, ast.Call) and call.func is parent else "other"

    if (
        isinstance(parent, ast.Assign)
        and parent.value is node
        and all(isinstance(target, ast.Name) for target in parent.targets)
    ) or (isinstance(parent, ast.AnnAssign) and parent.value is node):
        return "bound"

    return "other"


def _is_files(func: ast.expr) -> bool:
    return (isinstance(func, ast.Name) and func.id == "files") or (
        isinstance(func, ast.Attribute) and func.attr == "files" and _is_resources(func.value)
    )


def _is_resources(node: ast.expr) -> bool:
    return (isinstance(node, ast.Name) and node.id == "resources") or (
        isinstance(node, ast.Attribute) and node.attr == "resources"
    )


def _place(node: ast.AST, scope: _Scope, seen: tuple[str, ...]) -> tuple[str, ...] | None:
    if isinstance(node, ast.Call) and _is_files(node.func):
        return _anchor(node, scope)

    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "joinpath"
    ):
        base = _place(node.func.value, scope, seen)

        return None if base is None else (*base, *(_part(arg, scope) for arg in node.args))

    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in seen:
        places = {
            place
            for value in scope.assigned.get(node.id, [])
            if (place := _place(value, scope, (*seen, node.id))) is not None
        }

        if len(places) > 1:
            raise SystemExit(
                f"{scope.where}: {node.id} names more than one place: {sorted(places)}",
            )

        return next(iter(places), None)

    return None


def _anchor(node: ast.Call, scope: _Scope) -> tuple[str, ...]:
    argument = node.args[0]

    if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
        named = tuple(argument.value.split("."))
    elif isinstance(argument, ast.Name) and argument.id == "__name__" and scope.initial:
        named = scope.dotted
    else:
        raise SystemExit(
            f"{scope.where}: files() takes a package named by a literal, or __name__ in an __init__.py",
        )

    if named[0] != scope.package.name:
        raise SystemExit(f"{scope.where}: files() names {'.'.join(named)}, outside the package")

    return named[1:]


def _part(argument: ast.expr, scope: _Scope) -> str:
    if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
        return argument.value

    if isinstance(argument, ast.JoinedStr):
        return "".join(
            "*" if isinstance(piece, ast.FormattedValue) else str(getattr(piece, "value", ""))
            for piece in argument.values
        )

    raise SystemExit(f"{scope.where}: joinpath takes a literal or an f-string")
