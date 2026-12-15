"""`shtum scan` reports what files hold, by its threshold and allow file, and never a value."""

from __future__ import annotations

import json
import os
import random
import re
import string
import subprocess
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from shtum import Field, Scanner
from shtum.cli import main
from tests.eval._bench import checksummed


TOKEN_CHARS = string.ascii_letters + string.digits


def token(seed: int = 3) -> str:
    """A GitHub-shaped token whose checksum holds, built so no committed literal reads as one."""

    return checksummed("gh" + "p_", "".join(random.Random(seed).choices(TOKEN_CHARS, k=30)))


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    """`shtum` run with `argv`: its exit code, its output and its errors."""

    code = main(list(argv))
    captured = capsys.readouterr()

    return code, captured.out, captured.err


def rows(out: str) -> list[list[str]]:
    """The report table's rows without its header, each split into its cells."""

    return [re.split(r" {2,}", line) for line in out.splitlines()[1:-1]]


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty working directory outside any git work tree."""

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))

    return tmp_path


class TestFiles:
    def test_each_kind_of_file_gives_verdicts_or_findings(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "people.csv").write_text(
            "email,amount\nada.berg@example.org,12\nbram.ito@example.com,\n,7\n",
            encoding="utf-8",
        )
        (folder / "people.tsv").write_text(
            "email\tamount\nada.berg@example.org\t12\n",
            encoding="utf-8",
        )
        pq.write_table(
            pa.table({"email": ["c@example.org", "d@example.org"]}),
            folder / "t.parquet",
        )
        (folder / "users.json").write_text(
            json.dumps(
                {"users": [{"email": "a@example.org"}, {"email": "b@example.net", "x": None}]},
            ),
            encoding="utf-8",
        )
        (folder / "events.jsonl").write_text(
            '{"ip": "192.0.2.17"}\n\n{"ip": "198.51.100.4"}\n',
            encoding="utf-8",
        )
        (folder / "notes.txt").write_text(
            "first line\nZo\u00eb \U0001f30c " + token() + "\n",
            encoding="utf-8",
        )

        code, out, _ = run(capsys, "scan", ".")

        assert code == 1
        assert [(row[0], row[1]) for row in rows(out)] == [
            ("events.jsonl:ip", "ip_address"),
            ("notes.txt:2:7", "github_pat"),
            ("people.csv:email", "email_address"),
            ("people.tsv:email", "email_address"),
            ("t.parquet:email", "email_address"),
            ("users.json:users.email", "email_address"),
        ]

    def test_a_binary_file_and_text_that_is_not_utf8_are_skipped_and_counted(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "blob.bin").write_bytes(b"\x00\x01" + token().encode())
        (folder / "latin.txt").write_bytes("caf\u00e9 ".encode("latin-1") + token().encode())

        code, out, err = run(capsys, "scan", "blob.bin", "latin.txt")

        assert code == 2
        assert rows(out) == []
        assert "blob.bin" in err
        assert "latin.txt" in err

    def test_a_directory_is_walked_with_git_s_ignore_rules(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        subprocess.run(["git", "init", "-q", str(folder)], check=True)
        (folder / ".gitignore").write_text("secret.txt\nbuild/\n", encoding="utf-8")
        (folder / "deep" / "er").mkdir(parents=True)
        (folder / "build").mkdir()

        for path in ("secret.txt", "build/out.txt", "deep/er/found.txt"):
            (folder / path).write_text(f"key {token()}\n", encoding="utf-8")

        code, out, _ = run(capsys, "scan", ".")

        assert code == 1
        assert [row[0] for row in rows(out)] == ["deep/er/found.txt:1:5"]

    def test_a_folder_named_is_read_even_when_git_ignores_it(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        subprocess.run(["git", "init", "-q", str(folder)], check=True)
        (folder / ".gitignore").write_text("exports/\n*.log\n", encoding="utf-8")
        (folder / "exports" / "daily").mkdir(parents=True)
        (folder / "exports" / ".gitignore").write_text("skip.txt\n", encoding="utf-8")

        for path in ("exports/a.txt", "exports/daily/b.log", "exports/skip.txt"):
            (folder / path).write_text(f"key {token()}\n", encoding="utf-8")

        code, out, err = run(capsys, "scan", "exports")

        assert (code, err) == (1, "")
        assert [row[0] for row in rows(out)] == ["exports/a.txt:1:5", "exports/daily/b.log:1:5"]

    def test_a_folder_ignored_below_a_named_one_stays_unread(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        subprocess.run(["git", "init", "-q", str(folder)], check=True)
        (folder / ".gitignore").write_text("src/build/\n", encoding="utf-8")
        (folder / "src" / "build").mkdir(parents=True)

        for path in ("src/found.txt", "src/build/out.txt"):
            (folder / path).write_text(f"key {token()}\n", encoding="utf-8")

        code, out, _ = run(capsys, "scan", "src")

        assert code == 1
        assert [row[0] for row in rows(out)] == ["src/found.txt:1:5"]

    def test_outside_a_git_work_tree_every_file_but_git_s_own_is_read(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / ".git").mkdir()
        (folder / ".git" / "config.txt").write_text(f"key {token()}\n", encoding="utf-8")
        (folder / "a.txt").write_text(f"key {token()}\n", encoding="utf-8")

        code, out, _ = run(capsys, "scan", ".")

        assert code == 1
        assert [row[0] for row in rows(out)] == ["a.txt:1:5"]

    def test_every_cell_is_read_in_the_column_the_file_puts_it(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        split = token()[:18] + "\n" + token()[18:]
        (folder / "people.csv").write_text(
            "email,email,name,note\n"
            + "".join(f"{n}a@example.org,{n}b@example.org,P{n},x\u2028y\n" for n in range(4))
            + f'one@example.org,two@example.org,Q,"{split}",{token()}\n',
            encoding="utf-8",
        )
        (folder / "people.tsv").write_text(
            "name\tcontact\n" + "".join(f'"{n}\t{n}@example.org\n' for n in "abcd"),
            encoding="utf-8",
        )
        (folder / "events.jsonl").write_text(
            json.dumps({"ip": "192.0.2.17", "note": "a\u2028b"}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

        code, out, _ = run(capsys, "scan", ".")

        assert code == 1
        assert [(row[0], row[1]) for row in rows(out)] == [
            ("events.jsonl:ip", "ip_address"),
            ("people.csv:email", "email_address"),
            ("people.csv:email#2", "email_address"),
            ("people.csv:#5", "github_pat"),
            ("people.tsv:contact", "email_address"),
        ]

    def test_a_nested_repository_is_walked_with_its_own_ignore_rules(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        nested = folder / "vendor" / "lib"
        nested.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(folder)], check=True)
        subprocess.run(["git", "init", "-q", str(nested)], check=True)
        (nested / ".gitignore").write_text("skip.txt\n", encoding="utf-8")

        for name in ("found.txt", "skip.txt"):
            (nested / name).write_text(f"key {token()}\n", encoding="utf-8")

        (nested / "gone.txt").symlink_to(nested / "missing.txt")

        code, out, err = run(capsys, "scan", ".")

        assert code == 1
        assert [row[0] for row in rows(out)] == ["vendor/lib/found.txt:1:5"]
        assert err == ""

    def test_git_failing_inside_a_work_tree_warns_and_reads_every_file(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / ".git").write_text("gitdir: missing\n", encoding="utf-8")
        (folder / ".gitignore").write_text("found.txt\n", encoding="utf-8")
        (folder / "found.txt").write_text(f"key {token()}\n", encoding="utf-8")

        code, out, err = run(capsys, "scan", ".")

        assert code == 1
        assert [row[0] for row in rows(out)] == ["found.txt:1:5"]
        assert err.startswith("shtum: warning: .:")
        assert err.count("\n") == 1

    def test_outside_git_a_pipe_and_a_broken_link_are_passed_over(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        os.mkfifo(folder / "pipe")
        (folder / "gone.txt").symlink_to(folder / "missing.txt")
        (folder / "found.txt").write_text(f"key {token()}\n", encoding="utf-8")

        code, out, err = run(capsys, "scan", ".")

        assert code == 1
        assert [row[0] for row in rows(out)] == ["found.txt:1:5"]
        assert err == ""

    def test_a_file_git_lists_more_than_once_is_read_once(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        def git(*argv: str) -> None:
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(folder),
                    "-c",
                    "user.name=t",
                    "-c",
                    "user.email=t@example.org",
                    *argv,
                ],
                check=True,
                capture_output=True,
            )

        git("init", "-q", "-b", "main")
        (folder / "notes.txt").write_text("base\n", encoding="utf-8")
        git("add", ".")
        git("commit", "-qm", "base")
        git("checkout", "-qb", "side")
        (folder / "notes.txt").write_text(f"key {token()}\n", encoding="utf-8")
        git("commit", "-qam", "side")
        git("checkout", "-q", "main")
        (folder / "notes.txt").write_text("other\n", encoding="utf-8")
        git("commit", "-qam", "main")
        merged = subprocess.run(
            [
                "git",
                "-C",
                str(folder),
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@example.org",
                "merge",
                "-q",
                "side",
            ],
            check=False,
            capture_output=True,
        )

        assert merged.returncode == 1

        code, out, _ = run(capsys, "scan", ".")

        assert code == 1
        assert [row[0] for row in rows(out)] == ["notes.txt:4:5"]

    def test_names_made_for_unnamed_and_repeated_columns_never_merge_two(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        body = "".join(
            f"m{n}@example.org,+1 202 555 01{n:02d},{token(n)},{token(n + 10)}\n" for n in range(4)
        )
        (folder / "t.csv").write_text("a,a,a#2\n" + body, encoding="utf-8")

        code, out, _ = run(capsys, "scan", "t.csv")

        assert code == 1
        assert [(row[0], row[1]) for row in rows(out)] == [
            ("t.csv:a", "email_address"),
            ("t.csv:a#2#2", "phone_number"),
            ("t.csv:a#2", "github_pat"),
            ("t.csv:#4", "github_pat"),
        ]

    def test_a_cell_longer_than_csv_s_default_limit_is_read(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "t.csv").write_text(f"note,key\n{'x' * 200_000},{token()}\n", encoding="utf-8")

        code, out, err = run(capsys, "scan", "t.csv")

        assert (code, err) == (1, "")
        assert [row[0] for row in rows(out)] == ["t.csv:key"]


class TestExitCode:
    def test_a_clean_file_exits_zero_and_one_with_a_finding_one(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "clean.txt").write_text("nothing to see\n", encoding="utf-8")
        (folder / "found.txt").write_text(f"key {token()}\n", encoding="utf-8")

        assert run(capsys, "scan", "clean.txt")[0] == 0
        assert run(capsys, "scan", "found.txt")[0] == 1

    @pytest.mark.parametrize(
        ("name", "content"),
        [
            ("missing.txt", None),
            ("broken.json", '{"email": '),
            ("broken.jsonl", '{"ip": "192.0.2.17"}\n{'),
        ],
    )
    def test_a_file_that_cannot_be_read_exits_two_and_says_why(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        name: str,
        content: str | None,
    ) -> None:
        if content is not None:
            (folder / name).write_text(content, encoding="utf-8")

        (folder / "found.txt").write_text(f"key {token()}\n", encoding="utf-8")
        code, out, err = run(capsys, "scan", name, "found.txt")

        assert code == 2
        assert name in err
        assert [row[0] for row in rows(out)] == ["found.txt:1:5"]

    def test_a_folder_holding_no_file_exits_two_and_says_why(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "empty").mkdir()

        code, out, err = run(capsys, "scan", "empty")

        assert code == 2
        assert rows(out) == []
        assert "empty" in err

    def test_a_path_giving_nothing_beside_a_file_read_still_exits_two(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        subprocess.run(["git", "init", "-q", str(folder)], check=True)
        (folder / ".gitignore").write_text("*.bin\n", encoding="utf-8")
        (folder / "a.txt").write_text(f"key {token()}\n", encoding="utf-8")
        (folder / "skipped").mkdir()
        (folder / "skipped" / "only.bin").write_bytes(b"\x00" + token().encode())
        (folder / "raw").mkdir()
        (folder / "raw" / "blob.dat").write_bytes(b"\x00" + token().encode())

        code, out, err = run(capsys, "scan", "a.txt", "skipped", "raw")

        assert code == 2
        assert [row[0] for row in rows(out)] == ["a.txt:1:5"]
        assert "skipped" in err
        assert "raw" in err

    def test_parquet_without_its_extra_names_it(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        pq.write_table(pa.table({"email": ["c@example.org"]}), folder / "t.parquet")
        monkeypatch.setitem(sys.modules, "pyarrow.parquet", None)

        code, _, err = run(capsys, "scan", "t.parquet")

        assert code == 2
        assert "t.parquet" in err
        assert "shtum[parquet]" in err

    def test_json_nested_beyond_python_s_depth_exits_two(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "deep.json").write_text("[" * 100_000 + "]" * 100_000, encoding="utf-8")

        code, _, err = run(capsys, "scan", "deep.json")

        assert code == 2
        assert "deep.json" in err

    def test_an_error_naming_a_value_shows_it_masked(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        secret = token()
        names = [secret, secret]
        table = pa.Table.from_arrays(
            [pa.array(["a@example.org"]), pa.array(["b@example.org"])],
            names=names,
        )
        pq.write_table(table, folder / "t.parquet")

        code, _, err = run(capsys, "scan", "t.parquet")

        assert code == 2
        assert secret not in err
        assert "ghp_\u2026(40 chars)" in err


class TestThreshold:
    def test_only_what_scores_at_or_above_the_threshold_counts(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "found.txt").write_text(f"key {token()}\n", encoding="utf-8")

        assert [
            row[2] for row in rows(run(capsys, "scan", "found.txt", "--threshold", "0.95")[1])
        ] == [
            "0.95",
        ]
        assert run(capsys, "scan", "found.txt", "--threshold", "0.96")[0] == 0

    def test_a_verdict_scoring_exactly_the_threshold_counts(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        notes = ("+1 202 555 0142", "+1 312 555 0199", "call me later")
        (folder / "people.csv").write_text("\n".join(("notes", *notes)) + "\n", encoding="utf-8")
        score = Scanner().classify([Field(("people", "notes"), notes)])[0].score

        assert 0.5 < score < 1
        assert run(capsys, "scan", "people.csv", "--threshold", repr(score))[0] == 1
        assert run(capsys, "scan", "people.csv", "--threshold", repr(score + 1e-9))[0] == 0

    def test_the_default_threshold_leaves_a_random_looking_string_out(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "found.txt").write_text(f"value {token()[4:]}\n", encoding="utf-8")

        assert run(capsys, "scan", "found.txt")[0] == 0
        assert run(capsys, "scan", "found.txt", "--threshold", "0.4")[0] == 1

    @pytest.mark.parametrize("threshold", ["1.5", "-0.1", "high", "nan"])
    def test_a_threshold_outside_zero_to_one_is_refused(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        threshold: str,
    ) -> None:
        code, out, err = run(capsys, "scan", ".", "--threshold", threshold)

        assert (code, out) == (2, "")
        assert "--threshold" in err
        assert threshold in err


class TestWorkers:
    def test_the_report_is_the_same_with_one_worker_and_with_several(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "people.csv").write_text(
            "email,amount\nada.berg@example.org,12\nbram.ito@example.com,\n",
            encoding="utf-8",
        )
        (folder / "events.jsonl").write_text('{"ip": "192.0.2.17"}\n', encoding="utf-8")
        (folder / "notes.txt").write_text(f"first line\n{token()}\n", encoding="utf-8")
        (folder / "more.txt").write_text(f"key {token(5)}\n", encoding="utf-8")
        (folder / "blob.bin").write_bytes(b"\x00\x01")
        (folder / "broken.json").write_text('{"email": ', encoding="utf-8")

        for fmt in ("text", "sarif"):
            alone = run(capsys, "scan", ".", "--format", fmt, "--workers", "1")
            several = run(capsys, "scan", ".", "--format", fmt, "--workers", "4")

            assert several == alone

        assert alone[0] == 2
        assert "broken.json" in alone[2]
        assert len(json.loads(alone[1])["runs"][0]["results"]) >= 4

    @pytest.mark.parametrize("count", ["0", "-1", "many"])
    def test_a_worker_count_below_one_is_refused(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        count: str,
    ) -> None:
        (folder / "clean.txt").write_text("nothing to see\n", encoding="utf-8")

        assert run(capsys, "scan", "clean.txt", "--workers", "1")[0] == 0

        code, out, err = run(capsys, "scan", ".", "--workers", count)

        assert (code, out) == (2, "")
        assert "--workers" in err
        assert count in err


class TestAllowFile:
    def test_an_accepted_field_or_path_no_longer_fails_the_run_and_is_reported_accepted(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "data").mkdir()
        (folder / "data" / "people.csv").write_text(
            "email,phone\nada.berg@example.org,+1 202 555 0142\nbo.ito@example.com,+1 202 555 0177\n",
            encoding="utf-8",
        )
        (folder / "data" / "found.txt").write_text(f"key {token()}\n", encoding="utf-8")
        (folder / ".shtum-allow").write_text(
            "# fixtures checked by hand\ndata/*.csv:email\n\ndata/found.txt\n",
            encoding="utf-8",
        )

        code, out, _ = run(capsys, "scan", "data")

        assert code == 1
        assert [(row[0], row[-1]) for row in rows(out)] == [
            ("data/found.txt:1:5", "accepted"),
            ("data/people.csv:email", "accepted"),
            ("data/people.csv:phone", "counted"),
        ]

        (folder / ".shtum-allow").write_text("data/*\n", encoding="utf-8")

        assert run(capsys, "scan", "data")[0] == 0

    def test_an_allow_file_named_on_the_command_line_is_read_instead(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "found.txt").write_text(f"key {token()}\n", encoding="utf-8")
        (folder / ".shtum-allow").write_text("found.txt\n", encoding="utf-8")
        (folder / "ci-allow").write_text("other.txt\n", encoding="utf-8")

        assert run(capsys, "scan", "found.txt")[0] == 0
        assert run(capsys, "scan", "found.txt", "--allow", "ci-allow")[0] == 1

        code, _, err = run(capsys, "scan", "found.txt", "--allow", "absent")

        assert code == 2
        assert "absent" in err


class TestNeverPrintsAValue:
    @pytest.mark.parametrize("output", ["text", "sarif"])
    def test_a_credential_shows_its_entity_location_and_a_masked_excerpt(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        output: str,
    ) -> None:
        secret = token()
        (folder / "found.txt").write_text(f"key {secret}\nssn 536-90-4417\n", encoding="utf-8")
        (folder / "people.csv").write_text(f"api_token\n{secret}\n{token(4)}\n", encoding="utf-8")

        code, out, err = run(capsys, "scan", ".", "--format", output)

        assert code == 1
        assert secret not in out + err
        assert secret[4:12] not in out + err
        assert "536-90-4417" not in out + err
        assert "ghp_\u2026(40 chars)" in out
        assert "53\u2026(11 chars)" in out

    def test_a_short_value_shows_a_quarter_of_its_characters_at_most(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / ".shtum-allow").write_text("", encoding="utf-8")
        (folder / "found.txt").write_text("ip 10.0.0.1 and 1.2.3.4\n", encoding="utf-8")

        out = run(capsys, "scan", "found.txt")[1]

        assert [row[3] for row in rows(out)] == ["10\u2026(8 chars)", "1\u2026(7 chars)"]

    @pytest.mark.parametrize("output", ["text", "sarif"])
    def test_a_field_name_holding_a_value_is_masked(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        output: str,
    ) -> None:
        secret, other = token(), token(4)
        (folder / "export.csv").write_text(
            f"{secret},{other}\n{token(5)},{token(6)}\n",
            encoding="utf-8",
        )
        (folder / "map.json").write_text(
            json.dumps({"tokens": {secret: ["ada@example.org", "bo@example.org"]}}),
            encoding="utf-8",
        )

        code, out, err = run(capsys, "scan", ".", "--format", output)

        assert code == 1
        assert secret not in out + err
        assert other not in out + err
        assert "tokens.ghp_\u2026(40 chars)" in out


class TestNames:
    def test_a_header_row_of_tokens_fails_the_run_and_shows_each_masked(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        secret, other = token(), token(4)
        (folder / "export.csv").write_text(f"{secret},{other}\n", encoding="utf-8")

        code, out, err = run(capsys, "scan", "export.csv")

        assert code == 1
        assert secret not in out + err
        assert other not in out + err
        assert [(row[0], row[1], row[3], row[4]) for row in rows(out)] == [
            ("export.csv:ghp_\u2026(40 chars)", "github_pat", "ghp_\u2026(40 chars)", "counted"),
            ("export.csv:ghp_\u2026(40 chars)", "github_pat", "ghp_\u2026(40 chars)", "counted"),
        ]

    def test_a_name_scoring_under_the_threshold_is_masked_but_not_counted(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        random_looking = token()[4:]
        (folder / "people.csv").write_text(
            f"{random_looking}\n+1 202 555 0142\n+1 312 555 0199\n",
            encoding="utf-8",
        )

        code, out, err = run(capsys, "scan", "people.csv")

        assert code == 1
        assert random_looking not in out + err
        assert [(row[0], row[1]) for row in rows(out)] == [
            (f"people.csv:{random_looking[:4]}\u2026(36 chars)", "phone_number"),
        ]
        assert [
            row[1] for row in rows(run(capsys, "scan", "people.csv", "--threshold", "0.3")[1])
        ] == [
            "phone_number",
            "secret",
        ]

    def test_an_allow_line_naming_the_masked_name_accepts_it(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "export.csv").write_text(f"{token()}\n", encoding="utf-8")
        (folder / ".shtum-allow").write_text("export.csv:ghp_*\n", encoding="utf-8")

        code, out, _ = run(capsys, "scan", "export.csv")

        assert code == 0
        assert [row[-1] for row in rows(out)] == ["accepted"]


class TestLeaks:
    @staticmethod
    def crm(folder: Path) -> None:
        """A CSV whose `notes` column holds one invented social security number among fifty rows."""

        rows = [f"{n},called back about order {n}" for n in range(49)]
        rows.append("49,customer gave ssn 536-90-4417 over the phone")
        (folder / "crm.csv").write_text("id,notes\n" + "\n".join(rows) + "\n", encoding="utf-8")

    def test_a_column_s_leak_is_an_item_at_the_field_and_fails_the_run(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        self.crm(folder)

        code, out, _ = run(capsys, "scan", "crm.csv")

        assert code == 1
        assert rows(out) == [["crm.csv:notes", "us_ssn", "0.80", "in 1 value", "counted"]]
        assert "536" not in out

    def test_an_allow_line_naming_the_field_accepts_its_leak(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        self.crm(folder)
        (folder / ".shtum-allow").write_text("crm.csv:notes\n", encoding="utf-8")

        code, out, _ = run(capsys, "scan", "crm.csv")

        assert code == 0
        assert [row[-1] for row in rows(out)] == ["accepted"]


class TestSpecialUse:
    VALUES = "listen on 127.0.0.1:8080\nmail alice@example.com\ncard 4111 1111 1111 1111\n"

    def test_special_use_values_are_reported_and_a_public_address_counted(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "notes.txt").write_text(self.VALUES + "resolve via 8.8.8.8\n", encoding="utf-8")

        code, out, _ = run(capsys, "scan", "notes.txt")

        assert code == 1
        assert [(row[1], row[-1]) for row in rows(out)] == [
            ("ip_address", "reported"),
            ("email_address", "reported"),
            ("payment_card_number", "reported"),
            ("ip_address", "counted"),
        ]

    @pytest.mark.parametrize("threshold", ["0.5", "0"])
    def test_a_file_of_special_use_values_alone_passes_at_any_threshold(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        threshold: str,
    ) -> None:
        (folder / "notes.txt").write_text(self.VALUES, encoding="utf-8")

        code, out, _ = run(capsys, "scan", "notes.txt", "--threshold", threshold)

        assert code == 0
        assert {row[-1] for row in rows(out)} == {"reported"}

    def test_a_field_of_special_use_values_is_reported_and_a_mixed_one_counted(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "hosts.csv").write_text(
            "local,remote\n127.0.0.1,127.0.0.1\n127.0.0.2,8.8.8.8\n10.0.0.8,9.9.9.9\n",
            encoding="utf-8",
        )

        code, out, _ = run(capsys, "scan", "hosts.csv")

        assert code == 1
        assert [(row[0], row[-1]) for row in rows(out)] == [
            ("hosts.csv:local", "reported"),
            ("hosts.csv:remote", "counted"),
        ]

    def test_a_made_up_token_failing_its_checksum_is_reported_and_passes_the_run(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        made_up = "gh" + "p_" + "".join(random.Random(9).choices(TOKEN_CHARS, k=36))
        (folder / "fixture.py").write_text(f'TOKEN = "{made_up}"\n', encoding="utf-8")

        code, out, _ = run(capsys, "scan", "fixture.py")

        assert code == 0
        assert [(row[1], row[-1]) for row in rows(out)] == [("github_pat", "reported")]


class TestSarif:
    def test_findings_and_verdicts_are_located_and_accepted_ones_suppressed(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "my notes.txt").write_text(f"one\nZo\u00eb {token()}\n", encoding="utf-8")
        (folder / "people.csv").write_text("email\nada.berg@example.org\n", encoding="utf-8")
        (folder / ".shtum-allow").write_text("people.csv:email\n", encoding="utf-8")
        (folder / "net.txt").write_text("resolve via 127.0.0.1\n", encoding="utf-8")

        code, out, _ = run(capsys, "scan", ".", "--format", "sarif")
        log = json.loads(out)
        results = log["runs"][0]["results"]

        assert code == 1
        assert log["version"] == "2.1.0"
        assert log["runs"][0]["columnKind"] == "unicodeCodePoints"
        assert [
            (
                r["ruleId"],
                r["locations"][0]["physicalLocation"]["artifactLocation"]["uri"],
                r["locations"][0]["physicalLocation"]["region"],
                [
                    loc["fullyQualifiedName"]
                    for loc in r["locations"][0].get("logicalLocations", [])
                ],
                "suppressions" in r,
            )
            for r in results
        ] == [
            ("github_pat", "my%20notes.txt", {"startLine": 2, "startColumn": 5}, [], False),
            ("ip_address", "net.txt", {"startLine": 1, "startColumn": 13}, [], False),
            ("email_address", "people.csv", {"startLine": 1}, ["email"], True),
        ]
        assert [r["level"] for r in results if r["ruleId"] == "ip_address"] == ["note"]


class TestRepeatedKeys:
    @pytest.mark.parametrize("name", ["r.json", "r.jsonl"])
    def test_every_value_of_a_repeated_key_is_read(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
        name: str,
    ) -> None:
        (folder / name).write_text(f'{{"k": "{token()}", "k": "plain"}}\n', encoding="utf-8")

        code, out, _ = run(capsys, "scan", name)

        assert code == 1
        assert [(row[0], row[1]) for row in rows(out)] == [(f"{name}:k", "github_pat")]


class TestEncodings:
    @pytest.mark.parametrize("output", ["text", "sarif"])
    def test_a_stream_that_cannot_encode_the_report_gets_it_escaped(
        self,
        folder: Path,
        output: str,
    ) -> None:
        (folder / "found.txt").write_text(f"key {token()}\n", encoding="utf-8")
        script = "import sys\nfrom shtum.cli import main\nsys.exit(main(sys.argv[1:]))\n"
        result = subprocess.run(
            [sys.executable, "-c", script, "scan", "found.txt", "--format", output],
            env={**os.environ, "PYTHONIOENCODING": "latin-1"},
            capture_output=True,
            check=False,
        )
        out = result.stdout.decode("latin-1")

        assert (result.returncode, result.stderr) == (1, b"")

        if output == "text":
            assert [row[3] for row in rows(out)] == ["ghp_\\u2026(40 chars)"]
        else:
            (found,) = json.loads(out)["runs"][0]["results"]

            assert found["message"]["text"].endswith(": ghp_\u2026(40 chars)")


class TestEachFileOnce:
    def test_overlapping_paths_read_and_count_a_file_once(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "data").mkdir()
        (folder / "data" / "found.txt").write_text(f"key {token()}\n", encoding="utf-8")

        code, out, _ = run(capsys, "scan", "data", ".")

        assert code == 1
        assert [row[0] for row in rows(out)] == ["data/found.txt:1:5"]

    def test_a_file_reached_through_a_link_is_read_once_by_the_path_given_first(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "real.txt").write_text(f"key {token()}\n", encoding="utf-8")
        (folder / "link.txt").symlink_to(folder / "real.txt")

        out = run(capsys, "scan", "link.txt", "real.txt")[1]

        assert [row[0] for row in rows(out)] == ["link.txt:1:5"]

    def test_files_named_come_first_in_the_order_given_then_walked_ones(
        self,
        folder: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (folder / "data").mkdir()

        for path in ("a.txt", "data/b.txt", "data/c.txt"):
            (folder / path).write_text(f"key {token()}\n", encoding="utf-8")

        out = run(capsys, "scan", ".", "data/c.txt", "a.txt")[1]

        assert [row[0] for row in rows(out)] == ["data/c.txt:1:5", "a.txt:1:5", "data/b.txt:1:5"]
