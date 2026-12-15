"""A saved measurement is never served for inputs that differ from the ones it was made from."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from importlib.metadata import distributions, packages_distributions
from pathlib import Path
from typing import Any

import pytest

from scripts.accuracy_report.measurement import (
    MODULES,
    PACKAGES,
    measurement_key,
    saved_measurement,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON = "3.11.9 (main)"
INSTALLED = {
    "alpha": "1.0",
    "beta": "2.0",
    "gamma": "3.0",
    "delta": "4.0",
    "epsilon": "5.0",
    "zeta": "6.0",
    "omega": "7.0",
}
LOCK = """\
[[package]]
name = "shtum"
dependencies = [{ name = "alpha" }]

[package.optional-dependencies]
all = [{ name = "beta", extra = ["fast"] }]
dev = [{ name = "gamma" }]

[[package]]
name = "alpha"

[[package]]
name = "beta"
dependencies = [{ name = "delta" }]

[package.optional-dependencies]
fast = [{ name = "epsilon" }]
slow = [{ name = "zeta" }]

[[package]]
name = "gamma"

[[package]]
name = "delta"

[[package]]
name = "epsilon"

[[package]]
name = "zeta"
"""
TREE = {
    "uv.lock": LOCK,
    "src/shtum/engine.py": "def scan(): ...\n",
    "src/shtum/classify/weights.toml": "name = 0.5\n",
    "src/shtum/classify/calibration.toml": 'version = "a"\n',
    "tests/__init__.py": "",
    "tests/eval/_harness.py": "def measure(): ...\n",
    "tests/eval/adjudicated.tsv": "m\tk\t0\n",
    "tests/eval/uci-variables.tsv": "age\tage\n",
    "tests/eval/baseline.json": "{}\n",
    "tests/eval/compared.toml": "pin = 1\n",
    "tests/eval/test_gate.py": "def test(): ...\n",
    "tests/eval/__pycache__/_harness.pyc": "a",
    "scripts/accuracy.py": "print('render')\n",
    "scripts/accuracy_report/measurement.py": "def measure(): ...\n",
    "scripts/fetch_dataset.py": "print('fetch')\n",
    "scripts/datasets/records.py": "def record(): ...\n",
    "scripts/calibrate.py": "print('fit')\n",
    "data/nemotron-pii/provenance.json": '{"sha256": "a"}\n',
    "data/nemotron-pii/strings.jsonl": '{"text": "x"}\n',
    "data/nemotron-pii/source": "raw download\n",
    "model/weights.bin": "w",
}


def planted(tmp_path: Path, **changes: str) -> dict[str, Any]:
    for name, text in {**TREE, **changes}.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    return {
        "root": tmp_path,
        "data": tmp_path / "data",
        "model": tmp_path / "model",
        "python": PYTHON,
        "packages": INSTALLED,
    }


def key(tmp_path: Path, **changes: str) -> str:
    return measurement_key(**planted(tmp_path, **changes))


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("src/shtum/engine.py", "def scan(): return 1\n"),
        ("src/shtum/classify/weights.toml", "name = 0.6\n"),
        ("src/shtum/classify/calibration.toml", 'version = "b"\n'),
        ("src/shtum/new_data.txt", "added"),
        ("tests/eval/_harness.py", "def measure(): return 1\n"),
        ("tests/eval/adjudicated.tsv", "m\tk\t1\n"),
        ("tests/eval/uci-variables.tsv", "age\tbirth\n"),
        ("tests/eval/labels.json", "{}"),
        ("scripts/accuracy_report/measurement.py", "def measure(): return 1\n"),
        ("scripts/fetch_dataset.py", "print('convert')\n"),
        ("scripts/datasets/records.py", "def record(): return 1\n"),
        ("scripts/datasets/new_source.py", "x = 1\n"),
        ("data/nemotron-pii/strings.jsonl", '{"text": "y"}\n'),
        ("data/nemotron-pii/provenance.json", '{"sha256": "b"}\n'),
        ("data/another/strings.jsonl", "{}\n"),
        ("model/weights.bin", "v"),
        ("model/tokenizer.json", "{}"),
    ],
)
def test_changing_an_input_changes_the_key(tmp_path: Path, name: str, text: str) -> None:
    before = key(tmp_path / "before")
    after = key(tmp_path / "after", **{name: text})

    assert before != after


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("tests/eval/baseline.json", '{"x": 1}\n'),
        ("tests/eval/compared.toml", "pin = 2\n"),
        ("tests/eval/test_gate.py", "def test(): return 1\n"),
        ("tests/eval/__pycache__/_harness.pyc", "b"),
        ("data/nemotron-pii/source", "another download\n"),
        ("scripts/calibrate.py", "print('refit')\n"),
        ("scripts/accuracy.py", "print('measure')\n"),
        ("scripts/accuracy_report/new_section.py", "x = 1\n"),
    ],
)
def test_changing_what_a_measurement_is_not_made_from_keeps_the_key(
    tmp_path: Path,
    name: str,
    text: str,
) -> None:
    assert key(tmp_path / "before") == key(tmp_path / "after", **{name: text})


@pytest.mark.parametrize(
    "changed",
    [
        {"python": "3.14.0 (main)"},
        {"packages": {**INSTALLED, "alpha": "1.1"}},
        {"packages": {**INSTALLED, "delta": "4.1"}},
        {"packages": {**INSTALLED, "epsilon": "5.1"}},
    ],
)
def test_the_interpreter_and_each_package_the_lock_resolves_shtum_to_are_part_of_the_key(
    tmp_path: Path,
    changed: dict[str, Any],
) -> None:
    inputs = planted(tmp_path)

    assert measurement_key(**inputs) != measurement_key(**{**inputs, **changed})


@pytest.mark.parametrize(
    "packages",
    [
        {**INSTALLED, "gamma": "3.1"},
        {**INSTALLED, "zeta": "6.1"},
        {**INSTALLED, "omega": "7.1"},
    ],
)
def test_a_package_the_lock_does_not_resolve_shtum_to_keeps_the_key(
    tmp_path: Path,
    packages: dict[str, str],
) -> None:
    inputs = planted(tmp_path)
    changed: dict[str, Any] = {**inputs, "packages": packages}

    assert measurement_key(**inputs) == measurement_key(**changed)


def test_a_measurement_made_while_an_input_changed_is_not_saved(tmp_path: Path) -> None:
    keys = iter(["a" * 64, "b" * 64])

    with pytest.raises(RuntimeError, match="a" * 12):
        saved_measurement(lambda: {"measured": {}}, lambda: next(keys), tmp_path)

    assert not list(tmp_path.iterdir())


def test_a_saved_measurement_is_read_instead_of_made_again(tmp_path: Path) -> None:
    made = []

    def compute() -> dict[str, Any]:
        made.append(1)

        return {"measured": {"tab": (1, frozenset({"person_name"}))}}

    first = saved_measurement(compute, lambda: "c" * 64, tmp_path)
    second = saved_measurement(compute, lambda: "c" * 64, tmp_path)

    assert first == second
    assert len(made) == 1
    assert saved_measurement(compute, lambda: "d" * 64, tmp_path) == first
    assert len(made) == 2


def test_every_repository_module_and_package_a_measurement_imports_is_part_of_the_key(
    tmp_path: Path,
) -> None:
    script = (
        "import sys, tests.eval._harness as h\n"
        "h.fetch_script()\n"
        "from shtum.extras.ner import NER\n"
        "import shtum.detectors.packs\n"
        "import scripts.accuracy_report.measurement\n"
        "for name, module in list(sys.modules.items()):\n"
        "    print(name, getattr(module, '__file__', None) or '', sep='\\t')\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPO_ROOT,
        env={k: v for k, v in os.environ.items() if not k.startswith("COVERAGE_PROCESS_")},
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    imported = dict(line.split("\t") for line in out.splitlines())
    hashed = (
        "src/shtum/",
        "tests/eval/",
        *(f"scripts/{name}" for name in MODULES),
        *(f"scripts/{name}/" for name in PACKAGES),
    )
    inside = [
        Path(f).resolve().relative_to(REPO_ROOT).as_posix()
        for f in imported.values()
        if f and Path(f).resolve().is_relative_to(REPO_ROOT)
    ]
    unhashed = [f for f in inside if f != "tests/__init__.py" and not f.startswith(hashed)]
    (tmp_path / "uv.lock").write_text((REPO_ROOT / "uv.lock").read_text(encoding="utf-8"))
    installed = {_pep503(d.metadata["Name"]): d.version for d in distributions()}
    owners = packages_distributions()
    used = {_pep503(d) for name in imported for d in owners.get(name.partition(".")[0], ())}
    inputs: dict[str, Any] = {"root": tmp_path, "data": tmp_path, "model": tmp_path, "python": ""}
    base = measurement_key(**inputs, packages=installed)
    unkeyed = [
        name
        for name in sorted(used)
        if measurement_key(**inputs, packages={**installed, name: "changed"}) == base
    ]

    assert not unhashed
    assert not unkeyed


def _pep503(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()
