"""The stamp of a comparison section: its shtum counts and every file the comparison imports or reads."""

from __future__ import annotations

import ast
import hashlib
import io
import json
import re
import tokenize
from collections.abc import Iterator, Sequence
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "tests" / "eval" / "baseline.json"
# `compare.py` runs the comparison; the evaluation harness loads the fetch script by path, so nothing imports it
_STARTS = ("scripts/compare.py", "scripts/fetch_dataset.py")
_DRAWING = frozenset(
    {"scripts.head_to_head.section", "scripts.head_to_head.piimb", "scripts.progress"},
)
_VERSION_RE = re.compile(rb'^__version__ = "[^"\n]*"$', re.MULTILINE)


def stamp(sets: Sequence[str], root: Path = ROOT) -> str:
    """Return the sha256 of the baseline counts of `sets` and of the content of every file in `files`."""

    baseline = json.loads((root / BASELINE.relative_to(ROOT)).read_text(encoding="utf-8"))
    digest = hashlib.sha256(
        json.dumps({name: baseline[name] for name in sets}, sort_keys=True).encode(),
    )

    for path in files(root):
        digest.update(f"\0{path.relative_to(root).as_posix()}\0".encode())
        digest.update(hashlib.sha256(_content(path)).digest())

    return digest.hexdigest()


def files(root: Path = ROOT) -> list[Path]:
    """Return every file the comparison imports or reads to compute a figure, sorted.

    That is the import closure of `scripts/compare.py` and the fetch script, leaving out the modules that
    only draw the sections, and the data files beside each module the closure names, with the folders
    below that hold no Python. The baseline file is left out: its counts enter the stamp by set.
    """

    code, named = _closure(root)
    baseline = root / BASELINE.relative_to(ROOT)
    data = {path for path in _data(named) if path != baseline}

    return sorted(code | data)


def unversioned(path: Path) -> bytes:
    """Return the bytes of `path`, a Python file's `__version__ = "..."` line left out.

    A release bump rewrites that line, and nothing the comparison measures reads it.
    """

    data = path.read_bytes()

    return _VERSION_RE.sub(b"", data) if path.suffix == ".py" else data


def _closure(root: Path) -> tuple[set[Path], set[Path]]:
    code: set[Path] = set()
    named = {root / start for start in _STARTS}
    todo = list(named)

    while todo:
        path = todo.pop()

        if path in code:
            continue

        code.add(path)

        for name in _imports(path, root):
            parts = name.split(".")

            for end in range(1, len(parts) + 1):
                if ".".join(parts[:end]) in _DRAWING:
                    break

                if found := _module(".".join(parts[:end]), root):
                    todo.append(found)

                    if end == len(parts):
                        named.add(found)

    return code, named


def _imports(path: Path, root: Path) -> Iterator[str]:
    base = root / "src" if path.is_relative_to(root / "src") else root
    package = path.relative_to(base).parts[:-1]

    for node in ast.walk(ast.parse(path.read_bytes())):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            anchor = package[: len(package) - node.level + 1] if node.level else ()
            module = ".".join((*anchor, *filter(None, [node.module])))

            if module:
                yield module

            yield from (".".join(filter(None, [module, alias.name])) for alias in node.names)


def _module(name: str, root: Path) -> Path | None:
    top, *rest = name.split(".")
    base = {"scripts": root, "tests": root, "shtum": root / "src"}.get(top)

    if base is None:
        return None

    stem = base.joinpath(top, *rest)

    return next((c for c in (stem.with_suffix(".py"), stem / "__init__.py") if c.is_file()), None)


def _data(named: set[Path]) -> set[Path]:
    found: set[Path] = set()

    for directory in {path.parent for path in named}:
        for path in directory.iterdir():
            if path.is_file():
                found.add(path)
            elif path.name != "__pycache__" and not any(path.rglob("*.py")):
                found.update(p for p in path.rglob("*") if p.is_file())

    return {p for p in found if p.suffix != ".py" and not p.name.startswith(".")}


def _content(path: Path) -> bytes:
    if path.suffix == ".py":
        return _stripped(unversioned(path).decode("utf-8")).encode()

    return path.read_bytes()


def _stripped(source: str) -> str:
    source = source.replace("\r\n", "\n").replace("\r", "\n")
    lines = source.split("\n")
    cuts: dict[int, list[tuple[int, int | None]]] = {}
    inside: set[int] = set()

    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.JoinedStr) or (
            isinstance(node, ast.Constant) and isinstance(node.value, str | bytes)
        ):
            assert node.end_lineno is not None
            inside.update(range(node.lineno, node.end_lineno - 1))

        if (
            isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
            and node.body
            and isinstance(first := node.body[0], ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            assert first.end_lineno is not None and first.end_col_offset is not None
            begin, end = first.lineno - 1, first.end_lineno - 1

            for row in range(begin, end + 1):
                start = _column(lines[row], first.col_offset) if row == begin else 0
                stop = _column(lines[row], first.end_col_offset) if row == end else None
                cuts.setdefault(row, []).append((start, stop))

    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            cuts.setdefault(token.start[0] - 1, []).append((token.start[1], None))

    kept: list[str] = []

    for row, line in enumerate(lines):
        for start, stop in sorted(cuts.get(row, []), reverse=True):
            line = line[:start] + ("" if stop is None else line[stop:])

        if row in inside and row not in cuts:
            kept.append(line)
        elif line.strip():
            kept.append(line.rstrip() if row in cuts else line)

    return "\n".join(kept)


def _column(line: str, offset: int) -> int:
    return len(line.encode()[:offset].decode())
