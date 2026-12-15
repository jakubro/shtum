"""`shtum scan` reads a `.shtum.toml`: found and trusted, named, or ignored, and what it runs."""

from __future__ import annotations

import hashlib
import json
import multiprocessing
import random
import re
import string
import sys
from pathlib import Path
from typing import Any

import pytest
from gliner import GLiNER

from shtum.cli import main
from tests.test_llm import Stub, emails, phones


pytestmark = pytest.mark.allow_hosts(["127.0.0.1", "::1"])

LOYALTY = '''\
"""A detector of your own: loyalty card numbers, found only in the process that built it."""

import os
import re

from shtum import Finding


class LoyaltyCards:
    name = "loyalty"
    entities = frozenset({"loyalty_number"})

    def __init__(self, prefix, score=0.9):
        self._pattern = re.compile(prefix + r"\\d{6}")
        self._score = score
        self._built_in = os.getpid()

    def detect(self, texts):
        if os.getpid() != self._built_in:
            return [[] for _ in texts]

        return [
            [
                Finding("loyalty_number", m.start(), m.end(), self._score, "loyalty")
                for m in self._pattern.finditer(text)
            ]
            for text in texts
        ]


class GoldCards(LoyaltyCards):
    name = "gold"
    entities = frozenset({"gold_number"})
'''
ENTITY = '[entities]\nloyalty_number = ["personal"]\n'
OWN = ENTITY + '[[detectors]]\nuse = "loyalty_probe:LoyaltyCards"\nprefix = "LC"\n'
CARD = "Card LC123456 on file.\n"
PROVIDER_KEY = (
    "f" + "w_" + "".join(random.Random(5).choices(string.ascii_letters + string.digits, k=24))
)


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    """`shtum` run with `argv`: its exit code, its output and its errors."""

    code = main(list(argv))
    captured = capsys.readouterr()

    return code, captured.out, captured.err


def rows(out: str) -> list[list[str]]:
    """The report table's rows without its header and summary line, each split into its cells."""

    return [re.split(r" {2,}", line) for line in out.splitlines()[1:-1]]


def entities(out: str) -> set[str]:
    """The entity of each row of the report."""

    return {row[1] for row in rows(out)}


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository folder holding the config, with the working directory in `sub` below it."""

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    (tmp_path / "repo" / "sub").mkdir(parents=True)
    monkeypatch.chdir(tmp_path / "repo" / "sub")

    return tmp_path / "repo"


@pytest.fixture
def loyalty(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An importable module of your own holding a detector."""

    (tmp_path / "code").mkdir()
    (tmp_path / "code" / "loyalty_probe.py").write_text(LOYALTY, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path / "code"))
    monkeypatch.delitem(sys.modules, "loyalty_probe", raising=False)


