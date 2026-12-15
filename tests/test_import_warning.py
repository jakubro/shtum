"""Building the NER or Presidio detector prints no torch deprecation warning and hides no other."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import shtum


SOURCE = str(Path(shtum.__file__).resolve().parents[1])
SCAN = "import sys\nfrom shtum.cli import main\nsys.exit(main(sys.argv[1:]))\n"
BUILD_NER = (
    "import sys\n"
    "from shtum.extras.ner import NER\n"
    "try:\n"
    "    NER(sys.argv[1])\n"
    "except FileNotFoundError:\n"
    "    pass\n"
)
BUILD_PRESIDIO = "from shtum.extras.presidio import Presidio\nPresidio()\n"
GLINER_STAND_IN = (
    "import sys, warnings\nwarnings.warn(sys.argv[2], FutureWarning)\nclass GLiNER:\n    pass\n"
)
SETTING_STAND_IN = (
    "import time, warnings\n"
    "warnings.filterwarnings('ignore', message='set aside by the library')\n"
    "time.sleep(1)\n"
    "class GLiNER:\n"
    "    pass\n"
)
BUILD_IN_THREADS = (
    "import sys, threading, time, warnings\n"
    "from shtum.extras.ner import NER\n"
    "def build():\n"
    "    try:\n"
    "        NER(sys.argv[1])\n"
    "    except FileNotFoundError:\n"
    "        pass\n"
    "threads = [threading.Thread(target=build) for _ in range(int(sys.argv[2]))]\n"
    "for thread in threads:\n"
    "    thread.start()\n"
    "    time.sleep(0.2)\n"
    "for thread in threads:\n"
    "    thread.join()\n"
    "warnings.warn('`torch.jit.script` is deprecated, raised by the caller', FutureWarning)\n"
    "warnings.warn('set aside by the library', UserWarning)\n"
)
JIT_SCRIPT = "`torch.jit.script` is "


def python(
    script: str,
    *arguments: str,
    path: Path | None = None,
    cache: Path | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run `script` in a fresh interpreter under Python's default warning filters."""

    environment = {key: value for key, value in os.environ.items() if key != "PYTHONWARNINGS"}
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(path), SOURCE] if path is not None else [SOURCE],
    )

    if cache is not None:
        environment["XDG_CACHE_HOME"] = str(cache)

    return subprocess.run(
        [sys.executable, "-c", script, *arguments],
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("build", [BUILD_NER, BUILD_PRESIDIO], ids=["ner", "presidio"])
def test_building_a_detector_imports_gliner_without_the_torch_warning(
    build: str,
    tmp_path: Path,
) -> None:
    result = python(build, str(tmp_path))

    assert result.returncode == 0
    assert "torch.jit" not in result.stderr


def test_a_config_adding_ner_prints_no_torch_warning(tmp_path: Path) -> None:
    (tmp_path / "note.txt").write_text("nothing here\n", encoding="utf-8")
    (tmp_path / "c.toml").write_text('[[detectors]]\nuse = "ner"\n', encoding="utf-8")

    result = python(
        SCAN,
        "scan",
        str(tmp_path / "note.txt"),
        "--config",
        str(tmp_path / "c.toml"),
        cache=tmp_path / "empty-cache",
    )

    assert result.returncode == 2
    assert "python -m shtum.extras.ner" in result.stderr
    assert "torch.jit" not in result.stderr


@pytest.mark.parametrize(
    ("message", "shown"),
    [
        (f"{JIT_SCRIPT}deprecated. Please switch to `torch.compile`.", False),
        (f"{JIT_SCRIPT}not supported in Python 3.14+ and may break.", False),
        ("`torch.jit.script_method` is deprecated. Please switch to `torch.compile`.", True),
        ("another warning raised while gliner loads", True),
    ],
)
def test_only_the_jit_script_warning_is_hidden(message: str, shown: bool, tmp_path: Path) -> None:
    stand_in = tmp_path / "stand_in"
    (stand_in / "gliner").mkdir(parents=True)
    (stand_in / "gliner" / "__init__.py").write_text(GLINER_STAND_IN, encoding="utf-8")

    result = python(BUILD_NER, str(tmp_path / "no-model"), message, path=stand_in)

    assert result.returncode == 0
    assert (message in result.stderr) is shown


@pytest.mark.parametrize("builds", [1, 2], ids=["one build", "two builds at once"])
def test_after_building_the_filters_are_the_callers_and_the_librarys(
    builds: int,
    tmp_path: Path,
) -> None:
    stand_in = tmp_path / "stand_in"
    (stand_in / "gliner").mkdir(parents=True)
    (stand_in / "gliner" / "__init__.py").write_text(SETTING_STAND_IN, encoding="utf-8")

    result = python(BUILD_IN_THREADS, str(tmp_path / "no-model"), str(builds), path=stand_in)

    assert result.returncode == 0
    assert "raised by the caller" in result.stderr
    assert "set aside by the library" not in result.stderr
