"""Provider keys are found by the rules of a secret-rule corpus, gated by keywords and filtered.

The engine is shown on small corpora each test writes, naming invented providers. The vendored
corpus is held by checks over every one of its rules: each finds an example generated from its own
regex at test time, and each regex stays inside RE2.
"""

from __future__ import annotations

import base64
import os
import random
import re
import string
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.compute as pc
import pytest

import shtum
from shtum import Finding, Taxonomy
from shtum.detectors import Rules
from shtum.detectors.rules._dialects import compile_pattern, python_pattern
from ._builders import CORPUS, KEY_CHARS, TAXONOMY, corpus, key, pick, rule
from ._examples import example
from .eval._bench import checksummed


REPO_ROOT = Path(__file__).resolve().parents[1]


def found(path: Path, text: str) -> list[tuple[str, str, str]]:
    """Each finding of the corpus at `path` in `text`: entity, detector and the text it spans."""

    return [
        (f.entity, f.detector, text[f.start : f.end])
        for f in Rules(path, taxonomy=TAXONOMY).detect([text])[0]
    ]


def outside_re2(path: Path) -> list[str]:
    """Ids of the rules at `path` holding a pattern RE2 refuses; `filter` for the global filter."""

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    owners = [("filter", pattern) for pattern in data.get("filter", {}).get("stop_patterns", [])]
    owners += [
        (spec["id"], pattern)
        for spec in data["rules"]
        for pattern in (
            spec["regex"],
            *spec.get("stop_patterns", []),
            *spec.get("require_patterns", []),
        )
    ]

    return sorted({owner for owner, pattern in owners if not _runs_in_re2(pattern)})


