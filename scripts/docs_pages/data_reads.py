"""Which module reads each packaged data file, and the refusal of every other way to read one."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple


READS = {"read_text", "read_bytes", "names"}
LOCATING_MODULES = {
    "pkgutil",
    "pkg_resources",
    "importlib_resources",
    "importlib_metadata",
    "inspect",
    "zipimport",
    "site",
    "sysconfig",
    "traceback",
    "builtins",
    "runpy",
    "pyclbr",
    "pydoc",
    "modulefinder",
}
LOCATING_ATTRIBUTES = {
    "__file__",
    "__path__",
    "__spec__",
    "__loader__",
    "__cached__",
    "__builtins__",
    "co_filename",
    "_getframe",
    "tb_frame",
    "gi_frame",
    "cr_frame",
    "ag_frame",
    "f_back",
    "f_code",
    "f_globals",
    "f_locals",
    "__globals__",
    "findCaller",
}
RUNNING_BUILTINS = {"eval", "exec", "compile", "__import__"}
SYS_ATTRIBUTES = {
    "path",
    "meta_path",
    "path_hooks",
    "path_importer_cache",
    "prefix",
    "base_prefix",
    "exec_prefix",
    "base_exec_prefix",
    "_getframe",
    "_current_frames",
}
_MODULE_RE = re.compile(r"[A-Za-z_]\w*(\.\w+)*")


class Source(NamedTuple):
    """A module of the package: how the table names it, where it is, its syntax and its package."""

    shown: str
    path: Path
    tree: ast.Module
    own: tuple[str, ...]


def readers(files: list[str], sources: Iterable[Source]) -> dict[str, set[str]]:
    """Return the modules reading each of `files`, found from their calls of `_data`.

    Raises `SystemExit`, naming the file and line, for any other way to reach package data, a read
    that names no data file or folder, and a data file named outside a read.
    """

    found: dict[str, set[str]] = {name: set() for name in files}
    named = {*files, *(Path(name).name for name in files)}

    for source in sources:
        if source.shown == "_data.py":
            continue

        parents = {
            child: node for node in ast.walk(source.tree) for child in ast.iter_child_nodes(node)
        }
        inside_reads: set[int] = set()

        for node in ast.walk(source.tree):
            where = f"{source.path}:{getattr(node, 'lineno', 0)}"

            if id(node) in inside_reads:
                continue

            if read := _read(node, where):
                kind, template, spelled = read
                inside_reads.update(map(id, spelled))

                for name in _held(kind, template, files, where):
                    found[name].add(source.shown)
            else:
                _refuse(node, where, source.own, parents, named)

    return found


def _read(node: ast.AST, where: str) -> tuple[str, str, tuple[ast.AST, ...]] | None:
    if not (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "_data"
    ):
        return None

    template = node.args[0] if node.args else None

    if (
        node.func.attr in READS
        and isinstance(template, ast.Constant)
        and isinstance(template.value, str)
        and not node.keywords
        and not any(isinstance(field, ast.Starred) for field in node.args)
        and not {"{", "}"} & set(template.value.replace("{}", ""))
        and template.value.count("{}") == len(node.args) - 1
    ):
        return node.func.attr, template.value, (node, node.func, node.func.value, template)

    raise SystemExit(
        f"{where}: _data takes read_text, read_bytes or names with a literal path, then one field "
        f"for each {{}} in it",
    )


def _held(kind: str, template: str, files: list[str], where: str) -> list[str]:
    pattern = "[^/]+".join(re.escape(piece) for piece in template.split("{}"))

    if kind == "names":
        held = [name for name in files if re.fullmatch(pattern, name.rpartition("/")[0])]
    else:
        held = [name for name in files if re.fullmatch(pattern, name)]

    if not held:
        raise SystemExit(
            f"{where}: _data.{kind} reads {template or 'the package folder'}, which is no data "
            f"{'folder' if kind == 'names' else 'file'}",
        )

    return held


def _refuse(
    node: ast.AST,
    where: str,
    own: tuple[str, ...],
    parents: dict[ast.AST, ast.AST],
    named: set[str],
) -> None:
    if isinstance(node, ast.Import):
        for alias in node.names:
            _refuse_import(alias.name, alias.asname, where)
    elif isinstance(node, ast.ImportFrom):
        _refuse_import_from(node, where, own)
    elif isinstance(node, ast.Name):
        _refuse_name(node, where, parents)
    elif isinstance(node, ast.Attribute):
        if node.attr in LOCATING_ATTRIBUTES or node.attr == "_data":
            raise SystemExit(f"{where}: .{node.attr} reaches package files; read through _data")
    elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        if node.name in {"_data", *LOCATING_ATTRIBUTES}:
            raise SystemExit(f"{where}: a definition named {node.name}")
    elif isinstance(node, ast.arg):
        if node.arg in {"_data", *LOCATING_ATTRIBUTES}:
            raise SystemExit(f"{where}: a parameter named {node.arg}")
    elif isinstance(node, ast.ExceptHandler | ast.MatchAs | ast.MatchStar):
        if node.name == "_data":
            raise SystemExit(f"{where}: a value bound to the name _data")
    elif isinstance(node, ast.Constant) and isinstance(node.value, str):
        _refuse_text(node.value, where, named)


def _refuse_import(module: str, alias: str | None, where: str) -> None:
    top = module.split(".", maxsplit=1)[0]

    if top in LOCATING_MODULES or (top == "importlib" and module != "importlib"):
        raise SystemExit(f"{where}: imports {module}; read data through _data")

    if top in {"importlib", "sys"} and alias:
        raise SystemExit(f"{where}: {top} imported under another name")

    if alias == "_data":
        raise SystemExit(f"{where}: {module} imported as _data")

    if module.rsplit(".", maxsplit=1)[-1] == "_data":
        raise SystemExit(f"{where}: import _data as `from <package> import _data`")


def _refuse_import_from(node: ast.ImportFrom, where: str, own: tuple[str, ...]) -> None:
    module = node.module or ""
    top = module.split(".")[0]
    names = {alias.name for alias in node.names}
    base = tuple(module.split(".")) if module else ()

    if node.level:
        base = (*own[: len(own) - node.level + 1], *base)

    if top in LOCATING_MODULES or (
        top == "importlib" and (module != "importlib" or names - {"import_module"})
    ):
        raise SystemExit(f"{where}: imports from {module}; read data through _data")

    if module == "sys" and names & SYS_ATTRIBUTES:
        raise SystemExit(f"{where}: imports {sorted(names & SYS_ATTRIBUTES)} from sys")

    if "_data" in base or any(
        alias.asname == "_data" or (alias.name == "_data" and (alias.asname or base != own[:1]))
        for alias in node.names
    ):
        raise SystemExit(f"{where}: import _data as `from <package> import _data`")


def _refuse_name(node: ast.Name, where: str, parents: dict[ast.AST, ast.AST]) -> None:
    parent = parents.get(node)
    attribute = parent.attr if isinstance(parent, ast.Attribute) and parent.value is node else None

    if node.id in LOCATING_ATTRIBUTES | RUNNING_BUILTINS:
        raise SystemExit(f"{where}: {node.id} reaches package files or runs text as code")

    if node.id == "_data":
        raise SystemExit(f"{where}: _data is used only to call read_text, read_bytes or names")

    if (node.id == "importlib" and attribute != "import_module") or (
        node.id == "sys" and (attribute is None or attribute in SYS_ATTRIBUTES)
    ):
        raise SystemExit(
            f"{where}: {node.id} used as {node.id}.{attribute}"
            if attribute
            else f"{where}: {node.id} used other than as {node.id}.<name>",
        )


def _refuse_text(text: str, where: str, named: set[str]) -> None:
    top = text.split(".", maxsplit=1)[0]

    if text in LOCATING_ATTRIBUTES or (
        _MODULE_RE.fullmatch(text)
        and (
            top in LOCATING_MODULES | {"importlib", "sys"}
            or text.rsplit(".", maxsplit=1)[-1] == "_data"
        )
    ):
        raise SystemExit(f"{where}: names {text!r}, a way to reach package files")

    if text in named or (" " not in text and text.rpartition("/")[2] in named):
        raise SystemExit(f"{where}: names data file {text} without reading it through _data")
