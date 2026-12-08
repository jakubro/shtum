"""Kingfisher's rules report through shtum's taxonomy, with code-point offsets and no network.

Rules are written by each test for an invented provider, except where a Kingfisher rule taken
from Betterleaks is compared with shtum's own copy of it on a key built at run time.
"""

from __future__ import annotations

import base64
import json
import os
import random
import string
import subprocess
import sys
import tomllib
from pathlib import Path

import kingfisher_sdk
import pytest

import shtum
from shtum import Finding, Scanner
from shtum.detectors import Rules
from shtum.extras.kingfisher import Kingfisher


ALNUM = string.ascii_letters + string.digits
CORPUS = Path(__file__).resolve().parents[1] / "src" / "shtum" / "detectors" / "rules" / "corpus"
QUOKKA_RULES = """\
rules:
  - name: Quokka key
    id: quokka.1
    pattern: '\\b(qk_[a-z0-9]{24})\\b'
    confidence: medium
  - name: Quokka live key
    id: quokka.2
    pattern: '\\b(qkl_[a-z0-9]{24})\\b'
    confidence: high
  - name: Quokka account
    id: quokka.3
    pattern: '\\b(qa_[0-9]{8})\\b'
    confidence: high
    visible: false
"""


@pytest.fixture(scope="module")
def quokka(tmp_path_factory: pytest.TempPathFactory) -> Kingfisher:
    """An adapter over the invented provider's rules alone."""

    path = tmp_path_factory.mktemp("rules") / "quokka.yml"
    path.write_text(QUOKKA_RULES, encoding="utf-8")

    return Kingfisher(kingfisher_sdk.Rules([path], builtins=False, cache=False))


def key(prefix: str = "qk_", seed: int = 7) -> str:
    """An invented provider's key: `prefix` and 24 random lower-case letters and digits."""

    rng = random.Random(seed)

    return prefix + "".join(rng.choice(string.ascii_lowercase + string.digits) for _ in range(24))


class TestJoins:
    def test_a_finding_names_its_rule_and_spans_the_secret(self, quokka: Kingfisher) -> None:
        assert quokka.detect([f"key {key()} here", f"live {key('qkl_')}."]) == [
            [Finding("credential", 4, 31, 0.7, "kingfisher:quokka.1")],
            [Finding("credential", 5, 33, 0.9, "kingfisher:quokka.2")],
        ]

    def test_offsets_count_code_points_not_bytes(self, quokka: Kingfisher) -> None:
        text = f"clé für Zoë: {key()}"
        (found,) = quokka.detect([text])[0]

        assert text[found.start : found.end] == key()

    def test_a_finding_kingfisher_marks_invisible_is_not_reported(self, quokka: Kingfisher) -> None:
        assert quokka.detect(["account qa_12345678"]) == [[]]

    def test_a_scanner_reports_its_findings_with_the_rest(self, quokka: Kingfisher) -> None:
        text = f"mail ada@example.org key {key()}"

        assert [
            (f.entity, f.detector) for f in Scanner([quokka, *Scanner().detectors]).scan(text)
        ] == [
            ("email_address", "formats"),
            ("credential", "kingfisher:quokka.1"),
        ]
        assert quokka.name == "kingfisher"


class TestBetterleaksRules:
    def test_a_rule_taken_from_betterleaks_reports_the_entity_of_shtums_copy(self) -> None:
        token = "gh" + "p_" + "".join(random.Random(3).choices(ALNUM, k=36))
        text = f"token={token}"
        (own,) = Rules().detect([text])[0]
        (found,) = Kingfisher().detect([text])[0]

        assert (found.entity, found.start, found.end) == (own.entity, own.start, own.end)
        assert found.detector == "kingfisher:betterleaks." + own.detector.removeprefix(
            "betterleaks:",
        )
        assert own.entity in Kingfisher().entities

    def test_a_betterleaks_rule_shtum_runs_elsewhere_reports_that_detectors_entity(self) -> None:
        header = base64.urlsafe_b64encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
        claims = base64.urlsafe_b64encode(json.dumps({"sub": "4217", "name": "Ada"}).encode())
        signature = "".join(random.Random(9).choices(ALNUM, k=43))
        token = f"{header.decode().rstrip('=')}.{claims.decode().rstrip('=')}.{signature}"
        text = f"Authorization: Bearer {token}"

        assert [(f.entity, text[f.start : f.end]) for f in Scanner().scan(text)] == [("jwt", token)]
        assert [(f.entity, f.detector) for f in Kingfisher().detect([text])[0]] == [
            ("jwt", "kingfisher:betterleaks.jwt"),
        ]


