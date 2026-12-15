"""The converter turns an upstream rule file into corpus data, and names every rule it leaves out.

The upstream file here is invented, in the shape Betterleaks writes: its providers do not exist.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import random
import string
import sys
import tomllib
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from shtum import Taxonomy
from shtum.detectors import Rules


REPO_ROOT = Path(__file__).resolve().parents[1]
SECRET = 'finding["secret"]'
BUILT_IN = ("api_key", "access_token", "password", "private_key", "jwt")
UPSTREAM_V1 = b"""
[[rules]]
id = "quokka-api-key"
description = "Found a quokka key."
regex = '\\b(qk_[a-z0-9]{24})\\b'
keywords = ["qk_"]
"""
UPSTREAM_V2 = (
    UPSTREAM_V1
    + b"""
[[rules]]
id = "numbat-api-key"
description = "Found a numbat key."
regex = '\\b(nb_[a-z0-9]{24})\\b'
keywords = ["nb_"]
"""
)
SERVED: dict[str, bytes] = {}


def script() -> ModuleType:
    """The converter script, loaded by path: it is a script, not part of the package."""

    path = REPO_ROOT / "scripts" / "convert_rules.py"
    spec = importlib.util.spec_from_file_location("convert_rules", path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    return module


CONVERTER = script()


def upstream(*rules: dict[str, object], global_filter: str = "") -> dict[str, object]:
    """An upstream rule file holding `rules` and `global_filter`."""

    return {"filter": global_filter, "rules": list(rules)}


def spec(rule_id: str, **fields: object) -> dict[str, object]:
    """An upstream rule with a plain regex and keyword, high confidence, described by its id."""

    return {
        "id": rule_id,
        "description": f"Found a {rule_id}.",
        "regex": r"\b(qk_[a-z0-9]{24})\b",
        "keywords": ["qk_"],
        "confidence": "high",
        **fields,
    }


def convert(
    *rules: dict[str, object],
    overrides: dict[str, dict[str, object]] | None = None,
    global_filter: str = "",
) -> Any:
    """Convert an upstream file holding `rules` and `global_filter` with every regex runnable."""

    return CONVERTER.convert(
        upstream(*rules, global_filter=global_filter),
        overrides or {},
        BUILT_IN,
        lambda _: None,
    )


def only(*rules: dict[str, object]) -> Any:
    """The single rule converting `rules` keeps."""

    (rule,) = convert(*rules).rules

    return rule


def serve(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A corpus folder whose pinned files are served from `SERVED` instead of the network."""

    folder = tmp_path / "corpus"
    folder.mkdir()
    (folder / "overrides.toml").write_text("", encoding="utf-8")
    monkeypatch.setattr(
        CONVERTER.urllib.request,
        "urlopen",
        lambda url, timeout: io.BytesIO(SERVED[url]),
    )

    return folder


def pin(folder: Path, version: str, rules: bytes, licence: bytes, words: bytes = b"") -> None:
    """Pin `version` in the folder's `source.toml` and serve its rule file, licence and words."""

    commit = f"commit-{version}"
    SERVED[f"https://raw.githubusercontent.com/quokka/rules/{commit}/rules.toml"] = rules
    SERVED[f"https://raw.githubusercontent.com/quokka/rules/{commit}/LICENSE"] = licence
    SERVED[f"https://raw.githubusercontent.com/quokka/rules/{commit}/words.txt.gz"] = words
    lines = [
        'name = "Testleaks"',
        'url = "https://github.com/quokka/rules"',
        'license = "MIT"',
        f'version = "{version}"',
        f'commit = "{commit}"',
        'rules_path = "rules.toml"',
        f'rules_sha256 = "{_sha(rules)}"',
        'license_path = "LICENSE"',
        f'license_sha256 = "{_sha(licence)}"',
        'words_path = "words.txt.gz"',
        f'words_sha256 = "{_sha(words)}"',
    ]
    (folder / "source.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")


