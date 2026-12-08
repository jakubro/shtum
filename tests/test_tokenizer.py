"""The vendored tokenizer is the file OpenAI publishes and counts ASCII text as tiktoken does."""

from __future__ import annotations

import base64
import importlib.util
import random
import string
import sys
from pathlib import Path
from types import ModuleType

import pytest
import tiktoken
from hypothesis import example, given
from hypothesis import strategies as st

from shtum.detectors import _tokenizer as tokenizer
from shtum.detectors._tokenizer import token_count, token_ratio


REPO_ROOT = Path(__file__).resolve().parents[1]
PACKED = REPO_ROOT / "src" / "shtum" / "detectors" / "_tokenizer" / "cl100k_base.bin.gz"
UPSTREAM_PATTERN = (
    r"""'(?i:[sdmt]|ll|ve|re)|[^\r\n\p{L}\p{N}]?+\p{L}++|\p{N}{1,3}+| ?[^\s\p{L}\p{N}]++[\r\n]*+"""
    r"""|\s++$|\s*[\r\n]|\s+(?!\S)|\s"""
)


def script() -> ModuleType:
    """The tokenizer script, loaded by path: it is a script, not part of the package."""

    path = REPO_ROOT / "scripts" / "fetch_tokenizer.py"
    spec = importlib.util.spec_from_file_location("fetch_tokenizer", path)
    assert spec is not None and spec.loader is not None, path
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)

    return module


def upstream() -> tiktoken.Encoding:
    """tiktoken's encoder built offline from the ranks the vendored file rebuilds."""

    ranks = {
        base64.b64decode(token): int(rank)
        for token, rank in (
            line.split() for line in script().unpack(PACKED.read_bytes()).splitlines()
        )
    }

    return tiktoken.Encoding(
        "cl100k_offline",
        pat_str=UPSTREAM_PATTERN,
        mergeable_ranks=ranks,
        special_tokens={},
    )


ENCODER = upstream()


@pytest.fixture(params=["with tiktoken", "vendored ranks"])
def counted(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Counts by tiktoken, or by the vendored ranks alone as on a base install."""

    if request.param == "vendored ranks":
        monkeypatch.setattr(tokenizer, "_encoder", lambda: None)


@pytest.mark.usefixtures("counted")
@given(st.text(alphabet=string.printable, max_size=80))
def test_ascii_text_counts_as_tiktoken_counts_it(text: str) -> None:
    assert token_count(text) == len(ENCODER.encode_ordinary(text))


@pytest.mark.usefixtures("counted")
@pytest.mark.parametrize(
    "alphabet",
    [
        string.ascii_letters + string.digits,
        string.hexdigits,
        string.ascii_letters + "+/=-_",
        string.punctuation,
    ],
)
def test_random_tokens_count_as_tiktoken_counts_them(alphabet: str) -> None:
    rng = random.Random(len(alphabet))
    texts = ["".join(rng.choices(alphabet, k=rng.randint(1, 64))) for _ in range(300)]

    assert [token_count(text) for text in texts] == [len(ENCODER.encode_ordinary(t)) for t in texts]


@given(st.text(st.characters(blacklist_categories=("Cs",)), max_size=60))
@example("a\x1fb\x1cc d")
@example("caf\u00e9 \u0663\u0662\u0661 ok")
def test_tiktoken_and_the_vendored_ranks_count_every_text_alike(text: str) -> None:
    with_tiktoken = token_count(text)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tokenizer, "_encoder", lambda: None)

        assert token_count(text) == with_tiktoken


def test_readable_text_packs_more_bytes_per_token_than_random_text() -> None:
    random_text = "".join(random.Random(1).choices(string.ascii_letters + string.digits, k=40))

    assert token_ratio("how-to-align-the-telescope-mount") > 4
    assert token_ratio(random_text) < 2


def test_a_short_value_is_measured_without_its_line_breaks() -> None:
    assert token_ratio("ab\ncd\r\nef") == token_ratio("abcdef")
    assert token_ratio("a" * 19 + "\n" + "b" * 19) != token_ratio("a" * 19 + "b" * 19)


def test_text_with_no_token_has_a_ratio_of_zero() -> None:
    assert not token_ratio("")
