"""A comparison stamp moves with every file the comparison imports or reads, and with nothing that only draws."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.head_to_head.stamped import stamp


SETS = ["a"]
BASELINE = {"a": {"x": 1}, "b": {"x": 2}}
TREE = {
    "scripts/compare.py": (
        "from scripts.head_to_head import rows, section\n"
        "from scripts.progress import show\n"
        "from tests.eval import _harness\n"
        "\n"
        "\n"
        "def run():\n"
        "    from shtum.extras.thing import Thing\n"
    ),
    "scripts/fetch_dataset.py": "from scripts.datasets import converter\n",
    "scripts/datasets/__init__.py": "",
    "scripts/datasets/converter.py": "CONVERTED = 1\n",
    "scripts/head_to_head/__init__.py": "",
    "scripts/head_to_head/rows.py": (
        '"""Count."""\n'
        "\n"
        "from .tools import found\n"
        "\n"
        "\n"
        "def count() -> int:\n"
        '    """Count what is found."""\n'
        "\n"
        "    return found  # the total\n"
    ),
    "scripts/head_to_head/tools.py": "found = 1\n",
    "scripts/head_to_head/section.py": "from scripts.docs_pages import charts\n\nDRAWN = 1\n",
    "scripts/docs_pages/charts.py": "COLOUR = 1\n",
    "scripts/progress/__init__.py": "def show(): ...\n",
    "tests/__init__.py": "",
    "tests/frozen.toml": "x = 1\n",
    "tests/eval/__init__.py": "",
    "tests/eval/_harness.py": "import json\n",
    "tests/eval/labels.tsv": "age\tage\n",
    "tests/eval/test_gate.py": "def test(): ...\n",
    "tests/eval/baseline.json": json.dumps(BASELINE),
    "src/shtum/__init__.py": "",
    "src/shtum/extras/__init__.py": "",
    "src/shtum/extras/thing.py": "class Thing: ...\n",
    "src/shtum/extras/thing.toml": "x = 1\n",
    "src/shtum/extras/corpus/rules.toml": "x = 1\n",
    "src/shtum/cli/__init__.py": "SHOWN = 1\n",
    "src/shtum/cli/report.toml": "x = 1\n",
}


def planted(tmp_path: Path, changes: dict[str, str]) -> Path:
    for name, text in {**TREE, **changes}.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    return tmp_path


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("scripts/compare.py", "from scripts.datasets import converter\n"),
        ("scripts/fetch_dataset.py", "from scripts.datasets import converter\nSTART = 1\n"),
        ("scripts/datasets/converter.py", "CONVERTED = 2\n"),
        ("scripts/head_to_head/tools.py", "found = 2\n"),
        ("scripts/head_to_head/__init__.py", "PACKAGE = 1\n"),
        (
            "scripts/head_to_head/rows.py",
            TREE["scripts/head_to_head/rows.py"].replace("# the total", "+ 1"),
        ),
        (
            "scripts/head_to_head/rows.py",
            TREE["scripts/head_to_head/rows.py"].replace("-> int", "-> float"),
        ),
        ("tests/eval/_harness.py", "import json\nMASKED = 0.5\n"),
        ("tests/eval/labels.tsv", "age\tbirth\n"),
        ("src/shtum/extras/thing.py", "class Thing: ...\n\n\nclass Other: ...\n"),
        ("src/shtum/extras/thing.toml", "x = 2\n"),
        ("src/shtum/extras/corpus/rules.toml", "x = 2\n"),
        ("src/shtum/extras/corpus/added.toml", "x = 1\n"),
        ("src/shtum/extras/new_data.txt", "x"),
    ],
)
def test_changing_a_file_the_comparison_imports_or_reads_changes_the_stamp(
    tmp_path: Path,
    name: str,
    text: str,
) -> None:
    before = stamp(SETS, planted(tmp_path / "before", {}))
    after = stamp(SETS, planted(tmp_path / "after", {name: text}))

    assert before != after


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("scripts/head_to_head/section.py", "from scripts.docs_pages import charts\n\nDRAWN = 2\n"),
        ("scripts/docs_pages/charts.py", "COLOUR = 2\n"),
        ("scripts/progress/__init__.py", "def show(): return 1\n"),
        ("tests/frozen.toml", "x = 2\n"),
        ("tests/eval/test_gate.py", "def test(): return 1\n"),
        ("scripts/datasets/converter.py", "\n\nCONVERTED = 1\n\n"),
        ("tests/eval/__pycache__/_harness.pyc", "b"),
        ("src/shtum/cli/__init__.py", "SHOWN = 2\n"),
        ("src/shtum/__init__.py", '__version__ = "0.3.0"\n'),
        ("src/shtum/cli/report.toml", "x = 2\n"),
        ("src/shtum/extras/.hidden", "x"),
        ("tests/eval/baseline.json", json.dumps({**BASELINE, "b": {"x": 3}})),
        (
            "scripts/head_to_head/rows.py",
            (
                '"""Count it again."""\n'
                "\n"
                "# Total of everything\n"
                "from .tools import found\n"
                "\n"
                "\n"
                "def count() -> int:\n"
                '    """Count what is found.\n'
                "\n"
                "    A second paragraph.\n"
                '    """\n'
                "\n"
                "    # the sum\n"
                "    return found  # the grand total\n"
            ),
        ),
    ],
)
def test_changing_a_file_that_only_draws_or_only_words_a_file_keeps_the_stamp(
    tmp_path: Path,
    name: str,
    text: str,
) -> None:
    before = stamp(SETS, planted(tmp_path / "before", {}))
    after = stamp(SETS, planted(tmp_path / "after", {name: text}))

    assert before == after


def test_a_set_has_its_own_baseline_counts(tmp_path: Path) -> None:
    before = stamp(SETS, planted(tmp_path / "before", {}))
    after = stamp(
        SETS,
        planted(
            tmp_path / "after",
            {"tests/eval/baseline.json": json.dumps({**BASELINE, "a": {"x": 5}})},
        ),
    )

    assert before != after


def test_a_blank_line_inside_a_string_literal_changes_the_stamp(tmp_path: Path) -> None:
    joined = {"scripts/datasets/converter.py": 'SQL = """select\n1"""\n'}
    spaced = {"scripts/datasets/converter.py": 'SQL = """select\n\n1"""\n'}

    assert stamp(SETS, planted(tmp_path / "joined", joined)) != stamp(
        SETS,
        planted(tmp_path / "spaced", spaced),
    )