class TestTrust:
    @pytest.mark.parametrize("how", ["never", "edited", "moved", "revoked"])
    @pytest.mark.usefixtures("loyalty")
    def test_a_discovered_config_untrusted_or_changed_refuses_before_reading_a_file(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
        how: str,
    ) -> None:
        config = repo / ".shtum.toml"
        config.write_text(OWN, encoding="utf-8")
        (repo / "sub" / "card.txt").write_text(CARD, encoding="utf-8")

        if how != "never":
            assert run(capsys, "trust")[0] == 0

        if how == "edited":
            config.write_text(OWN + "\n", encoding="utf-8")
        elif how == "moved":
            (repo / "moved").mkdir()
            (repo / "moved" / ".shtum.toml").write_bytes(config.read_bytes())
            (repo / "moved" / "card.txt").write_text(CARD, encoding="utf-8")
            config.unlink()
            monkeypatch.chdir(repo / "moved")
        elif how == "revoked":
            assert run(capsys, "trust", "--revoke")[0] == 0

        code, out, err = run(capsys, "scan", ".")

        assert (code, out) == (2, "")
        assert ".shtum.toml" in err
        assert ("changed" in err) == (how == "edited")
        assert all(remedy in err for remedy in ("shtum trust", "--config", "--no-config"))

    @pytest.mark.usefixtures("loyalty")
    def test_a_trusted_config_applies_and_trust_prints_its_fingerprint_and_what_it_runs(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        text = OWN + 'language = "en"\n[[detectors]]\nuse = "people"\n'
        text = 'threshold = 0.4\nlanguage = ["en", "de"]\n' + text.replace('language = "en"\n', "")
        (repo / ".shtum.toml").write_text(text, encoding="utf-8")
        (repo / "sub" / "card.txt").write_text(CARD, encoding="utf-8")
        digest = hashlib.sha256(text.encode()).hexdigest()

        code, out, _ = run(capsys, "trust")

        assert code == 0
        assert digest in out
        assert all(word in out for word in ("loyalty_probe:LoyaltyCards", "people", "0.4", "de"))

        code, out, _ = run(capsys, "scan", ".")

        assert (code, entities(out)) == (1, {"loyalty_number"})
        assert out.splitlines()[-1].endswith("; config ../.shtum.toml (trusted)")

    def test_trusting_an_invalid_config_records_nothing_and_lists_every_problem(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
        tmp_path: Path,
    ) -> None:
        (repo / ".shtum.toml").write_text(
            'bogus = 1\n[entities]\nloyalty_number = ["nobody"]\n',
            encoding="utf-8",
        )
        (repo / "other.toml").write_text("", encoding="utf-8")

        code, out, err = run(capsys, "trust")
        elsewhere = run(capsys, "trust", "../other.toml")

        assert (code, out) == (2, "")
        assert "bogus" in err
        assert "entities.loyalty_number" in err
        assert elsewhere[:2] == (2, "")
        assert "other.toml" in elsewhere[2]
        assert not (tmp_path / "state").exists()
        assert run(capsys, "scan", ".")[0] == 2

    @pytest.mark.usefixtures("loyalty")
    def test_a_named_config_needs_no_trust_and_no_config_ignores_every_config(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (repo / ".shtum.toml").write_text(OWN, encoding="utf-8")
        (repo / "sub" / "card.txt").write_text(CARD, encoding="utf-8")

        named = run(capsys, "scan", "card.txt", "--config", "../.shtum.toml")
        ignored = run(capsys, "scan", "card.txt", "--no-config")
        both = run(capsys, "scan", "card.txt", "--config", "../.shtum.toml", "--no-config")

        assert (named[0], entities(named[1])) == (1, {"loyalty_number"})
        assert named[1].splitlines()[-1].endswith("; config ../.shtum.toml (named)")
        assert (ignored[0], entities(ignored[1])) == (0, set())
        assert both[0] == 2
        assert "--no-config" in both[2]


class TestWhatItRuns:
    @pytest.mark.usefixtures("loyalty")
    def test_an_entity_and_a_detector_of_your_own_are_reported_and_the_entity_is_required(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (repo / "sub" / "card.txt").write_text(CARD, encoding="utf-8")
        (repo / "own.toml").write_text(OWN, encoding="utf-8")
        (repo / "bare.toml").write_text("bogus = 1\n" + OWN.replace(ENTITY, ""), encoding="utf-8")

        code, out, _ = run(capsys, "scan", "card.txt", "--config", "../own.toml")

        assert (code, rows(out)[0][:2]) == (1, ["card.txt:1:6", "loyalty_number"])

        code, out, err = run(capsys, "scan", "card.txt", "--config", "../bare.toml")

        assert (code, out) == (2, "")
        assert [line.split(": ")[1:3] for line in err.splitlines()] == [
            ["../bare.toml", "bogus"],
            ["../bare.toml", "detectors[0].use"],
        ]
        assert "loyalty_number" in err

    @pytest.mark.parametrize(
        ("use", "text", "found"),
        [
            ("people", "Sent to Bram Okafor yesterday.", "person_name"),
            ("presidio", "NHS number 943 476 5919 on the form.", "health_insurance_number"),
            ("ner", "Patient Bram Okafor was diagnosed with diabetes last week.", "health"),
            ("kingfisher", PROVIDER_KEY, "credential"),
        ],
    )
    def test_each_opt_in_detector_adds_what_the_built_in_set_misses(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
        use: str,
        text: str,
        found: str,
    ) -> None:
        (repo / "sub" / "note.txt").write_text(text + "\n", encoding="utf-8")
        (repo / "c.toml").write_text(f'[[detectors]]\nuse = "{use}"\n', encoding="utf-8")

        plain = run(capsys, "scan", "note.txt", "--no-config")
        added = run(capsys, "scan", "note.txt", "--config", "../c.toml")

        new = entities(added[1]) - entities(plain[1])

        assert [entity for entity in new if re.fullmatch(found, entity)]

    def test_the_sarif_report_lists_each_added_detector_and_the_adjudicator(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (repo / "sub" / "note.txt").write_text("nothing here\n", encoding="utf-8")
        (repo / "c.toml").write_text(
            '[[detectors]]\nuse = "kingfisher"\n[[detectors]]\nuse = "people"\n'
            '[adjudicator]\nuse = "llm"\nurl = "http://127.0.0.1:9/v1"\n',
            encoding="utf-8",
        )

        _, out, _ = run(capsys, "scan", "note.txt", "--config", "../c.toml", "--format", "sarif")
        extensions = json.loads(out)["runs"][0]["tool"]["extensions"]

        assert [(e["name"], e["properties"]["role"]) for e in extensions] == [
            ("kingfisher", "detector"),
            ("people", "detector"),
            ("llm", "adjudicator"),
        ]

    def test_language_packs_resolve_against_the_configs_folder_from_any_folder(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        (repo / "packs").mkdir()
        (repo / "packs" / "xx.toml").write_text(
            'language = "xx"\n[[rules]]\nentity = "username"\ntier = "strong"\n'
            'tokens = ["kontonavn"]\n',
            encoding="utf-8",
        )
        (repo / ".shtum.toml").write_text(
            'language = ["en", "de", "packs/xx.toml"]\n',
            encoding="utf-8",
        )
        (tmp_path / "elsewhere").mkdir()
        (tmp_path / "elsewhere" / "accounts.csv").write_text(
            "Vorname,kontonavn\nAnna,quokka_a\nJonas,quokka_b\nPetra,quokka_c\n",
            encoding="utf-8",
        )
        monkeypatch.chdir(tmp_path / "elsewhere")

        plain = run(capsys, "scan", "accounts.csv", "--no-config")
        packed = run(capsys, "scan", "accounts.csv", "--config", str(repo / ".shtum.toml"))

        assert entities(plain[1]) == set()
        assert {(row[0], row[1]) for row in rows(packed[1])} == {
            ("accounts.csv:Vorname", "person_name"),
            ("accounts.csv:kontonavn", "username"),
        }

    @pytest.mark.parametrize(
        ("in_file", "flag", "score", "counted"),
        [("0.8", None, "0.7", False), ("0.8", "0.6", "0.7", True), ("0", None, "0.3", True)],
    )
    @pytest.mark.usefixtures("loyalty")
    def test_the_configs_threshold_applies_unless_the_flag_names_one(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
        in_file: str,
        flag: str | None,
        score: str,
        counted: bool,
    ) -> None:
        (repo / "sub" / "card.txt").write_text(CARD, encoding="utf-8")
        (repo / "c.toml").write_text(
            f"threshold = {in_file}\n"
            + OWN.replace('prefix = "LC"', f'prefix = "LC"\nscore = {score}'),
            encoding="utf-8",
        )

        code, out, _ = run(
            capsys,
            "scan",
            "card.txt",
            "--config",
            "../c.toml",
            *(["--threshold", flag] if flag else []),
        )

        assert (code, "loyalty_number" in out) == (int(counted), counted)

    @pytest.mark.parametrize(
        ("config_allow", "beside", "flag", "status"),
        [
            (None, "sub/card.txt\n", None, "accepted"),
            ("ci/allow.txt", "", None, "accepted"),
            ("ci/allow.txt", "", "empty.txt", "counted"),
        ],
    )
    @pytest.mark.usefixtures("loyalty")
    def test_the_allow_file_is_the_flags_then_the_configs_then_the_one_beside_the_config(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
        config_allow: str | None,
        beside: str,
        flag: str | None,
        status: str,
    ) -> None:
        (repo / "sub" / "card.txt").write_text(CARD, encoding="utf-8")
        (repo / "sub" / "empty.txt").write_text("", encoding="utf-8")
        (repo / "ci").mkdir()
        (repo / "ci" / "allow.txt").write_text("sub/card.txt\n", encoding="utf-8")
        (repo / ".shtum-allow").write_text(beside, encoding="utf-8")
        allow = "" if config_allow is None else f'allow = "{config_allow}"\n'
        (repo / "c.toml").write_text(allow + OWN, encoding="utf-8")

        _, out, _ = run(
            capsys,
            "scan",
            "card.txt",
            "--config",
            "../c.toml",
            *(["--allow", flag] if flag else []),
        )

        assert [row[-1] for row in rows(out) if row[1] == "loyalty_number"] == [status]

    @pytest.mark.parametrize(
        ("answer", "asked", "unanswered"),
        [
            (json.dumps({"entity": "email_address"}), 1, 0),
            ("not json", 1, 1),
        ],
    )
    def test_the_footer_counts_the_fields_the_adjudicator_was_asked_and_left_unanswered(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
        answer: str,
        asked: int,
        unanswered: int,
    ) -> None:
        server = Stub(lambda body: answer)
        (repo / "c.toml").write_text(
            f'[adjudicator]\nuse = "llm"\nurl = "{server.url}"\n',
            encoding="utf-8",
        )
        columns = (emails(8), (*emails(6), "", ""), (*phones(5), "", "", ""))
        lines = ["email,phone,mobile", *(",".join(cells) for cells in zip(*columns, strict=True))]
        (repo / "sub" / "people.csv").write_text("\n".join(lines), encoding="utf-8")

        try:
            _, out, _ = run(capsys, "scan", "people.csv", "--config", "../c.toml")
        finally:
            server.close()

        expected = f"adjudicator llm asked {asked} field, {unanswered} left unanswered"

        assert out.splitlines()[-1].endswith("; " + expected)

    def test_a_config_adding_ner_without_the_extra_or_the_model_exits_two_naming_the_remedy(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        (repo / "sub" / "note.txt").write_text("nothing here\n", encoding="utf-8")
        (repo / "c.toml").write_text('[[detectors]]\nuse = "ner"\n', encoding="utf-8")
        monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "empty-cache"))

        without_model = run(capsys, "scan", "note.txt", "--config", "../c.toml")

        monkeypatch.setitem(sys.modules, "gliner", None)

        without_extra = run(capsys, "scan", "note.txt", "--config", "../c.toml")

        assert (without_model[:2], without_extra[:2]) == ((2, ""), (2, ""))
        assert "python -m shtum.extras.ner" in without_model[2]
        assert "shtum[ner]" in without_extra[2]


class TestWorkers:
    @pytest.mark.usefixtures("loyalty")
    def test_the_report_is_the_same_with_one_worker_several_and_spawned_workers(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        (repo / "c.toml").write_text(OWN, encoding="utf-8")

        for number in range(4):
            (repo / "sub" / f"card{number}.txt").write_text(
                f"{CARD}Card LC00000{number} again.\n",
                encoding="utf-8",
            )

        argv = ("scan", ".", "--config", "../c.toml", "--format", "sarif")
        alone = run(capsys, *argv, "--workers", "1")
        forked = run(capsys, *argv, "--workers", "4")
        monkeypatch.setattr(multiprocessing, "get_all_start_methods", lambda: ["spawn"])
        spawned = run(capsys, *argv, "--workers", "4")

        assert alone[0] == 1
        assert len(json.loads(alone[1])["runs"][0]["results"]) == 8
        assert forked == alone
        assert spawned == alone

    @pytest.mark.parametrize(
        ("workers", "text", "code", "loads"),
        [
            ("2", "ref 1001", 0, 0),
            ("1", "Maria Lopez moved to Elm Street last spring.", 1, 1),
        ],
    )
    def test_the_command_reads_the_ner_model_only_when_it_scans_a_text_that_reaches_it(
        self,
        repo: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
        workers: str,
        text: str,
        code: int,
        loads: int,
    ) -> None:
        (repo / "c.toml").write_text('[[detectors]]\nuse = "ner"\n', encoding="utf-8")

        for name in ("one.txt", "two.txt"):
            (repo / "sub" / name).write_text(text + "\n", encoding="utf-8")

        read: list[str] = []
        original = GLiNER.from_pretrained

        def spy(path: str, **kwargs: Any) -> object:
            read.append("read")

            return original(path, **kwargs)

        monkeypatch.setattr(GLiNER, "from_pretrained", spy)

        result = run(capsys, "scan", ".", "--config", "../c.toml", "--workers", workers)

        assert (result[0], len(read)) == (code, loads)


SSN = "ssn 536-90-4417\n"


@pytest.fixture
def work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A working folder holding `api` with a config, `web` and `plain` with none, and a link to `api`."""

    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    folder = tmp_path / "work"

    for name in ("api/src", "api/tests/fixtures", "web", "plain/src/fixtures", "repo1", "repo2"):
        (folder / name).mkdir(parents=True)

    (folder / "api" / ".shtum.toml").write_text(OWN, encoding="utf-8")
    (folder / "api" / ".shtum-allow").write_text("# nothing accepted\n", encoding="utf-8")

    for name in ("api/card.txt", "api/src/card.txt", "api/tests/fixtures/card.txt"):
        (folder / name).write_text(CARD, encoding="utf-8")

    for name in ("web/ssn.txt", "plain/src/fixtures/ssn.txt", "repo1/ssn.txt", "repo2/ssn.txt"):
        (folder / name).write_text(SSN, encoding="utf-8")

    (folder / "apilink").symlink_to("api")
    monkeypatch.chdir(folder)

    return folder


@pytest.fixture
def trusted(work: Path, capsys: pytest.CaptureFixture[str]) -> Path:
    """`work` with the config of `api` trusted."""

    assert run(capsys, "trust", "api/.shtum.toml")[0] == 0

    return work


def statuses(out: str) -> dict[str, str]:
    """The status of each row of the report, by location."""

    return {row[0]: row[-1] for row in rows(out)}


class TestSearchFromThePathsScanned:
    pytestmark = pytest.mark.usefixtures("loyalty")

    @pytest.mark.parametrize(
        ("cwd", "argv", "config_applies"),
        [
            (".", ["api"], True),
            (".", ["api/card.txt"], True),
            (".", ["api/src"], True),
            (".", ["api/src", "api/tests"], True),
            (".", ["web"], False),
            ("api", ["../web"], False),
            ("web", ["../api"], True),
        ],
    )
    def test_the_config_is_the_nearest_above_the_paths_scanned_whatever_the_working_folder(
        self,
        trusted: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
        cwd: str,
        argv: list[str],
        config_applies: bool,
    ) -> None:
        monkeypatch.chdir(trusted / cwd)

        code, out, _ = run(capsys, "scan", *argv)

        assert code == 1
        assert ("loyalty_number" in entities(out)) == config_applies

    def test_a_scan_from_elsewhere_reports_what_a_scan_from_inside_reports(
        self,
        trusted: Path,
        capsys: pytest.CaptureFixture[str],
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        outside = run(capsys, "scan", "api")
        monkeypatch.chdir(trusted / "api")
        inside = run(capsys, "scan", ".")

        assert outside[0] == inside[0] == 1
        assert [row[1:] for row in rows(outside[1])] == [row[1:] for row in rows(inside[1])]
        assert outside[1].splitlines()[-1].endswith("; config api/.shtum.toml (trusted)")

    def test_a_linked_folder_applies_the_config_of_its_target_and_reports_the_link_path(
        self,
        trusted: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        code, out, _ = run(capsys, "scan", "apilink")

        assert code == 1
        assert statuses(out) == {
            "apilink/card.txt:1:6": "counted",
            "apilink/src/card.txt:1:6": "counted",
            "apilink/tests/fixtures/card.txt:1:6": "counted",
        }

    def test_a_config_found_from_elsewhere_that_is_not_trusted_is_named_in_the_command_it_suggests(
        self,
        work: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        code, out, err = run(capsys, "scan", "api")

        assert (code, out) == (2, "")
        assert "shtum trust api/.shtum.toml" in err

    def test_a_missing_path_is_reported_after_the_others_are_scanned_with_the_config_they_reach(
        self,
        trusted: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        code, out, err = run(capsys, "scan", "api", "missing.txt")

        assert code == 2
        assert "loyalty_number" in entities(out)
        assert "missing.txt" in err


class TestPathsReachingDifferentFiles:
    pytestmark = pytest.mark.usefixtures("loyalty")

    @pytest.mark.parametrize(
        ("argv", "code"),
        [
            (["api", "web"], 2),
            (["api/src/card.txt", "web/ssn.txt"], 2),
            (["api", "web", "--config", "api/.shtum.toml"], 1),
            (["api", "web", "--no-config"], 1),
        ],
    )
    def test_paths_reaching_different_configs_are_refused_unless_a_flag_settles_it(
        self,
        trusted: Path,
        capsys: pytest.CaptureFixture[str],
        argv: list[str],
        code: int,
    ) -> None:
        got, out, err = run(capsys, "scan", *argv)

        assert got == code
        assert (out == "") == (code == 2)

        if code == 2:
            lines = err.splitlines()
            configured = [line for line in lines if "api/.shtum.toml" in line]
            bare = [line for line in lines if line.endswith(argv[1])]

            assert configured[-1].endswith(argv[0])
            assert ".shtum.toml" not in bare[-1]
            assert "--config" in err
            assert "--no-config" in err

    @pytest.mark.parametrize(
        ("argv", "code"),
        [
            (["repo1", "repo2"], 2),
            (["repo1", "repo2", "--allow", "none"], 1),
        ],
    )
    def test_with_no_config_paths_reaching_different_allow_files_are_refused_unless_one_is_named(
        self,
        work: Path,
        capsys: pytest.CaptureFixture[str],
        argv: list[str],
        code: int,
    ) -> None:
        (work / "repo1" / ".shtum-allow").write_text("elsewhere\n", encoding="utf-8")
        (work / "repo2" / ".shtum-allow").write_text("elsewhere\n", encoding="utf-8")
        (work / "none").write_text("", encoding="utf-8")

        got, out, err = run(capsys, "scan", *argv)

        assert got == code
        assert (out == "") == (code == 2)

        if code == 2:
            assert "repo1/.shtum-allow" in err
            assert "repo2/.shtum-allow" in err


class TestAllowGlobBase:
    pytestmark = pytest.mark.usefixtures("loyalty")

    @pytest.mark.parametrize("key", [False, True])
    def test_an_allow_file_of_a_config_matches_paths_relative_to_the_configs_folder(
        self,
        trusted: Path,
        capsys: pytest.CaptureFixture[str],
        key: bool,
    ) -> None:
        if key:
            (trusted / "api" / "ci").mkdir()
            (trusted / "api" / "ci" / "allow.txt").write_text(
                "tests/fixtures/*\n",
                encoding="utf-8",
            )
            (trusted / "api" / ".shtum.toml").write_text(
                'allow = "ci/allow.txt"\n' + OWN,
                encoding="utf-8",
            )
            assert run(capsys, "trust", "api/.shtum.toml")[0] == 0
        else:
            (trusted / "api" / ".shtum-allow").write_text("tests/fixtures/*\n", encoding="utf-8")

        code, out, _ = run(capsys, "scan", "api")

        assert code == 1
        assert statuses(out) == {
            "api/card.txt:1:6": "counted",
            "api/src/card.txt:1:6": "counted",
            "api/tests/fixtures/card.txt:1:6": "accepted",
        }

    def test_the_allow_file_found_without_a_config_matches_paths_relative_to_its_folder(
        self,
        work: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (work / "plain" / ".shtum-allow").write_text("src/fixtures/*\n", encoding="utf-8")

        code, out, _ = run(capsys, "scan", "plain/src")

        assert code == 0
        assert statuses(out) == {"plain/src/fixtures/ssn.txt:1:5": "accepted"}

    def test_an_allow_file_named_matches_paths_relative_to_the_working_folder(
        self,
        trusted: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        (trusted / "ci").mkdir()
        (trusted / "ci" / "allow.txt").write_text("api/tests/fixtures/*\n", encoding="utf-8")

        code, out, _ = run(capsys, "scan", "api", "--allow", "ci/allow.txt")

        assert code == 1
        assert statuses(out)["api/tests/fixtures/card.txt:1:6"] == "accepted"