class TestFilters:
    @pytest.mark.parametrize(
        ("expression", "floor", "exclusive"),
        [
            (f"entropy({SECRET}) < 3.5", 3.5, False),
            (f"entropy({SECRET}) <= 3.5", 3.5, True),
            (f"filter.entropy({SECRET}) < 4", 4.0, False),
            (f"(entropy({SECRET}) <= 2.25)", 2.25, True),
        ],
    )
    def test_an_entropy_comparison_becomes_the_floor(
        self,
        expression: str,
        floor: float,
        exclusive: bool,
    ) -> None:
        rule = only(spec("quokka-api-key", filter=expression))

        assert (rule.min_entropy, rule.min_entropy_exclusive) == (floor, exclusive)

    def test_secret_lists_become_stop_and_required_lists(self) -> None:
        expression = " || ".join(
            [
                f"matchesAny({SECRET}, [`^qk_0+$`, `(?i)test`])",
                f'containsAny({SECRET}, ["Sample", "a||b"])',
                f"!matchesAny({SECRET}, [`\\d`])",
                f'!filter.containsAny({SECRET}, ["Live"])',
            ],
        )
        rule = only(spec("quokka-api-key", filter=expression))

        assert rule.stop_patterns == ["^qk_0+$", "(?i)test"]
        assert rule.stop_words == ["sample", "a||b"]
        assert rule.require_patterns == ["\\d"]
        assert rule.require_words == ["live"]
        assert rule.dropped == []

    @pytest.mark.parametrize(
        "global_filter",
        [
            f"entropy({SECRET}) < 3",
            f"len({SECRET}) > 3",
            f"tokenRatio({SECRET}) >= 2",
            f'!containsAny({SECRET}, ["live"])',
            f"!matchesAny({SECRET}, [`\\d`])",
        ],
    )
    def test_a_global_filter_the_converter_cannot_port_stops_the_conversion(
        self,
        global_filter: str,
    ) -> None:
        with pytest.raises(ValueError, match="global filter"):
            convert(spec("quokka-api-key"), global_filter=global_filter)


class TestExclusions:
    @pytest.mark.parametrize(
        ("fields", "subject"),
        [
            ({"filter": f'upper({SECRET}) == "QK"'}, "upper"),
            ({"filter": f"matchesAny({SECRET}, [known])"}, "matchesAny"),
        ],
    )
    def test_a_filter_the_converter_cannot_port_excludes_the_rule_naming_what_it_cannot_read(
        self,
        fields: dict[str, str],
        subject: str,
    ) -> None:
        corpus = convert(spec("quokka-api-key", **fields))
        ((rule, reason),) = corpus.excluded

        assert (corpus.rules, rule) == ([], "quokka-api-key")
        assert subject in reason


