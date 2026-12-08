"""The NER extra finds names and street addresses in free text, offline, and only in text.

Every name and address is invented. The model is the default one `just install` fetches.
"""

from __future__ import annotations

import io
import os
import socket
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import gliner.model
import pytest

import shtum
from shtum import Finding, Scanner
from shtum.extras import ner as ner_module
from shtum.extras.ner import NER
from shtum.extras.ner import __main__ as fetch_module


pytestmark = pytest.mark.xdist_group("ner")

DEFAULT = (
    Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "shtum/models/gliner-pii"
)
PARTS = (
    "gliner_config.json",
    "pytorch_model.bin",
    "spm.model",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "added_tokens.json",
)
NOTE = "Maria Lopez moved to 12 Elm Street last spring, said Tomas Berg."


def linked_model(directory: Path) -> Path:
    """A model directory of links to the default model's files."""

    directory.mkdir()

    for part in PARTS:
        (directory / part).symlink_to(DEFAULT / part)

    return directory


@pytest.fixture(scope="module")
def located(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[NER, Path]]:
    """A detector reading a model directory of its own, built in an empty working directory."""

    model = linked_model(tmp_path_factory.mktemp("located") / "model")
    working = tmp_path_factory.mktemp("working")
    previous = Path.cwd()
    os.chdir(working)

    try:
        yield NER(model, batch_size=3), working
    finally:
        os.chdir(previous)


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """The texts of each call that reaches the model, recorded on the way through."""

    seen: list[list[str]] = []

    def spying(original: Callable[..., object]) -> Callable[..., object]:
        def spy(model: object, texts: list[str], *args: object, **kwargs: object) -> object:
            seen.append(list(texts))

            return original(model, texts, *args, **kwargs)

        return spy

    for kind in vars(gliner.model).values():
        if isinstance(kind, type) and "inference" in vars(kind):
            monkeypatch.setattr(kind, "inference", spying(vars(kind)["inference"]))

    return seen


def spans(text: str, found: list[Finding]) -> list[tuple[str, str]]:
    """Each finding as its entity and the text it spans."""

    return [(f.entity, text[f.start : f.end]) for f in found]


class TestFindsSpecialCategories:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("He was diagnosed with type 2 diabetes in 2019.", ("health", "type 2 diabetes")),
            ("She is a member of the Labour Party.", ("political_opinion", "Labour Party")),
            ("Her blood type is O negative.", ("health", "O negative")),
        ],
    )
    def test_a_special_category_in_free_text_is_found(
        self,
        located: tuple[NER, Path],
        text: str,
        expected: tuple[str, str],
    ) -> None:
        detector, _ = located

        assert expected in spans(text, detector.detect([text])[0])


class TestFindsNamesAndAddresses:
    def test_names_and_a_street_address_in_free_text_are_found_with_their_spans(
        self,
        located: tuple[NER, Path],
    ) -> None:
        detector, _ = located

        assert spans(NOTE, detector.detect([NOTE])[0]) == [
            ("person_name", "Maria Lopez"),
            ("postal_address", "12 Elm Street"),
            ("person_name", "Tomas Berg"),
        ]

    def test_the_findings_join_the_built_in_detectors_in_a_scanner(
        self,
        located: tuple[NER, Path],
    ) -> None:
        detector, _ = located
        text = "Ask Maria Lopez, maria.lopez@example.org, about the lease."
        scanner = Scanner([*Scanner().detectors, detector])

        assert spans(text, scanner.scan(text)) == [
            ("person_name", "Maria Lopez"),
            ("email_address", "maria.lopez@example.org"),
        ]

    def test_a_name_past_the_first_window_is_found(self, located: tuple[NER, Path]) -> None:
        detector, _ = located
        filler = " ".join(["the parcel arrived on time"] * 70)
        text = f"{filler} and Maria Lopez signed for it."

        assert ("person_name", "Maria Lopez") in spans(text, detector.detect([text])[0])

    @pytest.mark.parametrize(
        ("entity", "words", "inside"),
        [
            ("person_name", ["Maria", "Elena", "Lopez"], 1),
            ("postal_address", ["4821", "North", "Willow", "Creek", "Road"], 3),
        ],
    )
    def test_a_name_or_an_address_cut_by_a_window_edge_is_found_once(
        self,
        located: tuple[NER, Path],
        entity: str,
        words: list[str],
        inside: int,
    ) -> None:
        detector, _ = located
        filler = ["the", "parcel", "arrived", "on", "time"]
        before = [filler[at % len(filler)] for at in range(ner_module._WINDOW - inside)]
        text = " ".join([*before, *words, "signed", "for", "it", "."])

        assert spans(text, detector.detect([text])[0]) == [(entity, " ".join(words))]

    def test_a_city_or_a_country_is_not_taken_for_an_address(
        self,
        located: tuple[NER, Path],
    ) -> None:
        detector, _ = located
        text = "Maria Lopez flew from Lisbon to Canada in March."

        assert spans(text, detector.detect([text])[0]) == [("person_name", "Maria Lopez")]

    def test_scores_run_from_the_threshold_to_one(self, located: tuple[NER, Path]) -> None:
        detector, _ = located

        assert all(0.5 <= f.score <= 1 for f in detector.detect([NOTE])[0])


