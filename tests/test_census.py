"""The numbers page's census finds a number in every form the package writes one, and no other."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.docs_pages import census


def package(root: Path, files: dict[str, str]) -> Path:
    """A folder under `root` holding `files`, which map a relative path to its text."""

    for name, text in files.items():
        path = root / "shtum" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    return root / "shtum"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("LIMIT = 7\n", {("m.py", "LIMIT")}),
        ("LIMITS = {**dict.fromkeys('AB', 1900)}\n", {("m.py", "LIMITS")}),
        ("LIMITS = dict(zip('AB', (3, 4), strict=True))\n", {("m.py", "LIMITS")}),
        ("LOW, HIGH = 3, 4\n", {("m.py", "LOW"), ("m.py", "HIGH")}),
        ("LIMIT: int = 7\n", {("m.py", "LIMIT")}),
        ("_PAIRS = [[i, 2 * i] for i in range(10)]\n", {("m.py", "_PAIRS")}),
        ("try:\n    LIMIT = 7\nexcept ImportError:\n    LIMIT = 8\n", {("m.py", "LIMIT")}),
        ("if FLAG:\n    WIDTH = 3\n", {("m.py", "WIDTH")}),
        ("match FLAG:\n    case _:\n        WIDTH = 3\n", {("m.py", "WIDTH")}),
        ("LOW, high = 3, 4\n", {("m.py", "LOW")}),
        ("SECOND = ROWS[2]\n", {("m.py", "SECOND")}),
        (
            "LIMIT = 'seven'\nroot = 5\nPARENT = path.parents[1]\nPATTERN = re.compile(r'a{7}')\n",
            set(),
        ),
    ],
)
def test_a_module_constant_counts_when_its_value_is_written_with_a_number(
    tmp_path: Path,
    source: str,
    expected: set[tuple[str, str]],
) -> None:
    held = package(tmp_path, {"m.py": source})

    assert census.constants(held) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("def f(x):\n    return x > 37\n", {("m.py", "f"): (37,)}),
        ("def f(x=77):\n    return x\n", {("m.py", "<module>"): (77,)}),
        ("@cache(maxsize=555)\ndef f(x):\n    return x\n", {("m.py", "<module>"): (555,)}),
        ("class C:\n    LIMIT = 99\n", {("m.py", "C"): (99,)}),
        (
            "def f(x: Annotated[int, 5]) -> Literal[6]:\n    return x\n",
            {("m.py", "<module>"): (5, 6)},
        ),
        ("class C(Base, width=8):\n    pass\n", {("m.py", "<module>"): (8,)}),
        ("LIMIT: Literal[9] = 7\n", {("m.py", "<module>"): (9,)}),
        ("LOW, high = 3, 4\n", {("m.py", "<module>"): (3, 4)}),
        ("match FLAG:\n    case _:\n        width = 3\n", {("m.py", "<module>"): (3,)}),
        ("class C:\n    def g(self):\n        return -2.5 + 8\n", {("m.py", "C.g"): (-2.5, 8)}),
        ("def f(x):\n    return x[3:5] + x[0] + x + 1 - 1\n", {("m.py", "f"): (3, 5)}),
        ("def f(x):\n    return x[:12] == x[12:] * 12\n", {("m.py", "f"): (12, 12, 12)}),
        (
            "LIMIT = 7\n\n\ndef f(x):\n    '''Holds 12 items.'''\n    return re.search(r'a{9}', x)\n",
            {},
        ),
    ],
)
def test_a_number_inside_code_counts_in_the_innermost_function_or_class_holding_it(
    tmp_path: Path,
    source: str,
    expected: dict[tuple[str, str], tuple[float, ...]],
) -> None:
    held = package(tmp_path, {"m.py": source})

    assert census.inline(held) == expected


def test_a_number_in_a_shipped_toml_file_counts_by_its_key_path_except_in_a_fitted_file(
    tmp_path: Path,
) -> None:
    held = package(
        tmp_path,
        {
            "a.toml": "name = 'x'\nflag = true\nlimit = 7\n[section]\nlow = 0.5\n[[rows]]\nscore = 3\n[[rows]]\nscore = 4\n",
            "classify/weights.toml": "version = 1\n[all]\nname = 0.5\n",
        },
    )

    assert census.data(held) == {
        ("a.toml", "limit"): [7],
        ("a.toml", "section.low"): [0.5],
        ("a.toml", "rows[].score"): [3, 4],
    }


def test_a_number_in_a_fit_script_counts_by_its_name(tmp_path: Path) -> None:
    (tmp_path / "fit.py").write_text(
        "ROUNDS = 200\nTARGET = ROOT / 'x'\nNAME = 'a'\n",
        encoding="utf-8",
    )

    assert census.script_constants("fit", scripts=tmp_path) == {("fit", "ROUNDS")}


def test_every_shipped_file_but_python_and_toml_is_a_file_to_list(tmp_path: Path) -> None:
    held = package(
        tmp_path,
        {
            "m.py": "",
            "a.toml": "",
            "data/names.tsv": "ana\t12\n",
            "py.typed": "",
            "__pycache__/m.txt": "",
        },
    )

    assert census.files(held) == {"data/names.tsv", "py.typed"}