class TestProviderKey:
    def test_a_key_is_found_naming_its_rule_and_spanning_its_secret_group(
        self,
        tmp_path: Path,
    ) -> None:
        path = corpus(
            tmp_path,
            rule("quokka-key", r"(quokka)[ =:]+(qk_[a-z0-9]{24})", secret_group=2),
        )
        text = f"quokka = {key()} in the config"

        assert Rules(path, taxonomy=TAXONOMY).detect([text]) == [
            [Finding("quokka_key", 9, 36, 0.9, "testleaks:quokka-key")],
        ]

    def test_without_a_secret_group_the_first_group_that_matched_is_the_secret(
        self,
        tmp_path: Path,
    ) -> None:
        path = corpus(tmp_path, rule("quokka-key", r"quokka (?:id (\d{6})|key (qk_[a-z0-9]{24}))"))
        secret = key()

        assert found(path, f"quokka key {secret}") == [
            ("quokka_key", "testleaks:quokka-key", secret),
        ]

    def test_a_rule_without_groups_spans_its_whole_match(self, tmp_path: Path) -> None:
        path = corpus(tmp_path, rule("quokka-key", r"qk_[a-z0-9]{24}"))
        secret = key()

        assert found(path, f"quokka: {secret}.") == [("quokka_key", "testleaks:quokka-key", secret)]

    def test_every_match_in_a_value_is_found(self, tmp_path: Path) -> None:
        path = corpus(tmp_path, rule("quokka-key", r"qk_[a-z0-9]{24}"))
        first, second = key(1), key(2)

        assert [span for *_, span in found(path, f"quokka {first} and {second}")] == [first, second]

    def test_a_corpus_reads_as_utf8_whatever_the_locale(self, tmp_path: Path) -> None:
        path = corpus(
            tmp_path,
            rule("quokka-key", r"quokka=(\S+)", entity="api_key", stop_words=["caf\u00e9"]),
        )
        script = (
            "import sys\n"
            "from shtum.detectors import Rules\n"
            "print(Rules(sys.argv[1]).detect(['quokka=qk_cafe', 'quokka=qk_caf\\u00e9']))\n"
        )
        ascii_locale = {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
        result = subprocess.run(
            [sys.executable, "-c", script, str(path)],
            env={
                **os.environ,
                **ascii_locale,
                "PYTHONPATH": str(Path(shtum.__file__).resolve().parents[1]),
            },
            capture_output=True,
            text=True,
            check=True,
        )

        assert result.stdout.count("Finding(") == 1
        assert "start=7, end=14" in result.stdout

    def test_an_entity_the_taxonomy_does_not_know_is_refused(self, tmp_path: Path) -> None:
        path = corpus(tmp_path, rule("quokka-key", r"qk_[a-z0-9]{24}"))

        with pytest.raises(KeyError, match="quokka_key"):
            Rules(path)

    def test_the_vendored_corpus_reports_provider_entities_under_credential_groups(self) -> None:
        detector = Rules()
        taxonomy = Taxonomy()

        assert detector.name == "betterleaks"
        assert {"api_key", "access_token", "credential"} <= detector.entities
        assert all("credential" in (e, *taxonomy.ancestors(e)) for e in detector.entities)


class TestKeywordGate:
    def test_a_rule_matching_anything_finds_nothing_in_values_without_its_keyword(
        self,
        tmp_path: Path,
    ) -> None:
        path = corpus(tmp_path, rule("anything", r".+"))
        rng = random.Random(7)
        values = [
            " ".join("".join(rng.choices(KEY_CHARS, k=8)) for _ in range(6)) for _ in range(5000)
        ]
        values = [value for value in values if "quokka" not in value]

        assert Rules(path, taxonomy=TAXONOMY).detect(values) == [[] for _ in values]


class TestFilters:
    @pytest.mark.parametrize(
        ("floor", "exclusive", "reported"),
        [(2.0, False, True), (2.0, True, False), (1.9, True, True), (2.1, False, False)],
    )
    def test_a_secret_below_the_entropy_floor_is_not_reported(
        self,
        tmp_path: Path,
        floor: float,
        exclusive: bool,
        reported: bool,
    ) -> None:
        path = corpus(
            tmp_path,
            rule(
                "quokka-key",
                r"quokka=(\S+)",
                min_entropy=floor,
                **({"min_entropy_exclusive": True} if exclusive else {}),
            ),
        )
        two_bits = "abcd" * 4

        assert bool(found(path, f"quokka={two_bits}")) is reported

    def test_entropy_is_measured_over_utf8_bytes(self, tmp_path: Path) -> None:
        path = corpus(tmp_path, rule("quokka-key", r"quokka=(\S+)", min_entropy=0.5))

        assert [span for *_, span in found(path, "quokka=éééé")] == ["éééé"]

    def test_a_stop_word_drops_a_secret_holding_it_in_any_case(self, tmp_path: Path) -> None:
        path = corpus(tmp_path, rule("quokka-key", r"quokka=(\S+)", stop_words=["sample"]))

        assert found(path, "quokka=qk_SAMPLE_abc") == []
        assert [span for *_, span in found(path, "quokka=qk_simple_abc")] == ["qk_simple_abc"]

    def test_a_stop_pattern_drops_a_secret_it_matches(self, tmp_path: Path) -> None:
        path = corpus(tmp_path, rule("quokka-key", r"quokka=(\S+)", stop_patterns=["^qk_0+$"]))

        assert found(path, "quokka=qk_0000") == []
        assert [span for *_, span in found(path, "quokka=qk_0001")] == ["qk_0001"]

    def test_a_secret_reading_like_words_is_dropped_by_the_token_ratio_ceiling(
        self,
        tmp_path: Path,
    ) -> None:
        path = corpus(tmp_path, rule("quokka-key", r"quokka=(\S+)", max_token_ratio=2.5))

        random_looking = "Q7v2Lk9X" + "w4Rt8Zp1"

        assert found(path, "quokka=correcthorsebatterystaple") == []
        assert [span for *_, span in found(path, f"quokka={random_looking}")] == [random_looking]

    def test_the_global_filter_applies_to_every_rule(self, tmp_path: Path) -> None:
        path = corpus(
            tmp_path,
            rule("quokka-key", r"quokka=(\S+)"),
            rule("numbat-key", r"numbat=(\S+)", entity="numbat_key", keywords=["numbat"]),
            stop_patterns=[r"^\$\{\w+\}$"],
            stop_words=["Placeholder"],
        )

        assert found(path, "quokka=${KEY} numbat=a_placeholder_b numbat=x7") == [
            ("numbat_key", "testleaks:numbat-key", "x7"),
        ]

    def test_a_required_word_or_pattern_must_be_in_the_secret(self, tmp_path: Path) -> None:
        path = corpus(
            tmp_path,
            rule("quokka-key", r"quokka=(\S+)", require_words=["live"]),
            rule(
                "numbat-key",
                r"numbat=(\S+)",
                entity="numbat_key",
                keywords=["numbat"],
                require_patterns=[r"\d"],
            ),
        )

        assert [
            span
            for *_, span in found(path, "quokka=qk_test quokka=qk_LIVE numbat=nb_x numbat=nb_7")
        ] == [
            "qk_LIVE",
            "nb_7",
        ]


class TestFilterPrograms:
    def test_a_program_outside_the_language_is_refused_when_the_corpus_loads(
        self,
        tmp_path: Path,
    ) -> None:
        path = corpus(tmp_path, rule("quokka-key", r"qk_[a-z0-9]{24}", filter="lower(x)"))

        with pytest.raises(ValueError, match="'lower'"):
            Rules(path, taxonomy=TAXONOMY)


class TestGenericRules:
    def test_a_generic_match_gives_way_to_a_provider_match_it_overlaps(
        self,
        tmp_path: Path,
    ) -> None:
        path = corpus(
            tmp_path,
            rule("quokka-key", r"(qk_[a-z0-9]{24})"),
            rule("generic-key", r"quokka_secret=([a-z0-9_]{20,})", entity="api_key", generic=True),
        )

        assert found(path, f"quokka_secret={key()}") == [
            ("quokka_key", "testleaks:quokka-key", key()),
        ]

    def test_a_generic_match_alone_is_reported(self, tmp_path: Path) -> None:
        path = corpus(
            tmp_path,
            rule("generic-key", r"quokka_secret=([a-z0-9_]{20,})", entity="api_key", generic=True),
        )
        secret = pick(KEY_CHARS, 24)

        assert found(path, f"quokka_secret={secret}") == [
            ("api_key", "testleaks:generic-key", secret),
        ]


class TestSharedPrefix:
    def test_a_key_two_rules_claim_is_one_finding_under_their_nearest_shared_group(
        self,
        tmp_path: Path,
    ) -> None:
        path = corpus(
            tmp_path,
            rule("quokka-key", r"qk_[a-z0-9]{24}", score=0.7),
            rule("quokka-token", r"qk_[a-z0-9]{24}", entity="quokka_token", score=0.9),
        )
        secret = key()

        assert Rules(path, taxonomy=TAXONOMY).detect([f"quokka {secret}"]) == [
            [Finding("credential", 7, 34, 0.9, "testleaks:quokka-key|quokka-token")],
        ]

    def test_overlapping_claims_of_one_key_are_one_finding_over_both(self, tmp_path: Path) -> None:
        path = corpus(
            tmp_path,
            rule("quokka-key", r"quokka=(\w{6})"),
            rule("quokka-token", r"quokka=\w{3}(\w{6})", entity="quokka_token"),
        )

        assert Rules(path, taxonomy=TAXONOMY).detect(["quokka=abcdefghi"]) == [
            [Finding("credential", 7, 16, 0.9, "testleaks:quokka-key|quokka-token")],
        ]


class TestTranslation:
    """Rules are written for RE2; each construct below means what it means there."""

    @pytest.mark.parametrize(
        ("regex", "construct"),
        [
            (r"quokka=(\pL+)", r"\p"),
            (r"quokka=(\PL+)", r"\P"),
            (r"quokka=\Qa.b\E", r"\Q"),
            (r"quokka=(\C+)", r"\C"),
            (r"(?U)quokka=(\w+)", "ungreedy"),
            (r"quokka=([[:word2:]]+)", "[:word2:]"),
        ],
    )
    def test_a_construct_python_cannot_express_is_refused_naming_it(
        self,
        tmp_path: Path,
        regex: str,
        construct: str,
    ) -> None:
        path = corpus(tmp_path, rule("quokka-key", regex))

        with pytest.raises(ValueError, match=re.escape(construct)):
            Rules(path, taxonomy=TAXONOMY)


class TestGenericVendoredRules:
    """Each expectation is what Betterleaks 1.9.0 reports on the same line."""

    @staticmethod
    def scanned(text: str) -> list[tuple[str, str]]:
        return [(f.entity, text[f.start : f.end]) for f in Rules().detect([text])[0]]

    def test_a_password_without_a_provider_is_found(self) -> None:
        value = "Xk9mP2" + "vL8q#7tz"

        assert self.scanned(f'DB_{"PASS" + "WORD"}="{value}"') == [("password", value)]

    @pytest.mark.parametrize("key", ["SMTP_" + "PASS" + "WORD", "pass" + "word", "API" + "_KEY"])
    def test_a_provider_token_under_a_generic_key_is_reported_as_the_provider(
        self,
        key: str,
    ) -> None:
        token = checksummed(
            "gh" + "p_",
            "".join(random.Random(4).choices(string.ascii_letters, k=30)),
        )

        assert self.scanned(f'{key} = "{token}"') == [("github_pat", token)]

    def test_a_hex_api_key_without_a_provider_is_found(self) -> None:
        value = "4f9a1c2e8b7d6a5f" + "3e2d1c0b9a8f7e6d"

        assert self.scanned(f'{"API" + "_KEY"} = "{value}"') == [("api_key", value)]

    def test_each_value_of_a_kubernetes_secret_is_found(self) -> None:
        user, word, tok = (
            base64.b64encode(text.encode()).decode()
            for text in ("admin-username", "super-secret-password", "token-value-for-the-api")
        )
        manifest = (
            f"apiVersion: v1\nkind: {'Sec' + 'ret'}\nmetadata:\n  name: app\ntype: Opaque\ndata:\n"
            f"  username: {user}\n  {'pass' + 'word'}: {word}\n  token: {tok}\n"
        )

        assert self.scanned(manifest) == [
            ("kubernetes_secret", f"username: {user}"),
            ("password", word),
            ("api_key", tok),
        ]

    @pytest.mark.parametrize(
        "line",
        [
            'api_key = "abcdefghijklmnop"',
            'secret_token = "changeme-please"',
            'key: "example_value"',
        ],
    )
    def test_a_value_the_filters_rule_out_is_not_found(self, line: str) -> None:
        assert self.scanned(line) == []

    def test_a_dictionary_word_password_is_found_as_betterleaks_finds_it(self) -> None:
        assert self.scanned(f'{"pass" + "word"}: "{"password" + "123"}"') == [
            ("password", "password123"),
        ]


class TestVendoredCorpus:
    def test_every_rule_finds_an_example_generated_from_its_regex(self) -> None:
        detector = Rules()
        rules = tomllib.loads((CORPUS / "rules.toml").read_text(encoding="utf-8"))["rules"]
        examples = {spec["id"]: _example_found(detector, spec) for spec in rules}

        assert len(rules) > 400
        assert [rule_id for rule_id, text in examples.items() if text is None] == []

    def test_the_translation_agrees_with_re2_on_examples_of_each_rule(self) -> None:
        rules = tomllib.loads((CORPUS / "rules.toml").read_text(encoding="utf-8"))["rules"]
        disagree = []

        for spec in rules:
            rng = random.Random(spec["id"])
            shape = python_pattern(re.sub(r"\(\?[a-zA-Z-]+\)", "", spec["regex"]))
            texts = [example(shape, rng) for _ in range(8)]
            re2 = pc.call_function(
                "match_substring_regex",
                [pa.array(texts)],
                pc.MatchSubstringOptions(spec["regex"]),
            ).to_pylist()
            translated = compile_pattern(spec["regex"])

            if [bool(translated.search(text)) for text in texts] != re2:
                disagree.append(spec["id"])

        assert disagree == []

    def test_every_pattern_stays_inside_re2(self) -> None:
        assert outside_re2(CORPUS / "rules.toml") == []


def keywordless(rule_id: str, regex: str) -> dict[str, object]:
    """A rule with no `keywords` field at all."""

    spec = rule(rule_id, regex)
    del spec["keywords"]

    return spec


KEYWORD_GATE = [
    pytest.param([rule("quokka-key", r"qk_[a-z0-9]{24}")], f"token {key()}", [], id="no keyword"),
    pytest.param(
        [rule("quokka-key", r"qk_[a-z0-9]{24}")],
        f"QUOKKA token {key()}",
        [key()],
        id="keyword in capitals in the text",
    ),
    pytest.param(
        [
            rule("quokka-key", r"quokka=(\d{6})"),
            rule("kkaw-key", r"kkaw=(\d{6})", keywords=["kkaw"]),
        ],
        "quokkaw kkaw=123456 quokka=654321",
        ["123456", "654321"],
        id="a keyword starting inside another",
    ),
    pytest.param(
        [
            rule("short", r"one=(\d{6})", keywords=["quokka"]),
            rule("long", r"two=(\d{6})", keywords=["quokkas"]),
        ],
        "quokkas one=123456 two=654321",
        ["123456", "654321"],
        id="a keyword beginning a longer one",
    ),
    pytest.param(
        [
            rule("short", r"one=(\d{6})", keywords=["q"]),
            rule("long", r"two=(\d{6})", keywords=["quokka"]),
        ],
        "quokka one=123456",
        ["123456"],
        id="a one-letter keyword inside a longer one",
    ),
    pytest.param(
        [rule("quokka-key", r"qk_[a-z0-9]{24}", keywords=["QUOKKA"])],
        f"quokka {key()}",
        [key()],
        id="keyword written in capitals",
    ),
    pytest.param(
        [rule("quokka-key", r"qk_[a-z0-9]{24}"), keywordless("bare", r"bare=(\d{6})")],
        "bare=123456",
        ["123456"],
        id="keywords left out",
    ),
    pytest.param(
        [rule("quokka-key", r"qk_[a-z0-9]{24}"), rule("bare", r"bare=(\d{6})", keywords=[])],
        "bare=123456",
        ["123456"],
        id="no keywords",
    ),
    pytest.param(
        [rule("bare", r"bare=(\d{6})", keywords=[])],
        "bare=123456",
        ["123456"],
        id="a corpus without any keyword",
    ),
]
PROGRAMS = [
    pytest.param(
        'let s = finding["secret"];\nlen(s) < 25 || matchesAny(s, [`^qk_0`])',
        f"quokka=qk_{pick(KEY_CHARS, 20)} quokka={key()} quokka=qk_0{key()[4:]}",
        [key()],
        id="a secret it discards",
    ),
    pytest.param(
        'filter.containsAny(finding["line"], ["example only"])',
        f"quokka={key(1)} # example only\nquokka={key(2)}",
        [key(2)],
        id="the line around the match",
    ),
    pytest.param(
        'filter.containsAny(finding["line"], ["example only"])',
        f"quokka={key(1)}\nquokka={key(2)} # example only",
        [key(1)],
        id="a later line is not the match's line",
    ),
    pytest.param(
        'let level = len(finding["secret"]) > 20 ? "medium" : "low";\n'
        'filter.setConfidence(level) == "high"',
        f"quokka=qk_ab12 quokka={key()}",
        [key(), "qk_ab12"],
        id="the confidence it sets",
    ),
]
GENERIC = rule(
    "generic",
    r"secret=([a-z0-9_]{6,})",
    entity="numbat_key",
    keywords=["secret"],
)
PRECEDENCE = [
    pytest.param(
        [
            {**GENERIC, "specificity": 0},
            rule("quokka-key", r"(qk_[a-z0-9]{24})", keywords=["qk_"], specificity=1),
        ],
        f"secret={key()}",
        [("quokka_key", "testleaks:quokka-key", key())],
        id="a match inside a more specific rule's is dropped",
    ),
    pytest.param(
        [
            {**GENERIC, "specificity": 20},
            rule("quokka-key", r"(qk_[a-z0-9]{24})", keywords=["qk_"]),
        ],
        f"secret={key()}",
        [("quokka_key", "testleaks:quokka-key", key())],
        id="a rule setting no specificity outranks one setting less",
    ),
    pytest.param(
        [
            {**GENERIC, "specificity": 0},
            rule("quokka-key", r"(qk_[a-z0-9]{24})", keywords=["qk_"], specificity=5),
        ],
        f"{key()} secret=nb_7x7x7x",
        [
            ("quokka_key", "testleaks:quokka-key", key()),
            ("numbat_key", "testleaks:generic", "nb_7x7x7x"),
        ],
        id="a match outside the more specific one is kept",
    ),
    pytest.param(
        [rule("outer", r"quokka=(\S+)"), rule("inner", r"quokka=\S{4}(\S+)", entity="numbat_key")],
        "quokka=abcdefghij",
        [("api_key", "testleaks:inner|outer", "abcdefghij")],
        id="equal specificity claiming one key is one finding",
    ),
    pytest.param(
        [
            rule("quokka-key", r"quokka=(\w{3})"),
            rule("quokka-token", r"quokka=\w{3}(\w{3})", entity="quokka_token"),
        ],
        "quokka=abcdef",
        [
            ("quokka_key", "testleaks:quokka-key", "abc"),
            ("quokka_token", "testleaks:quokka-token", "def"),
        ],
        id="claims that only touch stay apart",
    ),
    pytest.param(
        [
            rule("quokka-key", r"quokka=(\S+)"),
            rule("quokka-mail", r"quokka=(\S+)", entity="email_address"),
        ],
        "quokka=abcdef",
        [
            ("quokka_key", "testleaks:quokka-key", "abcdef"),
            ("email_address", "testleaks:quokka-mail", "abcdef"),
        ],
        id="claims whose entities share no group are reported apart",
    ),
    pytest.param(
        [
            rule("quokka-key", r"qk_[a-z0-9]{24}"),
            rule("numbat-key", r"qk_[a-z0-9]{24}", entity="numbat_key"),
        ],
        f"quokka {key()}",
        [("api_key", "testleaks:numbat-key|quokka-key", key())],
        id="rules under one parent share that parent",
    ),
]
TRANSLATION = [
    pytest.param(
        r"quokka=(qk(?i)_key)_[a-z]{4}",
        "quokka=qk_KEY_abcd",
        ["qk_KEY"],
        id="flag to the end of its group",
    ),
    pytest.param(
        r"quokka=(qk(?i)_key)_[a-z]{4}",
        "quokka=QK_key_abcd",
        [],
        id="flag leaves what precedes it",
    ),
    pytest.param(
        r"quokka=(qk(?i)_key)_[a-z]{4}",
        "quokka=qk_key_ABCD",
        [],
        id="flag leaves what follows its group",
    ),
    pytest.param(
        r"quokka=(?:q(?i)k|z)(\d{6})",
        "quokka=Z123456 quokka=qK654321",
        ["123456", "654321"],
        id="flag holds for the alternatives after it",
    ),
    pytest.param(
        r"quokka=(?:q(?i)k|z)(\d{6})",
        "quokka=K123456",
        [],
        id="flag leaves the first character",
    ),
    pytest.param(
        r"quokka=(?:a(?i)b(?m)c|d)(\d{6})",
        "quokka=D123456 quokka=aBC654321",
        ["123456", "654321"],
        id="two flags",
    ),
    pytest.param(
        r"(?i)quokka=(qk_[a-z]{4})",
        "QUOKKA=QK_ABCD",
        ["QK_ABCD"],
        id="flag at the start",
    ),
    pytest.param(
        r"q(?i)uokka=(\d{6})",
        "qUOKKA=123456 QUOKKA=654321",
        ["123456"],
        id="flag after the first character",
    ),
    pytest.param(r"quokka=([a-z]{6})\z", "quokka=abcdef", ["abcdef"], id="end of text"),
    pytest.param(
        r"quokka=([a-z]{6})\z",
        "quokka=abcdef\n",
        [],
        id="end of text before a final newline",
    ),
    pytest.param(r"quokka=([a-z]{6})$", "quokka=abcdef\nmore", [], id="dollar before more text"),
    pytest.param(r"quokka=([a-z]{6})$", "quokka=abcdef\n", [], id="dollar before a final newline"),
    pytest.param(
        r"(?m)quokka=([a-z]{6})$",
        "quokka=abcdef\nmore",
        ["abcdef"],
        id="dollar of a multiline",
    ),
    pytest.param(r"quokka=([[:alnum:]]{6})\b", "quokka=Ab12Cd", ["Ab12Cd"], id="posix class"),
    pytest.param(r"quokka=(?<key>[a-z]{6})", "quokka=abcdef", ["abcdef"], id="named group"),
    pytest.param(r"quokka:([]a-z]{6})", "quokka:]abcde", ["]abcde"], id="leading bracket"),
    pytest.param(r"quokka=(\w{6})\b", "quokka=\u00e9abcde", [], id="classes are ascii only"),
    pytest.param(
        r"quokka=([[:alpha:]][[:digit:]]{5})",
        "quokka=a12345 quokka=123456",
        ["a12345"],
        id="classes one after another",
    ),
    pytest.param(
        r"quokka=([]a]{6})",
        "quokka=a]a]a] quokka=XXXXXX",
        ["a]a]a]"],
        id="bracket member",
    ),
    pytest.param(r"quokka=([]$]{6})", "quokka=]$]$]$", ["]$]$]$"], id="bracket then dollar"),
    pytest.param(
        r"quokka=([^]$]{6})",
        "quokka=abc]ef quokka=abcdef",
        ["abcdef"],
        id="negated bracket",
    ),
]


@pytest.mark.parametrize(("rules", "text", "spans"), KEYWORD_GATE)
def test_a_rule_runs_on_the_values_holding_one_of_its_keywords(
    tmp_path: Path,
    rules: list[dict[str, object]],
    text: str,
    spans: list[str],
) -> None:
    path = corpus(tmp_path, *rules)

    assert [span for *_, span in found(path, text)] == spans


@pytest.mark.parametrize(("program", "text", "ranked"), PROGRAMS)
def test_a_program_reads_the_match_and_its_line_and_scores_by_the_confidence_it_sets(
    tmp_path: Path,
    program: str,
    text: str,
    ranked: list[str],
) -> None:
    path = corpus(tmp_path, rule("quokka-key", r"quokka=(qk_[a-z0-9]+)", filter=program))
    findings = sorted(Rules(path, taxonomy=TAXONOMY).detect([text])[0], key=lambda f: -f.score)

    assert [text[f.start : f.end] for f in findings] == ranked


@pytest.mark.parametrize(("rules", "text", "expected"), PRECEDENCE)
def test_overlapping_matches_are_ranked_and_merged_by_specificity_and_shared_group(
    tmp_path: Path,
    rules: list[dict[str, object]],
    text: str,
    expected: list[tuple[str, str, str]],
) -> None:
    assert found(corpus(tmp_path, *rules), text) == expected


@pytest.mark.parametrize(("regex", "text", "spans"), TRANSLATION)
def test_a_rule_written_for_re2_means_what_it_means_there(
    tmp_path: Path,
    regex: str,
    text: str,
    spans: list[str],
) -> None:
    path = corpus(tmp_path, rule("quokka-key", regex))

    assert [span for *_, span in found(path, text)] == spans


def _runs_in_re2(pattern: str) -> bool:
    try:
        pc.call_function(
            "match_substring_regex",
            [pa.array([""])],
            pc.MatchSubstringOptions(pattern),
        )
    except pa.ArrowInvalid:
        return False

    return True


def _example_found(detector: Rules, spec: dict[str, Any]) -> str | None:
    rng = random.Random(spec["id"])
    keywords = [*spec.get("keywords", []), ""]

    for attempt in range(50):
        text = example(python_pattern(str(spec["regex"])), rng)
        keyword = keywords[attempt % len(keywords)]
        text = text if keyword in text.lower() else f"{keyword} = {text}"

        if any(
            spec["id"] in f.detector.split(":", 1)[1].split("|") for f in detector.detect([text])[0]
        ):
            return text

    return None
