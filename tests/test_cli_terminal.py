"""`shtum scan` on a terminal draws a table and progress; piped it prints plain text and none."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from shtum.cli import main


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A working directory outside any git work tree holding one counted item and one reported."""

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    (tmp_path / "contact.txt").write_text("write to ada.berg@example.org\n", encoding="utf-8")
    (tmp_path / "found.txt").write_text("ssn 536-90-4417\n", encoding="utf-8")

    return tmp_path


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    """The command's exit code, standard output and standard error."""

    code = main(list(argv))
    captured = capsys.readouterr()

    return code, captured.out, captured.err


def items(out: str) -> list[tuple[str, str]]:
    """The (location, entity) pair of every row of a report, piped or drawn."""

    return re.findall(
        r"^\s*(\S+:\d+:\d+|\S+:\S+)\s+([a-z_]+)\s+\d\.\d\d\s",
        plain(out),
        re.MULTILINE,
    )


def plain(text: str) -> str:
    """The text without its terminal styling."""

    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)


class TestOnATerminal:
    def test_the_table_lists_the_items_the_piped_report_lists(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        piped = run(capsys, "scan", ".")
        monkeypatch.setenv("TTY_COMPATIBLE", "1")
        monkeypatch.setenv("COLUMNS", "200")
        drawn = run(capsys, "scan", ".")

        assert items(piped[1]) == [
            ("contact.txt:1:10", "email_address"),
            ("found.txt:1:5", "us_ssn"),
        ]
        assert items(drawn[1]) == items(piped[1])
        assert drawn[0] == piped[0] == 1
        assert drawn[1] != piped[1]

    def test_quiet_silences_the_progress_and_nothing_else(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("TTY_COMPATIBLE", "1")
        monkeypatch.setenv("COLUMNS", "200")
        shown = run(capsys, "scan", ".", "--workers", "2")
        quiet = run(capsys, "scan", ".", "--workers", "2", "-q")

        assert "2/2" in plain(shown[2])
        assert quiet[2] == ""
        assert quiet[:2] == shown[:2]

    def test_a_terminal_that_cannot_encode_the_excerpt_gets_it_escaped(self, folder: Path) -> None:
        script = "import sys\nfrom shtum.cli import main\nsys.exit(main(sys.argv[1:]))\n"
        result = subprocess.run(
            [sys.executable, "-c", script, "scan", "found.txt"],
            env={**os.environ, "TTY_COMPATIBLE": "1", "PYTHONIOENCODING": "latin-1"},
            capture_output=True,
            check=False,
        )

        assert result.returncode == 1
        assert b"53\\u2026(11 chars)" in result.stdout