class TestTextOnly:
    def test_numbers_and_ids_never_reach_the_model(
        self,
        located: tuple[NER, Path],
        calls: list[list[str]],
    ) -> None:
        detector, _ = located
        values = [
            "12025550142",
            "INV-2024-0001",
            "6f1c2e7a-9b3d-4c5e-8f00-1a2b3c4d5e6f",
            "Maria",
            "",
        ]

        assert detector.detect(values) == [[], [], [], [], []]
        assert calls == []

    def test_only_the_text_values_of_a_mix_reach_the_model(
        self,
        located: tuple[NER, Path],
        calls: list[list[str]],
    ) -> None:
        detector, _ = located
        detector.detect(["4111 1111 1111 1111", NOTE, "42", "call Maria at the Elm Street flat"])

        assert sorted(text for batch in calls for text in batch) == [
            NOTE,
            "call Maria at the Elm Street flat",
        ]


class TestModelLocation:
    def test_a_model_directory_is_read_and_nothing_is_written_to_the_working_directory(
        self,
        located: tuple[NER, Path],
    ) -> None:
        detector, working = located
        detector.detect([NOTE])

        assert list(working.iterdir()) == []

    def test_a_missing_default_model_names_the_command_that_fetches_it(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))

        with pytest.raises(FileNotFoundError) as error:
            NER()

        assert str(tmp_path / "shtum/models/gliner-pii") in str(error.value)
        assert "python -m shtum.extras.ner" in str(error.value)

    def test_the_command_that_fills_a_directory_quotes_its_path(self, tmp_path: Path) -> None:
        directory = tmp_path / "shared models"
        directory.mkdir()

        with pytest.raises(FileNotFoundError) as error:
            NER(directory)

        assert f"python -m shtum.extras.ner --to '{directory}'" in str(error.value)

    def test_a_batch_size_below_one_is_refused(self) -> None:
        with pytest.raises(ValueError, match="batch_size"):
            NER(DEFAULT, batch_size=0)


class TestOffline:
    def test_a_fetched_model_finds_names_with_no_network(self) -> None:
        script = (
            "import socket, sys\n"
            "attempts = []\n"
            "def refuse(*args, **kwargs):\n"
            "    attempts.append(args[:1])\n"
            "    raise OSError('no network in this test')\n"
            "socket.getaddrinfo = refuse\n"
            "socket.socket.connect = refuse\n"
            "from shtum.extras.ner import NER\n"
            "found = NER().detect([sys.argv[1]])[0]\n"
            "print([sys.argv[1][f.start:f.end] for f in found], attempts)\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", script, "call Maria Lopez tomorrow"],
            env={**os.environ, "PYTHONPATH": str(Path(shtum.__file__).resolve().parents[1])},
            capture_output=True,
            text=True,
            check=True,
        )

        assert result.stdout == "['Maria Lopez'] []\n"

    def test_a_missing_model_is_never_downloaded(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        attempts: list[object] = []

        def refuse(*args: object, **kwargs: object) -> None:
            attempts.append(args[:1])

            raise OSError("no network in this test")

        monkeypatch.setattr(socket, "getaddrinfo", refuse)
        monkeypatch.setattr(socket.socket, "connect", refuse)

        with pytest.raises(FileNotFoundError):
            NER(tmp_path)

        assert attempts == []


class TestFetch:
    def test_fetching_a_complete_model_again_downloads_nothing(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        model = linked_model(tmp_path / "model")
        monkeypatch.setattr(fetch_module.urllib.request, "urlopen", self.refused)
        fetch_module._main(["--to", str(model)])

        assert capsys.readouterr().out == f"{model}\n"

    def test_a_damaged_file_is_fetched_again(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        model = linked_model(tmp_path / "model")
        (model / "added_tokens.json").unlink()
        (model / "added_tokens.json").write_bytes(
            (DEFAULT / "added_tokens.json").read_bytes() + b" ",
        )
        monkeypatch.setattr(fetch_module.urllib.request, "urlopen", self.refused)

        with pytest.raises(OSError, match=r"refused: .*/added_tokens\.json$"):
            fetch_module._main(["--to", str(model)])

    def test_a_missing_file_is_downloaded_checked_and_kept(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        model = linked_model(tmp_path / "model")
        (model / "added_tokens.json").unlink()
        served = (DEFAULT / "added_tokens.json").read_bytes()
        urls: list[str] = []

        def serve(url: str) -> io.BytesIO:
            urls.append(url)

            return io.BytesIO(served)

        monkeypatch.setattr(fetch_module.urllib.request, "urlopen", serve)
        fetch_module._main(["--to", str(model)])

        assert (model / "added_tokens.json").read_bytes() == served
        revision = "bd23e8ef4425fd04e34c5204ab49ffaa706eae79"
        assert urls == [
            f"https://huggingface.co/nvidia/gliner-PII/resolve/{revision}/added_tokens.json",
        ]

    def test_a_download_that_does_not_match_its_checksum_is_not_kept(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        model = linked_model(tmp_path / "model")
        (model / "added_tokens.json").unlink()
        original = (DEFAULT / "added_tokens.json").read_bytes()
        tampered = bytes([original[0] ^ 1]) + original[1:]
        monkeypatch.setattr(
            fetch_module.urllib.request,
            "urlopen",
            lambda url: io.BytesIO(tampered),
        )

        with pytest.raises(ValueError, match=r"added_tokens\.json"):
            fetch_module._main(["--to", str(model)])

        assert sorted(path.name for path in model.iterdir()) == sorted(
            set(PARTS) - {"added_tokens.json"},
        )

    @staticmethod
    def refused(url: str) -> None:
        """Stand in for the network: refuse every request, naming its URL."""

        message = f"refused: {url}"

        raise OSError(message)


class TestWithoutTheExtra:
    def test_without_the_extra_the_install_is_named(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(sys.modules, "gliner", None)

        with pytest.raises(
            ImportError,
            match=r"pip install shtum\[ner\]",
        ):
            NER()
