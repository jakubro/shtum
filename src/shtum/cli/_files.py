"""Which files a run reads: the paths named, the files under each folder, and why one gave none."""

from __future__ import annotations

import os
import stat
import subprocess
import tempfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

from ._paths import path_mode, regular_file, shown


@dataclass
class Target:
    """A path named on the command line, and how many files it reached."""

    path: Path
    folder: bool
    found: int = 0


def find_targets(paths: Sequence[Path], problems: list[str]) -> list[Target]:
    """Return the paths named that exist, appending a problem for each that does not."""

    targets = []

    for path in paths:
        try:
            mode = path_mode(path)
        except OSError as error:
            problems.append(f"{shown(path)}: {error.strerror}")
            continue

        if stat.S_ISREG(mode) or stat.S_ISDIR(mode):
            targets.append(Target(path, folder=stat.S_ISDIR(mode)))
        else:
            problems.append(f"{shown(path)}: no such file or directory")

    return targets


def find_files(targets: Sequence[Target], notes: list[str]) -> list[tuple[Path, frozenset[int]]]:
    """Return each file the targets reach with the targets reaching it; warnings go to `notes`."""

    reached: dict[tuple[int, int] | str, tuple[Path, set[int]]] = {}

    for index in sorted(range(len(targets)), key=lambda index: targets[index].folder):
        entry = targets[index]
        paths = sorted(_walk(entry.path, notes, named=True)) if entry.folder else [entry.path]
        entry.found = len(paths)

        for path in paths:
            reached.setdefault(_identity(path), (path, set()))[1].add(index)

    return [(path, frozenset(origins)) for path, origins in reached.values()]


def why_unread(entry: Target) -> str:
    """Return why a target gave no file to scan."""

    if not entry.folder:
        return "it is binary or not UTF-8"

    if not os.access(entry.path, os.R_OK | os.X_OK):
        return "it cannot be looked into"

    if entry.found:
        return "every file in it is binary or not UTF-8"

    return "it holds no file, those git ignores aside"


def _walk(directory: Path, notes: list[str], *, named: bool = False) -> Iterator[Path]:
    try:
        listed = _listed(directory, named=named)
    except (OSError, subprocess.CalledProcessError) as error:
        if _ignore_rules_lost(directory, error):
            notes.append(
                f"{shown(directory)}: git cannot list its files ({_refusal(error)}); "
                "every file is read, those its ignore rules leave out included",
            )

        yield from _every_file(directory, notes)

        return

    for name in dict.fromkeys(filter(None, listed.split(b"\0"))):
        path = directory / os.fsdecode(name)

        if regular_file(path):
            yield path
        elif _repository(path):
            yield from _walk(path, notes)


def _listed(directory: Path, *, named: bool) -> bytes:
    if not (named and _ignored(directory)):
        return _git(directory, "ls-files", "-z", "--cached", "--others", "--exclude-standard")

    # An empty repository makes the folder its own work tree: only .gitignore files inside apply.
    with tempfile.TemporaryDirectory() as empty:
        _git(Path(empty), "init", "-q", "--bare")

        return _git(
            directory,
            f"--git-dir={empty}",
            "--work-tree=.",
            "ls-files",
            "-z",
            "--others",
            "--exclude-per-directory=.gitignore",
        )


def _ignored(directory: Path) -> bool:
    try:
        checked = subprocess.run(
            [
                "git",
                "-C",
                str(directory),
                "check-ignore",
                "-q",
                "--no-index",
                "--",
                f"{directory.absolute()}/",
            ],
            capture_output=True,
            check=False,
            env={**os.environ, "LC_ALL": "C"},
        )
    except OSError:
        return False

    return checked.returncode == 0


def _git(directory: Path, *argv: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(directory), *argv],
        capture_output=True,
        check=True,
        env={**os.environ, "LC_ALL": "C"},
    ).stdout


def _every_file(directory: Path, notes: list[str]) -> Iterator[Path]:
    for root, folders, names in os.walk(directory):
        nested = [folder for folder in folders if _repository(Path(root) / folder)]
        folders[:] = [folder for folder in folders if folder != ".git" and folder not in nested]
        yield from (path for path in (Path(root) / name for name in names) if regular_file(path))

        for folder in nested:
            yield from _walk(Path(root) / folder, notes)


def _identity(path: Path) -> tuple[int, int] | str:
    try:
        found = path.stat()
    except OSError:
        return os.path.normpath(path.absolute())

    return (found.st_dev, found.st_ino)


def _repository(path: Path) -> bool:
    try:
        return not path.is_symlink() and (path / ".git").exists()
    except OSError:
        return False


def _ignore_rules_lost(directory: Path, error: OSError | subprocess.CalledProcessError) -> bool:
    if (
        isinstance(error, subprocess.CalledProcessError)
        and b"not a git repository (or any" not in error.stderr
    ):
        return True

    ceilings = {
        os.path.realpath(folder)
        for folder in os.environ.get("GIT_CEILING_DIRECTORIES", "").split(os.pathsep)
        if folder
    }

    for folder in (directory.absolute(), *directory.absolute().parents):
        if os.path.realpath(folder) in ceilings:
            return False

        if _repository(folder):
            return True

    return False


def _refusal(error: OSError | subprocess.CalledProcessError) -> str:
    if isinstance(error, OSError):
        return str(error)

    said = error.stderr.decode(errors="replace").strip()

    return said.splitlines()[0] if said else f"exit {error.returncode}"
