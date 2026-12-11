"""The architecture page's tables name what the code reads and refuse what they cannot place."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.docs_pages import architecture


RESOURCES = "from importlib import resources\n"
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


@pytest.mark.parametrize(
    ("files", "refused"),
    [
        pytest.param(
            {"x/__init__.py": '"""X."""\nfrom importlib import resources\nresources.files(NAME)\n'},
            r"files\(\) takes",
            id="a package named by a variable",
        ),
        pytest.param(
            {
                "x/__init__.py": '"""X."""\n',
                "x/loader.py": (
                    '"""Loads."""\nfrom importlib import resources\nresources.files(__name__)\n'
                ),
            },
            r"files\(\) takes",
            id="__name__ outside an __init__.py",
        ),
        pytest.param({"x/rows.csv": "a\n"}, "no module reads data file x/rows.csv", id="unread"),
        pytest.param(
            {
                "x/rows.csv": "a\n",
                "x/__init__.py": '"""X."""\nfrom pathlib import Path\nPath(__file__).parent / "a"\n',
            },
            "a path built from __file__",
            id="a path built from the module's file",
        ),
        pytest.param(
            {"x/rows.csv": "a\n", "x/__init__.py": '"""X."""\nopen("rows.csv")\n'},
            "names data file rows.csv",
            id="a data file named outside files()",
        ),
        pytest.param(
            {
                "x/rows.csv": "a\n",
                "x/__init__.py": f'"""X."""\n{RESOURCES}(resources.files(__name__) / "rows.csv").read_text()\n',
            },
            "the package folder x is put to a use",
            id="a folder joined with /",
        ),
        pytest.param(
            {
                "x/rows.csv": "a\n",
                "x/__init__.py": f'"""X."""\n{RESOURCES}load(resources.files(__name__))\n',
            },
            "the package folder x is put to a use",
            id="a folder passed on",
        ),
        pytest.param(
            {"x/__init__.py": '"""X."""\nimport pkgutil\npkgutil.get_data(__name__, "rows.csv")\n'},
            "other than through importlib.resources.files",
            id="pkgutil",
        ),
        pytest.param(
            {"x/__init__.py": f'"""X."""\n{RESOURCES}resources.read_text(__name__, "rows.csv")\n'},
            r"resources\.read_text",
            id="another importlib.resources reader",
        ),
        pytest.param(
            {
                "x/__init__.py": '"""X."""\nfrom importlib import resources as r\nr.read_text(__name__, "a")\n',
            },
            "other than through importlib.resources.files",
            id="importlib.resources renamed",
        ),
        pytest.param(
            {
                "x/__init__.py": (
                    '"""X."""\nfrom importlib import resources\n'
                    'resources.files(__name__).joinpath("gone.csv")\n'
                ),
            },
            "x/gone.csv, which is no data file or folder",
            id="a file the package lacks",
        ),
    ],
)
def test_a_read_the_table_cannot_place_is_refused(
    tmp_path: Path,
    files: dict[str, str],
    refused: str,
) -> None:
    held = package(tmp_path, files)

    with pytest.raises(SystemExit, match=refused):
        architecture.data_files(held)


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