class TestPlacement:
    @pytest.mark.parametrize("before", ["", "note: "])
    def test_each_utf16_secret_spans_its_own_place(self, quokka: Kingfisher, before: str) -> None:
        value = f"{before}{key()} and {key()} end".encode("utf-16-le")
        text = value.decode(errors="replace")
        found = Scanner([quokka]).scan_values([value])[0]
        second = len(before) + len(key()) + len(" and ")

        assert [(f.start, text[f.start : f.end].replace("\x00", "")) for f in found] == [
            (2 * len(before), key()),
            (2 * second, key()),
        ]

    @pytest.mark.parametrize(("encoding", "width"), [("utf-16-be", 2), ("utf-32-le", 4)])
    def test_a_secret_in_other_wide_encodings_spans_its_own_characters(
        self,
        quokka: Kingfisher,
        encoding: str,
        width: int,
    ) -> None:
        value = f"key {key()} end".encode(encoding)
        text = value.decode(errors="replace")
        found = Scanner([quokka]).scan_values([value])[0]

        (placed,) = found

        assert text[placed.start : placed.end].replace("\x00", "") == key()
        assert abs(placed.start - width * len("key ")) <= 1

    def test_a_secret_repeated_in_one_value_is_found_at_each_place(
        self,
        quokka: Kingfisher,
    ) -> None:
        text = f"{key()} and {key()} again"

        assert sorted((f.start, f.end) for f in quokka.detect([text])[0]) == [(0, 27), (32, 59)]

    def test_a_secret_inside_base64_spans_the_encoded_text(self, quokka: Kingfisher) -> None:
        blob = base64.b64encode(f"config key {key()} end".encode()).decode()
        text = f"payload {blob} done"
        (found,) = quokka.detect([text])[0]

        assert (found.detector, text[found.start : found.end]) == ("kingfisher:quokka.1", blob)

    def test_a_lone_surrogate_does_not_stop_the_scan(self, quokka: Kingfisher) -> None:
        text = f"\ud800 key {key()} here"
        (found,) = quokka.detect([text])[0]

        assert text[found.start : found.end] == key()

    def test_a_rule_the_corpus_leaves_out_as_no_secret_is_not_reported(
        self,
        tmp_path: Path,
    ) -> None:
        corpus = tomllib.loads((CORPUS / "rules.toml").read_text(encoding="utf-8"))
        identifier = next(
            entry["id"] for entry in corpus["excluded"] if entry.get("secret") is False
        )
        path = tmp_path / "rules.yml"
        variant = (
            f"  - name: Quokka variant\n    id: betterleaks.{identifier}.7\n"
            "    pattern: '\\b(qv_[a-z0-9]{24})\\b'\n    confidence: medium\n"
        )
        path.write_text(
            QUOKKA_RULES.replace("id: quokka.1", f"id: betterleaks.{identifier}") + variant,
            encoding="utf-8",
        )
        adapter = Kingfisher(kingfisher_sdk.Rules([path], builtins=False, cache=False))
        texts = [f"key {key()} here", f"variant {key('qv_')} here", f"live {key('qkl_')}."]

        assert adapter.detect(texts) == [
            [],
            [],
            [Finding("credential", 5, 33, 0.9, "kingfisher:quokka.2")],
        ]


class TestOffline:
    def test_the_default_adapter_never_opens_a_connection(self) -> None:
        token = "gh" + "p_" + "".join(random.Random(3).choices(ALNUM, k=36))
        script = (
            "import socket, sys\n"
            "attempts = []\n"
            "def refuse(*args, **kwargs):\n"
            "    attempts.append(args[:1])\n"
            "    raise OSError('no network in this test')\n"
            "socket.getaddrinfo = refuse\n"
            "socket.socket.connect = refuse\n"
            "from shtum.extras.kingfisher import Kingfisher\n"
            "print(len(Kingfisher().detect([sys.argv[1]])[0]), attempts)\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", script, f"token={token}"],
            env={**os.environ, "PYTHONPATH": str(Path(shtum.__file__).resolve().parents[1])},
            capture_output=True,
            text=True,
            check=True,
        )

        assert result.stdout == "1 []\n"

    def test_without_the_extra_the_install_is_named(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(sys.modules, "kingfisher_sdk", None)

        with pytest.raises(
            ImportError,
            match=r"pip install shtum\[kingfisher\]",
        ):
            Kingfisher()
