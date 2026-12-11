"""Progress of a long run on stdout: each step's time, the time elapsed and the time left.

A run names its steps up front, and each step prints a line as it ends: its count, its time, the
time elapsed and the time left once it can be estimated. A sequential run estimates from the times
an earlier run recorded for the steps not yet ended. An overlapping run, whose steps run at once in
threads or elsewhere, estimates from the rate its steps' chunks of work finish at, or else from an
earlier run's whole time. A step still running after a minute says so once a minute; an overlapping
run says once a minute, when no line came in that minute, which steps are running and how many of
their chunks are done. Each step's time and number of chunks is recorded as it ends, and the run's
time as it ends, under `$XDG_CACHE_HOME/shtum/timings`, else `~/.cache/shtum/timings`; a record of
any other shape is ignored. A run started inside another reports nothing of its own, and neither
does a step started inside another step of its thread or outside any run.
"""

from __future__ import annotations

import json
import os
import threading
import time
from collections.abc import Generator, Iterable, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path


HEARTBEAT = 60.0


@contextmanager
def run(
    task: str,
    steps: Sequence[str],
    *,
    overlapping: bool = False,
) -> Generator[None, None, None]:
    """Report the steps ended inside as `task`'s, and record their times as they end.

    An `overlapping` run's steps run at once: in threads, each in a `step` of its own, or elsewhere,
    each reported with `ended`.
    """

    if _runs:
        yield

        return

    current = _Run(task, tuple(steps), _recorded(task), time.monotonic(), overlapping)
    count = len(current.steps)
    _say(current, f"{task}: {count} step{'' if count == 1 else 's'}, {_expected(current)}")
    _runs.append(current)
    stop = threading.Event()
    beat = threading.Thread(target=_run_beat, args=(current, stop), daemon=True)

    if overlapping:
        beat.start()

    try:
        yield
    except BaseException:
        _say(current, f"{task}: stopped after {_duration(time.monotonic() - current.started)}")

        raise
    finally:
        stop.set()

        if overlapping:
            beat.join()

        _runs.clear()

    took = time.monotonic() - current.started
    _say(current, f"{task}: done in {_duration(took)}")
    _record(current, took)


@contextmanager
def step(name: str) -> Generator[None, None, None]:
    """Time the work inside as one step of the run under way, printing a line as it ends."""

    if not _runs or getattr(_local, "step", None) is not None:
        yield

        return

    current = _runs[0]
    _local.step = name
    started = time.monotonic()
    stop = threading.Event()
    beat = threading.Thread(target=_step_beat, args=(current, name, started, stop), daemon=True)

    with current.lock:
        current.running[name] = started

    if not current.overlapping:
        beat.start()

    try:
        yield
    finally:
        stop.set()

        if beat.is_alive():
            beat.join()

        _local.step = None

    _end(current, name, time.monotonic() - started)


def ended(name: str, took: float) -> None:
    """Report a step of the run under way that ran elsewhere and took `took` seconds."""

    if _runs:
        _end(_runs[0], name, took)


def settled(names: Iterable[str]) -> None:
    """Count every step of `names` not yet ended as ended, its result kept from an earlier run."""

    if not _runs:
        return

    current = _runs[0]

    with current.lock:
        unended = [name for name in names if name not in current.ended]
        current.ended.update(unended)

    for name in unended:
        _say(current, f"{_counter(current, len(current.ended))} {name}   kept from an earlier run")


def current_step() -> str | None:
    """Return the step this thread is in, if any."""

    return getattr(_local, "step", None) if _runs else None


def planned(name: str | None, chunks: int, kept: int) -> None:
    """Add `chunks` chunks of work to step `name`, `kept` of them kept from an earlier run."""

    if _runs and name is not None:
        with _runs[0].lock:
            held = _runs[0].chunks.setdefault(name, [0, 0, 0])
            held[1] += chunks
            held[2] += kept


def advanced(name: str | None) -> None:
    """Count one more chunk of step `name` done."""

    if _runs and name is not None:
        current = _runs[0]

        with current.lock:
            current.chunks.setdefault(name, [0, 0, 0])[0] += 1

            if current.first_chunk is None:
                current.first_chunk = time.monotonic()


@dataclass
class _Record:
    total: float | None = None
    steps: dict[str, float] = field(default_factory=dict)
    chunks: dict[str, int] = field(default_factory=dict)


@dataclass
class _Run:
    task: str
    steps: tuple[str, ...]
    recorded: _Record
    started: float
    overlapping: bool
    times: dict[str, float] = field(default_factory=dict)
    ended: set[str] = field(default_factory=set)
    running: dict[str, float] = field(default_factory=dict)
    chunks: dict[str, list[int]] = field(default_factory=dict)
    first_chunk: float | None = None
    said: float = field(default_factory=time.monotonic)
    lock: threading.Lock = field(default_factory=threading.Lock)


_runs: list[_Run] = []
_local = threading.local()


