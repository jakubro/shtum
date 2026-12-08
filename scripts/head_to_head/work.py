"""Run work in chunks across worker processes, keeping each result keyed by its inputs."""

from __future__ import annotations

import hashlib
import os
import pickle
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from functools import cache
from pathlib import Path
from typing import Any

from .pins import PINS


REPO_ROOT = Path(__file__).resolve().parents[2]
COMPARE = REPO_ROOT / "scripts" / "compare.py"


# The NER extra and Presidio take hours on one process; each worker runs a few threads of its own
THREADS = int(os.environ.get("SHTUM_COMPARE_THREADS", "4"))
_RETRIES = 5
# glibc otherwise keeps a freed tensor's memory, so a worker would stay at its largest batch's size
_RELEASING = {"MALLOC_MMAP_THRESHOLD_": "1048576", "MALLOC_TRIM_THRESHOLD_": "1048576"}
# Chunks never depend on the worker count, so work saved under one count resumes under another
_CHUNK = 100
# Saved results are keyed by these inputs, not this script: raise MEASURED when an edit changes them
MEASURED = 1
_INPUTS = (
    REPO_ROOT / "src" / "shtum",
    *sorted((REPO_ROOT / "tests" / "eval").glob("_*.py")),
    REPO_ROOT / "scripts" / "fetch_dataset.py",
    REPO_ROOT / "scripts" / "datasets",
)
WORKERS = int(os.environ.get("SHTUM_COMPARE_WORKERS", "0")) or max(
    1,
    (os.cpu_count() or 4) // THREADS,
)


def parallel(
    work: Callable[[list[Any]], list[Any]],
    items: Sequence[Any],
    characters: int | None = None,
) -> list[Any]:
    """Return `work` applied to every item, in chunks that worker processes run, keep and retry."""

    chunks = [list(items[start : start + _CHUNK]) for start in range(0, len(items), _CHUNK)]

    if characters is not None:
        chunks = [part for chunk in chunks for part in _bounded(chunk, characters)]

    name = getattr(work, "__name__", "work")
    paths = [_saved_path(name, chunk) for chunk in chunks]
    # A text worker's peak follows its longest window, so text workers are fewer
    workers = WORKERS if characters is None else max(1, WORKERS // 2)

    for _ in range(_RETRIES):
        if todo := [(p, chunk) for p, chunk in zip(paths, chunks, strict=True) if not p.is_file()]:
            _work_on(name, todo, workers)

    if missing := sum(1 for path in paths if not path.is_file()):
        message = f"{name}: {missing} chunks failed {_RETRIES} times; run again to retry them"

        raise SystemExit(message)

    return [result for path in paths for result in pickle.loads(path.read_bytes())]


def saved(name: str, inputs: object, compute: Callable[[], Any]) -> Any:
    """Return the result kept for `name` and `inputs`, made and kept first when there is none."""

    path = _saved_path(name, inputs)

    if not path.is_file():
        _keep(path, compute())

    return pickle.loads(path.read_bytes())


def run_job(
    functions: Mapping[str, Callable[[list[Any]], list[Any]]],
    name: str,
    job: Path,
) -> None:
    """Run each chunk of the job file `job` through the function `name`, keeping its result."""

    _started()

    for path, chunk in pickle.loads(job.read_bytes()):
        if not Path(path).is_file():
            _keep(Path(path), functions[name](chunk))


def _work_on(name: str, todo: list[tuple[Path, list[Any]]], workers: int) -> None:
    jobs = []

    for index in range(min(workers, len(todo))):
        job = _saved_root() / "jobs" / f"{name}-{os.getpid()}-{index}"
        _keep(job, [(str(path), chunk) for path, chunk in todo[index::workers]])
        command = [sys.executable, str(COMPARE), "work", name, str(job)]
        jobs.append((job, subprocess.Popen(command, env={**os.environ, **_RELEASING})))

    for job, process in jobs:
        process.wait()
        job.unlink()


def _bounded(texts: list[str], characters: int) -> list[list[str]]:
    parts: list[list[str]] = [[]]

    for text in texts:
        if parts[-1] and sum(map(len, parts[-1])) + len(text) > characters:
            parts.append([])

        parts[-1].append(text)

    return parts


def _saved_path(name: str, inputs: object) -> Path:
    key = hashlib.sha256(_environment().encode() + repr(inputs).encode()).hexdigest()[:32]

    return _saved_root() / name / key


def _keep(path: Path, result: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    written = path.with_suffix(".partial")
    written.write_bytes(pickle.dumps(result))
    written.replace(path)


@cache
def _environment() -> str:
    digest = hashlib.sha256(f"{MEASURED}".encode() + PINS.read_bytes())
    files = (path for root in _INPUTS for path in ([root] if root.is_file() else root.rglob("*")))

    for path in sorted(p for p in files if p.is_file() and "__pycache__" not in p.parts):
        digest.update(str(path.relative_to(REPO_ROOT)).encode() + path.read_bytes())

    return digest.hexdigest()


@cache
def _saved_root() -> Path:
    from tests.eval._harness import fetch_script

    if explicit := os.environ.get("SHTUM_COMPARE"):
        return Path(explicit)

    return fetch_script().cache_root().parent / "compare"


def _started() -> None:
    os.environ["OMP_NUM_THREADS"] = str(THREADS)

    import torch

    sys.path.insert(0, str(REPO_ROOT))
    torch.set_num_threads(THREADS)
