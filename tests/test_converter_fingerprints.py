"""A converter's fingerprint covers each `scripts/` module it runs, so an edit to one reconverts."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = REPO_ROOT / "scripts"


@pytest.mark.parametrize("name", ["fetch_dataset", "convert_rules"])
def test_every_scripts_module_a_converter_runs_is_in_its_fingerprint(name: str) -> None:
    code = (
        "import json, runpy, sys\n"
        f"script = runpy.run_path({str(SCRIPTS / f'{name}.py')!r})\n"
        "loaded = [m.__file__ for m in sys.modules.values() if getattr(m, '__file__', None)]\n"
        "print(json.dumps({'sources': [str(p) for p in script['converter_sources']()], 'loaded': loaded}))\n"
    )
    out = json.loads(
        subprocess.run(
            [sys.executable, "-c", code],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout,
    )
    sources = {Path(path).resolve() for path in out["sources"]}
    run = {
        Path(path).resolve()
        for path in out["loaded"]
        if Path(path).resolve().is_relative_to(SCRIPTS)
    }

    assert run
    assert run <= sources
