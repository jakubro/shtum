"""How many files `shtum scan` reads at once when `--workers` is not given."""

from __future__ import annotations

from pathlib import Path

import pytest

from shtum.cli._setup import default_workers
from shtum.scanner._config import Config, Spec


def config(*detectors: str) -> Config:
    """A config adding each of `detectors`."""

    return Config(Path("c.toml"), detectors=tuple(Spec(use, "d", {}) for use in detectors))


@pytest.mark.parametrize(
    ("detectors", "cpus", "workers"),
    [
        (None, 36, 36),
        ((), 36, 36),
        (("people", "presidio"), 36, 36),
        (("ner",), 36, 9),
        (("people", "ner"), 16, 4),
        (("ner",), 3, 1),
    ],
)
def test_one_worker_per_cpu_and_with_ner_one_per_four(
    detectors: tuple[str, ...] | None,
    cpus: int,
    workers: int,
) -> None:
    assert default_workers(None if detectors is None else config(*detectors), cpus) == workers
