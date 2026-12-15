"""The architecture page's layers table refuses a top-level package the contract leaves out."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.docs_pages import architecture


PYPROJECT = """
[[tool.importlinter.contracts]]
type = "layers"
layers = ["top", "left | right", "base"]
"""


def package(root: Path, files: dict[str, str]) -> Path:
    """A package named `shtum` under `root` holding `files`, a map of relative path to text."""

    for name, text in {"__init__.py": '"""The root."""\n', **files}.items():
        path = root / "shtum" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    return root / "shtum"


def test_a_top_level_package_the_layers_leave_out_is_refused(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(PYPROJECT, encoding="utf-8")
    held = package(
        tmp_path,
        dict.fromkeys(("top.py", "left.py", "right.py", "base.py"), '"""A layer."""\n'),
    )

    package(tmp_path, {"extra.py": '"""Outside."""\n'})

    with pytest.raises(SystemExit, match=r"unlayered \['extra'\]"):
        architecture.layers(pyproject, held)