class TestOutput:
    def test_the_report_names_every_excluded_rule(self) -> None:
        corpus = convert(
            spec("quokka-api-key"),
            spec("quokka-client-id"),
            spec("numbat-api-key", filter=f"upper({SECRET}) > 3"),
        )
        report = CONVERTER.report(corpus)

        assert "quokka-client-id" in report
        assert "numbat-api-key" in report
        assert "quokka-api-key" not in report

    def test_the_written_corpus_runs_in_the_rule_detector(self, tmp_path: Path) -> None:
        corpus = convert(
            spec(
                "quokka-api-key",
                filter=f'entropy({SECRET}) < 3 || containsAny({SECRET}, ["sample"])',
            ),
            spec(
                "numbat-api-key",
                regex=r"(?i)numbat_key=([a-z]{12})\z",
                keywords=["Numbat"],
                confidence="low",
            ),
            global_filter=f"matchesAny({SECRET}, [`^qk_0`])",
        )
        source = {
            "name": "Testleaks",
            "version": "v0",
            "commit": "0",
            "url": "",
            "license": "MIT",
            "rules_sha256": "0",
        }
        rules = tmp_path / "rules.toml"
        rules.write_text(CONVERTER.render_rules(corpus, source, "f" * 64), encoding="utf-8")
        entities = tomllib.loads(CONVERTER.render_entities(corpus))
        taxonomy = Taxonomy()

        for entity, entry in entities.items():
            taxonomy = taxonomy.extend(entity, entry["parents"])

        detector = Rules(rules, taxonomy=taxonomy)
        written = tomllib.loads(rules.read_text(encoding="utf-8"))
        rng = random.Random(7)
        key, sample, stopped = (
            "qk_" + "".join(rng.choice(string.ascii_lowercase) for _ in range(24)) for _ in range(3)
        )
        sample = "qk_sample" + sample[9:]
        stopped = "qk_0" + stopped[4:]

        assert written["source"] == {
            "name": "Testleaks",
            "version": "v0",
            "commit": "0",
            "url": "",
            "license": "MIT",
            "sha256": "0",
            "converted_by": "f" * 64,
        }
        assert [
            (f.entity, f.score, f.detector)
            for f in detector.detect([f"{key} NUMBAT_KEY=abcdefghijkl"])[0]
        ] == [
            ("quokka_api_key", 0.9, "testleaks:quokka-api-key"),
            ("numbat_api_key", 0.5, "testleaks:numbat-api-key"),
        ]
        assert [bool(findings) for findings in detector.detect([key, sample, stopped])] == [
            True,
            False,
            False,
        ]

    def test_an_allowlisted_example_key_is_written_so_no_rule_matches_it_and_still_stops_it(
        self,
        tmp_path: Path,
    ) -> None:
        example = "qk_" + "abcdefghij" * 2 + "wxyz"
        corpus = convert(
            spec("quokka-api-key", filter=f"matchesAny({SECRET}, [`{example}`, `^qk_0+$`])"),
        )
        source = {
            "name": "Testleaks",
            "version": "v0",
            "commit": "0",
            "url": "",
            "license": "MIT",
            "rules_sha256": "0",
        }
        rules = tmp_path / "rules.toml"
        rules.write_text(CONVERTER.render_rules(corpus, source, "f" * 64), encoding="utf-8")
        written = tomllib.loads(rules.read_text(encoding="utf-8"))
        taxonomy = Taxonomy().extend("quokka_api_key", ["api_key"])
        detector = Rules(rules, taxonomy=taxonomy)

        assert example not in rules.read_text(encoding="utf-8")
        assert "^qk_0+$" in written["rules"][0]["stop_patterns"]
        assert [bool(findings) for findings in detector.detect([example, "qk_" + "z" * 24])] == [
            False,
            True,
        ]


class TestUpdate:
    def test_a_version_bump_moves_the_rules_the_version_and_the_licence_together(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        folder = serve(tmp_path, monkeypatch)
        pin(folder, "v1", UPSTREAM_V1, b"MIT License\n\nCopyright (c) 2025 Quokka\n")
        CONVERTER.update(folder)
        before = {path.name: path.read_bytes() for path in folder.iterdir()}
        pin(folder, "v2", UPSTREAM_V2, b"MIT License\n\nCopyright (c) 2026 Quokka\n")
        corpus = CONVERTER.update(folder)
        after = {path.name: path.read_bytes() for path in folder.iterdir()}
        rules = tomllib.loads(after["rules.toml"].decode())

        assert [rule.id for rule in corpus.rules] == ["numbat-api-key", "quokka-api-key"]
        assert sorted(name for name in after if after[name] != before.get(name)) == [
            "LICENSE",
            "entities.toml",
            "rules.toml",
            "source.toml",
        ]
        assert after["words.txt.gz"] == b""
        assert (rules["source"]["version"], rules["source"]["commit"]) == ("v2", "commit-v2")
        assert after["LICENSE"] == b"MIT License\n\nCopyright (c) 2026 Quokka\n"

    def test_a_fetched_file_that_does_not_match_its_pin_writes_nothing(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        folder = serve(tmp_path, monkeypatch)
        pin(folder, "v1", UPSTREAM_V1, b"MIT License\n")
        source = folder / "source.toml"
        source.write_text(source.read_text().replace(_sha(UPSTREAM_V1), "0" * 64), encoding="utf-8")

        with pytest.raises(SystemExit, match=r"commit-v1/rules\.toml"):
            CONVERTER.update(folder)

        assert sorted(path.name for path in folder.iterdir()) == ["overrides.toml", "source.toml"]


def _sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()
