"""How many files `shtum scan` reads at once when `--workers` is not given."""

from __future__ import annotations

from pathlib import Path

import pytest

from shtum.cli._setup import default_workers
from shtum.scanner._config import Config, Spec


def config(*detectors: str) -> Config:
    """A config adding each of `detectors`."""

    return Config(Path("c.toml"), detectors=tuple(Spec(use, "d", {}) for use in detectors))


GIB = 2**30


@pytest.mark.parametrize(
    ("detectors", "cpus", "memory", "workers"),
    [
        (None, 36, GIB, 36),
        ((), 36, GIB, 36),
        (("people", "presidio"), 36, GIB, 36),
        (("ner",), 36, None, 9),
        (("ner",), 36, 512 * GIB, 9),
        (("people", "ner"), 16, 512 * GIB, 4),
        (("ner",), 3, 512 * GIB, 1),
        (("ner",), 36, 10 * GIB, 2),
        (("ner",), 36, 12 * GIB, 3),
        (("ner",), 36, 12 * GIB - 1, 2),
        (("ner",), 36, 3 * GIB, 1),
        (("ner",), 36, 0, 1),
    ],
)
def test_one_worker_per_cpu_and_with_ner_one_per_four_that_memory_holds(
    detectors: tuple[str, ...] | None,
    cpus: int,
    memory: int | None,
    workers: int,
) -> None:
    config_of = None if detectors is None else config(*detectors)

    assert default_workers(config_of, cpus, memory) == workers
