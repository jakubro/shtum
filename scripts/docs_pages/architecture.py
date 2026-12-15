"""The architecture page as tables: layers, modules, libraries, data files, scripts."""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from collections.abc import Iterator
from pathlib import Path

from .data_reads import Source, readers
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

    Raises `SystemExit` for a way to read package data other than `_data`, a read naming no data
    file or folder, a module naming a data file it does not read through `_data`, and a data file
    nothing reads that `UNREAD` does not excuse.
    """

    files = sorted(
        path.relative_to(package).as_posix()
        for path in package.rglob("*")
        if path.is_file() and path.suffix not in {".py", ".pyc"} and "__pycache__" not in path.parts
    )
    held_by = readers(
        files,
        (
            Source(
                _shown(package, path),
                path,
                _parse(path),
                _own_package(_dotted(package, path), path),
            )
            for path in _sources(package)
        ),
    )
    rows = []

    for name in files:
        held = ", ".join(f"`{reader}`" for reader in sorted(held_by[name]))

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
