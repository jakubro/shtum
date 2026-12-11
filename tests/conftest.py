"""Suite-wide settings: the gliner import under its warning filter and the frozen calibration fixture."""

from __future__ import annotations

import importlib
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
