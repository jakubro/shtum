"""`Scanner.from_config` builds the scanner a `.shtum.toml` describes; `Scanner()` reads none."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from shtum import Finding, Scanner
from tests.test_cli_config import ENTITY, LOYALTY
from tests.test_llm import Stub, fields


pytestmark = pytest.mark.allow_hosts(["127.0.0.1", "::1"])


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A working directory holding `loyalty_probe`, a module of your own, on the import path."""

    (tmp_path / "loyalty_probe.py").write_text(LOYALTY, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.delitem(sys.modules, "loyalty_probe", raising=False)
    monkeypatch.chdir(tmp_path)

    return tmp_path


def problems(error: pytest.ExceptionInfo[ValueError]) -> set[str]:
    """The key each line of a config error names."""

    return {line.split(": ")[1] for line in str(error.value).splitlines()}


class TestFromConfig:
    def test_it_adds_the_detectors_entities_packs_and_adjudicator_the_file_names(
        self,
        folder: Path,
    ) -> None:
        stub = Stub(lambda body: '{"entity": "email_address"}')
        (folder / "packs").mkdir()
        (folder / "packs" / "xx.toml").write_text(
            'language = "xx"\n[[rules]]\nentity = "username"\ntier = "strong"\ntokens = ["konto"]\n',
            encoding="utf-8",
        )
        (folder / "c.toml").write_text(
            'language = ["en", "packs/xx.toml"]\n'
            + ENTITY
            + '[[detectors]]\nuse = "loyalty_probe:LoyaltyCards"\nprefix = "LC"\n'
            + f'[adjudicator]\nuse = "llm"\nurl = "{stub.url}"\n',
            encoding="utf-8",
        )

        try:
            scanner = Scanner.from_config(folder / "c.toml")
            scanner.classify(fields())
        finally:
            stub.close()

        assert [d.name for d in scanner.detectors] == [
            "names:en",
            "names:xx",
            "formats",
            "credentials",
            "betterleaks",
            "randomness",
            "loyalty",
        ]
        assert scanner.scan("Card LC123456")[0] == Finding(
            "loyalty_number",
            5,
            13,
            0.9,
            "loyalty",
        )
        assert len(stub.requests) == 1

    def test_a_child_entity_may_be_declared_before_its_parent(self, folder: Path) -> None:
        (folder / "c.toml").write_text(
            '[entities]\ngold_card = ["loyalty_number"]\nloyalty_number = ["personal"]\n',
            encoding="utf-8",
        )

        assert Scanner.from_config(folder / "c.toml").scan("nothing") == []

    def test_scanner_reads_no_config_of_its_own(self, folder: Path) -> None:
        (folder / ".shtum.toml").write_text('bogus = "not even valid"\n', encoding="utf-8")

        assert [d.name for d in Scanner().detectors] == [
            "names:en",
            "formats",
            "credentials",
            "betterleaks",
            "randomness",
        ]

    def test_a_missing_file_raises_file_not_found(self, folder: Path) -> None:
        with pytest.raises(FileNotFoundError):
            Scanner.from_config(folder / "absent.toml")

    def test_an_invalid_file_raises_one_error_listing_every_problem(self, folder: Path) -> None:
        (folder / "c.toml").write_text(
            'bogus = 1\nthreshold = 3\nlanguage = ["en", "zz"]\n'
            '[entities]\nloyalty_number = ["nobody"]\n'
            '[[detectors]]\nuse = "nonsense"\n'
            '[[detectors]]\nuse = "ner"\nbatch_size = "big"\n'
            '[[detectors]]\nuse = "no_such_module:Anything"\n'
            '[[detectors]]\nuse = "loyalty_probe:LoyaltyCards"\nprefx = "LC"\n'
            '[[detectors]]\nuse = "loyalty_probe:LoyaltyCards"\nprefix = "LC"\n'
            '[[detectors]]\nuse = "loyalty_probe:GoldCards"\nprefix = "GC"\n'
            "[adjudicator]\nuse = 7\n",
            encoding="utf-8",
        )

        with pytest.raises(ValueError, match=r"c\.toml") as error:
            Scanner.from_config(folder / "c.toml")

        assert problems(error) == {
            "bogus",
            "threshold",
            "language[1]",
            "entities.loyalty_number",
            "detectors[0].use",
            "detectors[1].batch_size",
            "detectors[2]",
            "detectors[3]",
            "detectors[4].use",
            "detectors[5].use",
            "adjudicator.use",
        }
        assert {"loyalty_number", "gold_number"} <= set(
            re.findall(r"'(\w+_number)'", str(error.value)),
        )

    @pytest.mark.parametrize(
        ("body", "key"),
        [
            ('use = "loyalty_probe:LoyaltyCards"\nprefx = "LC"', "detectors[0]"),
            ('use = "no_such_module:Anything"', "detectors[0]"),
            ('use = "loyalty_probe:NoSuchClass"', "detectors[0]"),
        ],
    )
    def test_a_detector_that_cannot_be_built_is_named_by_its_key(
        self,
        folder: Path,
        body: str,
        key: str,
    ) -> None:
        (folder / "c.toml").write_text(f"{ENTITY}[[detectors]]\n{body}\n", encoding="utf-8")

        with pytest.raises(ValueError, match=r"c\.toml") as error:
            Scanner.from_config(folder / "c.toml")

        assert problems(error) == {key}

    def test_a_detector_reporting_an_entity_nothing_holds_is_refused_naming_it(
        self,
        folder: Path,
    ) -> None:
        (folder / "c.toml").write_text(
            '[[detectors]]\nuse = "loyalty_probe:LoyaltyCards"\nprefix = "LC"\n',
            encoding="utf-8",
        )

        with pytest.raises(ValueError, match="loyalty_number"):
            Scanner.from_config(folder / "c.toml")
