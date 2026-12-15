"""Run work in chunks on one pool of worker processes, keeping each result keyed by its inputs."""

from __future__ import annotations

import hashlib
import multiprocessing
import os
import pickle
import sys
import threading
from collections.abc import Callable, Generator, Sequence
from concurrent.futures import Future, ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from contextlib import contextmanager
from functools import cache, partial
from pathlib import Path
from typing import Any, TypeVar

from scripts import locked, progress
from .pins import PINS
from .stamped import unversioned


REPO_ROOT = Path(__file__).resolve().parents[2]


# The NER extra and Presidio take hours on one process; each worker runs a few threads of its own
THREADS = int(os.environ.get("SHTUM_COMPARE_THREADS", "4"))
_RETRIES = 5
# glibc otherwise keeps a freed tensor's memory, so a worker would stay at its largest batch's size
_RELEASING = {"MALLOC_MMAP_THRESHOLD_": "1048576", "MALLOC_TRIM_THRESHOLD_": "1048576"}
# Chunks never depend on the worker count, so work saved under one count resumes under another
_CHUNK = 100
# A worker is replaced after this many chunks, so the models and memory it built up are dropped
_CHUNKS_PER_WORKER = 25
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
_Result = TypeVar("_Result")


@contextmanager
def workers() -> Generator[None, None, None]:
    """Run the `parallel` and `offloaded` calls inside, from any thread, on one pool of workers."""

    if _pools:
        yield

        return

    os.environ.update(_RELEASING)
    _pools.append(_new_pool())

    try:
        yield
    finally:
        _pools.pop().shutdown(cancel_futures=True)


def parallel(
    work: Callable[[list[Any]], list[Any]],
    items: Sequence[Any],
    characters: int | None = None,
    *,
    pinned: bool = False,
) -> list[Any]:
    """Return `work` applied to every item, in chunks the workers run, keep and retry.

    Chunks of texts, bounded by `characters`, run on at most half the workers at once. A `pinned`
    result is keyed by the compared tools' pins, the interpreter, the installed packages uv.lock
    resolves shtum to and its items, not by shtum's code.
    """

    chunks = [list(items[start : start + _CHUNK]) for start in range(0, len(items), _CHUNK)]

    if characters is not None:
        chunks = [part for chunk in chunks for part in _bounded(chunk, characters)]

    name = getattr(work, "__name__", "work")
    paths = [_saved_path(name, chunk, pinned=pinned) for chunk in chunks]
    slots = _TEXT_SLOTS if characters is not None else None
    step = progress.current_step()
    progress.planned(step, len(chunks), sum(1 for path in paths if path.is_file()))

    for _ in range(_RETRIES):
        if todo := [(p, chunk) for p, chunk in zip(paths, chunks, strict=True) if not p.is_file()]:
            _run(work, todo, slots, step)

    if missing := sum(1 for path in paths if not path.is_file()):
        raise SystemExit(
            f"{name}: {missing} chunks failed {_RETRIES} times; run again to retry them",
        )

    return [result for path in paths for result in pickle.loads(path.read_bytes())]


def offloaded(work: Callable[..., _Result], *arguments: Any) -> _Result:
    """Return `work(*arguments)` run on a worker, run again on a new pool when the pool breaks."""

    for _ in range(_RETRIES):
        pool = _pool()

        try:
            return pool.submit(work, *arguments).result()
        except BrokenProcessPool:
            _renew(pool)

    raise SystemExit(f"{getattr(work, '__name__', 'work')}: its worker died {_RETRIES} times")


def saved(name: str, inputs: object, compute: Callable[[], Any], *, pinned: bool = False) -> Any:
    """Return the result kept for `name` and `inputs`, made and kept first when there is none.

    A `pinned` result is keyed by the compared tools' pins, the interpreter, the installed packages
    uv.lock resolves shtum to and `inputs`, not by shtum's code.
    """

    path = _saved_path(name, inputs, pinned=pinned)

    if not path.is_file():
        _keep(path, compute())

    return pickle.loads(path.read_bytes())


