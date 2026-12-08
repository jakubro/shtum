"""Importing shtum loads only the standard library and phonenumbers, not the command's libraries."""

from __future__ import annotations

import subprocess
import sys


def test_importing_shtum_loads_only_the_standard_library_and_phonenumbers() -> None:
    added = _modules_after("import shtum") - _modules_after("pass")
    foreign = sorted(name for name in added if name not in sys.stdlib_module_names)

    assert foreign == ["phonenumbers", "shtum"]


def test_importing_the_adapters_loads_neither_library_they_wrap() -> None:
    added = _modules_after(
        "import shtum.extras.presidio, shtum.extras.kingfisher",
    ) - _modules_after("pass")
    foreign = sorted(name for name in added if name not in sys.stdlib_module_names)

    assert foreign == ["phonenumbers", "shtum"]


def _modules_after(statement: str) -> set[str]:
    probe = f"import sys\n{statement}\nprint(*sorted({{m.partition('.')[0] for m in sys.modules}}))"
    result = subprocess.run(
        [sys.executable, "-c", probe],
        capture_output=True,
        text=True,
        check=True,
    )

    return set(result.stdout.split())
