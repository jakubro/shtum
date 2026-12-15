"""Suite-wide settings: warnings, the temp root and the frozen calibration fixture."""

from __future__ import annotations

import importlib
import os
import tempfile
import tomllib
import warnings
from pathlib import Path

import pytest

from shtum.classify import Calibration, Weights


# gliner's import chain warns from torch, and the `error` filter would turn that into a failure
# torch words it "is deprecated" below Python 3.14 and "is not supported in Python 3.14+" from it
with warnings.catch_warnings():
    warnings.filterwarnings(
        "ignore",
        message=r"`torch\.jit\.script` is (?:deprecated|not supported in Python 3\.14\+)",
        category=FutureWarning,
    )
    importlib.import_module("gliner.model")


def pytest_configure(config: pytest.Config) -> None:
    """Let the command fork its workers beside the threads pyarrow and polars start on import.

    Python 3.15 counts those threads and warns on fork; the suite imports both at collection.
    """

    config.addinivalue_line(
        "filterwarnings",
        r"ignore:This process \(pid=\d+\) is multi-threaded, use of fork\(\):DeprecationWarning",
    )


@pytest.fixture
def frozen_calibration(monkeypatch: pytest.MonkeyPatch) -> Calibration:
    """Make new scanners read `tests/frozen_calibration.toml` and weigh every kind of evidence 1.

    The fusion scenarios it serves stay as written however the shipped curves and weights are
    refitted.
    """

    data = tomllib.loads(Path(__file__).with_name("frozen_calibration.toml").read_text("utf-8"))
    curves = {
        table: {key: tuple(map(tuple, points)) for key, points in data[table].items()}
        for table in ("entities", "groups", "adjudicated_entities", "adjudicated_groups")
    }
    frozen = Calibration(
        entities=curves["entities"],
        groups=curves["groups"],
        pooled=tuple((x, y) for x, y in data["all"]),
        version=data["version"],
        adjudicated_entities=curves["adjudicated_entities"],
        adjudicated_groups=curves["adjudicated_groups"],
        adjudicated=tuple((x, y) for x, y in data["adjudicated"]),
    )
    monkeypatch.setattr(Calibration, "shipped", classmethod(lambda cls: frozen))
    monkeypatch.setattr(Weights, "shipped", classmethod(lambda cls: Weights()))

    return frozen


def _config_above(folder: Path) -> Path | None:
    for parent in (folder, *folder.parents):
        for name in (".shtum.toml", ".shtum-allow"):
            if (parent / name).is_file():
                return parent / name

    return None


def _use_a_temp_root_with_no_shtum_file_above() -> None:
    candidates = [os.environ.get("PYTEST_DEBUG_TEMPROOT") or tempfile.gettempdir(), "/var/tmp"]
    held = [_config_above(Path(os.path.realpath(root))) for root in candidates]

    for root, found in zip(candidates, held, strict=True):
        if found is None:
            os.environ["PYTEST_DEBUG_TEMPROOT"] = root

            return

    raise pytest.UsageError(
        f"every temp root has a shtum config above it ({held[0]}), so a scan of a fixture tree "
        "would read it; set TMPDIR to a folder with none",
    )


_use_a_temp_root_with_no_shtum_file_above()