_pools: list[ProcessPoolExecutor] = []
_renewing = threading.Lock()
# A text worker's peak follows its longest window, so text chunks run on fewer workers at once
_TEXT_SLOTS = threading.BoundedSemaphore(max(1, WORKERS // 2))


def _run(
    work: Callable[[list[Any]], list[Any]],
    todo: list[tuple[Path, list[Any]]],
    slots: threading.BoundedSemaphore | None,
    step: str | None,
) -> None:
    pool = _pool()
    futures: list[Future[None]] = []

    for path, chunk in todo:
        if slots is not None:
            slots.acquire()

        try:
            future = pool.submit(_kept, work, path, chunk)
        except RuntimeError as error:
            if slots is not None:
                slots.release()

            if isinstance(error, BrokenProcessPool):
                break

            raise

        if slots is not None:
            future.add_done_callback(lambda _: slots.release())

        future.add_done_callback(partial(_advanced, step))
        futures.append(future)

    for future in futures:
        if isinstance(error := future.exception(), BrokenProcessPool):
            _renew(pool)
        elif error is not None:
            print(
                f"{getattr(work, '__name__', 'work')}: a chunk failed: {error!r}",
                file=sys.stderr,
            )

    if len(futures) < len(todo):
        _renew(pool)


def _advanced(step: str | None, future: Future[None]) -> None:
    if not future.cancelled() and future.exception() is None:
        progress.advanced(step)


def _kept(work: Callable[[list[Any]], list[Any]], path: Path, chunk: list[Any]) -> None:
    if not path.is_file():
        _keep(path, work(chunk))


def _pool() -> ProcessPoolExecutor:
    if not _pools:
        raise RuntimeError("parallel work runs inside `workers()`")

    return _pools[0]


def _renew(broken: ProcessPoolExecutor) -> None:
    with _renewing:
        if _pools and _pools[0] is broken:
            _pools[0] = _new_pool()
            broken.shutdown(wait=False, cancel_futures=True)


def _new_pool() -> ProcessPoolExecutor:
    return _Pool(
        WORKERS,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=_started,
        max_tasks_per_child=_CHUNKS_PER_WORKER,
    )


class _Pool(ProcessPoolExecutor):
    """Replace every retired worker, which CPython before 3.13 can skip (gh-115634)."""

    # Inherited private members typeshed does not declare
    _max_workers: int
    _spawn_process: Callable[[], None]

    def _adjust_process_count(self) -> None:
        if self._processes is not None and len(self._processes) < self._max_workers:
            self._spawn_process()


def _bounded(texts: list[str], characters: int) -> list[list[str]]:
    parts: list[list[str]] = [[]]

    for text in texts:
        if parts[-1] and sum(map(len, parts[-1])) + len(text) > characters:
            parts.append([])

        parts[-1].append(text)

    return parts


def _saved_path(name: str, inputs: object, *, pinned: bool) -> Path:
    keyed = _pinned() if pinned else _environment()
    key = hashlib.sha256(keyed.encode() + repr(inputs).encode()).hexdigest()[:32]

    return _saved_root() / name / key


def _keep(path: Path, result: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    written = path.with_suffix(f".{os.getpid()}.partial")
    written.write_bytes(pickle.dumps(result))
    written.replace(path)


@cache
def _environment() -> str:
    from shtum.extras.ner._model import default_directory

    digest = hashlib.sha256(_pinned().encode())
    files = (path for root in _INPUTS for path in ([root] if root.is_file() else root.rglob("*")))

    for path in sorted(p for p in files if p.is_file() and "__pycache__" not in p.parts):
        digest.update(str(path.relative_to(REPO_ROOT)).encode() + unversioned(path))

    model = default_directory()

    for path in sorted(p for p in model.rglob("*") if p.is_file()):
        with path.open("rb") as handle:
            content = hashlib.file_digest(handle, "sha256").hexdigest()

        digest.update(f"model\0{path.relative_to(model)}\0{content}\n".encode())

    return digest.hexdigest()


@cache
def _pinned() -> str:
    versions = locked.installed()
    resolved = sorted(locked.packages(REPO_ROOT / "uv.lock") & set(versions))
    environment = "".join(f"{name}=={versions[name]}\n" for name in resolved)

    return hashlib.sha256(
        f"{MEASURED}\n{sys.version}\n{environment}".encode() + PINS.read_bytes(),
    ).hexdigest()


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
