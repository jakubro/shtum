"""`shtum` on an error nothing handles: one masked line on stderr and exit 2, or its traceback."""

from __future__ import annotations

import random
import string
from pathlib import Path

import pytest

from shtum import Scanner
from shtum.cli import main
from tests.eval._bench import checksummed


def token() -> str:
    """A GitHub-shaped token whose checksum holds, built so no committed literal reads as one."""

    alphabet = string.ascii_letters + string.digits

    return checksummed("gh" + "p_", "".join(random.Random(3).choices(alphabet, k=30)))


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    """`shtum` run with `argv`: its exit code, its output and its errors."""

    code = main(list(argv))
    captured = capsys.readouterr()

    return code, captured.out, captured.err


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty working directory outside any git work tree."""

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))

    return tmp_path


class TestUnexpectedError:
    @pytest.mark.parametrize("workers", ["1", "2"])
    def test_an_error_nothing_handles_is_one_masked_line_and_exit_2(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
        workers: str,
    ) -> None:
        secret = token()
        (folder / "a.txt").write_text("one\n", encoding="utf-8")
        (folder / "b.txt").write_text("two\n", encoding="utf-8")

        def unreadable(path: Path, name: str) -> None:
            message = f"cannot read {secret}"

            raise RuntimeError(message)

        monkeypatch.setattr("shtum.cli._scanning.read", unreadable)

        code, out, err = run(capsys, "scan", ".", "--workers", workers)

        assert (code, out) == (2, "")
        assert err.startswith("shtum: error: ")
        assert err.count("\n") == 1
        assert secret not in err
        assert "ghp_\u2026(40 chars)" in err

    def test_debug_raises_it_instead(
        self,
        folder: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        (folder / "a.txt").write_text("one\n", encoding="utf-8")

        def unreadable(path: Path, name: str) -> None:
            message = "cannot read"

            raise RuntimeError(message)

        monkeypatch.setattr("shtum.cli._scanning.read", unreadable)

        with pytest.raises(RuntimeError, match="cannot read"):
            main(["--debug", "scan", "a.txt"])

    def test_an_error_whose_masking_fails_names_only_its_type(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        secret = token()
        (folder / "a.txt").write_text("one\n", encoding="utf-8")

        def unreadable(path: Path, name: str) -> None:
            message = f"cannot read {secret}"

            raise RuntimeError(message)

        def unmaskable(scanner: Scanner, text: str) -> str:
            raise ValueError(text)

        monkeypatch.setattr("shtum.cli._scanning.read", unreadable)
        monkeypatch.setattr("shtum.cli.redacted", unmaskable)

        assert run(capsys, "scan", "a.txt") == (2, "", "shtum: error: RuntimeError\n")