def _end(current: _Run, name: str, took: float) -> None:
    with current.lock:
        current.times[name] = took
        current.ended.add(name)
        current.running.pop(name, None)
        count = len(current.ended)

    parts = [
        f"{_counter(current, count)} {name.ljust(_width(current))}",
        _duration(took).rjust(7),
        f"elapsed {_duration(time.monotonic() - current.started)}",
    ]

    if left := _left(current):
        parts.append(left)

    _say(current, "   ".join(parts))
    _record(current, None)


def _left(current: _Run) -> str:
    elapsed = time.monotonic() - current.started
    remaining = [s for s in current.steps if s not in current.ended]

    if not remaining:
        return ""
    elif current.overlapping and current.first_chunk is not None:
        return _at_rate(current, remaining)
    elif current.overlapping and current.recorded.total is not None and not _missing(current):
        return f"about {_duration(max(0.0, current.recorded.total - elapsed))} left"
    elif not current.overlapping and not _missing(current):
        return f"about {_duration(sum(current.recorded.steps[s] for s in remaining))} left"
    else:
        return ""


def _at_rate(current: _Run, remaining: Sequence[str]) -> str:
    with current.lock:
        chunks = {name: list(held) for name, held in current.chunks.items()}
        first = current.first_chunk

    done = sum(held[0] for held in chunks.values())
    unknown = [s for s in remaining if s not in chunks and s not in current.recorded.steps]
    left = 0

    for name in remaining:
        if name in chunks:
            finished, total, kept = chunks[name]
            left += total - finished - kept
        else:
            left += current.recorded.chunks.get(name, 0)

    if first is None or not done:
        return ""

    rate = done / max(time.monotonic() - first, 1.0)
    estimate = f"about {_duration(left / rate)} left at the current rate"

    return f"{estimate}, for the chunks planned so far" if unknown else estimate


def _expected(current: _Run) -> str:
    if current.recorded.total is None:
        return "no estimate: no earlier run recorded its time"
    elif missing := _missing(current):
        return f"no estimate: {len(missing)} of them have no time recorded by an earlier run"
    else:
        return f"about {_duration(current.recorded.total)} by the last run"


def _missing(current: _Run) -> list[str]:
    return [s for s in current.steps if s not in current.recorded.steps]


def _step_beat(current: _Run, name: str, started: float, stop: threading.Event) -> None:
    indent = " " * len(_counter(current, 0))

    while not stop.wait(HEARTBEAT):
        _say(current, f"{indent} {name}   still running, {_duration(time.monotonic() - started)}")


def _run_beat(current: _Run, stop: threading.Event) -> None:
    indent = " " * len(_counter(current, 0))

    while not stop.wait(HEARTBEAT / 4):
        now = time.monotonic()

        if now - current.said < HEARTBEAT:
            continue

        with current.lock:
            running = dict(current.running)
            chunks = {name: list(held) for name, held in current.chunks.items()}
            ended = len(current.ended)

        remaining = [s for s in current.steps if s not in current.ended]
        elapsed = _duration(now - current.started)
        running_note = ", running:" if running else ""
        lines = [
            f"{indent} {ended} of {len(current.steps)} ended, elapsed {elapsed}{running_note}",
            *(
                f"{indent}   {name.ljust(_width(current))}   {_duration(now - began).rjust(7)}"
                + (_chunk_note(chunks[name]) if name in chunks else "")
                for name, began in sorted(running.items(), key=lambda item: item[1])
            ),
        ]

        if left := _at_rate(current, remaining):
            lines.append(f"{indent} {left}")

        _say(current, "\n".join(lines))


def _chunk_note(held: list[int]) -> str:
    done, total, kept = held
    note = f"   {done + kept}/{total} chunks"

    return f"{note}, {kept} kept from an earlier run" if kept else note


def _counter(current: _Run, count: int) -> str:
    total = len(current.steps)

    return f"[{count:>{len(str(total))}}/{total}]"


def _width(current: _Run) -> int:
    return max((len(s) for s in current.steps), default=0)


def _duration(seconds: float) -> str:
    whole = round(seconds)
    hours, within = divmod(whole, 3600)
    minutes, rest = divmod(within, 60)

    if seconds < 10:
        return f"{seconds:.1f} s"
    elif whole < 60:
        return f"{whole} s"
    elif not hours:
        return f"{minutes}m {rest:02d}s"
    else:
        return f"{hours}h {minutes:02d}m"


def _recorded(task: str) -> _Record:
    path = _timings(task)
    held = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    if not (isinstance(held, dict) and isinstance(held.get("steps"), dict)):
        return _Record()

    total = held.get("total")

    return _Record(
        total if isinstance(total, float) else None,
        held["steps"],
        held.get("chunks", {}),
    )


def _record(current: _Run, total: float | None) -> None:
    with current.lock:
        steps = {**current.recorded.steps, **current.times}
        chunks = {
            **current.recorded.chunks,
            **{name: held[1] for name, held in current.chunks.items() if name in current.ended},
        }

    record = {
        "total": current.recorded.total if total is None else total,
        "steps": steps,
        "chunks": chunks,
    }
    path = _timings(current.task)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.partial")
    partial.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    partial.replace(path)


def _timings(task: str) -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"

    return Path(base) / "shtum" / "timings" / f"{task}.json"


def _say(current: _Run, line: str) -> None:
    current.said = time.monotonic()
    print(line, flush=True)
