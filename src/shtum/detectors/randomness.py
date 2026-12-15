"""Random-looking strings, identifiers random by design aside."""

from __future__ import annotations

import base64
import binascii
import math
import re
import string
import time
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from functools import cache, lru_cache

from ._runs import runs
from ._ssh import KEY_TYPES
from ._tokenizer import token_count, token_ratio
from ..types import Finding


__all__ = ["Randomness"]

_NAME = "randomness"
_ENTITIES = frozenset({"secret"})
_RANDOM = 0.4
_HEX = 0.2
_MIN_LENGTH = 16
_MAX_LENGTH = 512
_MAX_RATIO = 2.1
_WORD_HEAD = 3
_WORD_RATIO = 3.0
_DASHED_PARTS = 3
_UNREADABLE_SHARE = 0.5
_TEXT_WORDS = 2
_BASE64_BLOCK = 4
_MAX_DIGITS = 0.5
_ENTROPY_MARGIN = 0.8
_ALPHABET = 62
_YEAR = 365 * 24 * 3600

_CANDIDATE_RE = re.compile(r"(?<![\w+/-])[\w+/-]{16,}={0,2}(?![\w+=-])", re.ASCII)
_CANDIDATE_CHARS = string.ascii_letters + string.digits + "_+/-"
_URL_SAFE = str.maketrans("-_", "+/")
_PREFIX_RE = re.compile(r"[A-Za-z]{2,12}[_-]")
_SUFFIX_RE = re.compile(r"[_-][A-Za-z]{2,12}$")
_WORD_RE = re.compile(
    r"(?:[a-z]{2,12}|[A-Z][a-z]{1,11}|[a-z]\d{1,3}|\d{1,4})(?:[-_.][a-z0-9]{1,12})*",
)
_PART_RE = re.compile(r"[-_.]")
_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_HEX_RE = re.compile(r"[0-9a-f]+|[0-9A-F]+")
_UUID_RE = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.IGNORECASE)
_ULID_RE = re.compile(f"[0-7][{_CROCKFORD}]{{25}}", re.IGNORECASE)
_BASE62_RE = re.compile(r"[0-9A-Za-z]{27}")
_BASE62 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_KSUID_EPOCH = 1_400_000_000
_KSUID_EARLIEST = 1_483_228_800
_ULID_EARLIEST = 1_262_304_000_000
_OBJECTID_EARLIEST = 1_230_768_000
_INTEGRITY_RE = re.compile(r"sha(?:1|256|384|512)-[A-Za-z0-9+/]+={0,2}")
_DIGEST_BEFORE_RE = re.compile(r"(?:\bh1|\bsha(?:1|224|256|384|512)):\Z")
_SSH_KEY_BEFORE_RE = re.compile(rf"\b({'|'.join(map(re.escape, KEY_TYPES))})[ \t]+\Z")
_TEXT_WORD_RE = re.compile(r"[^\W\d_]{2,}")
_TEXT_LETTERS = 0.6
_DECLARING = 64
_REMEMBERED = 1 << 14
_JUDGED: dict[str, tuple[tuple[int, int, float], ...]] = {}


class Randomness:
    """Flags random-looking strings of 16 to 512 characters that no other finding explains.

    A candidate is a run of letters, digits, `+`, `/`, `_` and `-`, with up to two `=` of padding; a
    short readable prefix such as `sess_` is set aside before it is judged. UUIDs of every version,
    ULIDs, KSUIDs and ObjectIds whose embedded time is plausible are identifiers and never flagged,
    nor are runs of digits, a readable prefix or suffix aside. Nor is a value that declares itself a
    digest - a `sha512-` integrity string, a Go sum after `h1:`, an image digest after `sha256:` -
    an SSH public key or certificate after its type's name, or base64 that decodes to plain text:
    words separated by spaces, mostly letters. A hyphenated UUID or a ULID is an identifier behind a
    readable prefix or suffix too. A run holding `/` and an identifier segment (a KSUID-shaped one
    only in a path: a run starting with `/` or holding a word such as `v1` or `files`) is split at
    it, and a stretch between such segments that reads as one base64 value - a multiple of four
    characters, both letter cases, ending in `=` or holding `+`, no readable word at either end - is
    judged whole. Elsewhere it is split at empty segments and at words shaped like `v1` or `files`,
    and each part between is judged alone; a word whose first part does not read as words (three
    characters or more, and one cl100k_base token or more than three bytes per token) stays inside a
    value whose nearest pieces on both sides mix upper and lower case, and three or more dashed
    groups of one length, mostly unreadable, are a token rather than a word. A run of hex digits,
    prefix and suffix aside, scores 0.2: a digest and a hex secret look alike. Any other run scores
    0.4 when cl100k_base needs a token for fewer than 2.1 of its bytes (read in lower case when it
    has no lower-case letter), under half of it is digits, and its entropy is within 0.8 bits of a
    random string of its length over 62 symbols. The scanner drops such a finding wherever another
    finding overlaps it.
    """

    @property
    def name(self) -> str:
        """`randomness`."""

        return _NAME

    @property
    def entities(self) -> frozenset[str]:
        """`secret` alone."""

        return _ENTITIES

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Return the random-looking strings in each text, one list per text, in order."""

        now = time.time()

        return [list(_findings(text, now)) for text in texts]


@dataclass
class _Clock:
    now: float
    read: bool = False


def _findings(text: str, now: float) -> Iterator[Finding]:
    for start in runs(text, _CANDIDATE_CHARS, _MIN_LENGTH):
        if (match := _CANDIDATE_RE.match(text, start)) is None:
            continue

        candidate = match.group()

        before = text[max(0, match.start() - _DECLARING) : match.start()]

        if len(candidate) <= _MAX_LENGTH and not _declared(before, candidate):
            for first, last, score in _judgements(candidate, now):
                yield Finding("secret", start + first, start + last, score, _NAME)


def _judgements(candidate: str, now: float) -> tuple[tuple[int, int, float], ...]:
    if (known := _JUDGED.get(candidate)) is not None:
        return known

    clock = _Clock(now)
    found = tuple((f.start, f.end, f.score) for f in _pieces(candidate, 0, clock))

    # A judgement that read the clock holds for this time only.
    if not clock.read:
        if len(_JUDGED) >= _REMEMBERED:
            _JUDGED.clear()

        _JUDGED[candidate] = found

    return found


def _declared(before: str, candidate: str) -> bool:
    if _INTEGRITY_RE.fullmatch(candidate) or (
        before.endswith(":") and _DIGEST_BEFORE_RE.search(before)
    ):
        return True

    decoded = _decoded(candidate)

    if decoded is None:
        return False

    if before.endswith((" ", "\t")) and (algorithm := _SSH_KEY_BEFORE_RE.search(before)):
        name = algorithm.group(1).encode()

        return decoded[:4] == len(name).to_bytes(4) and decoded[4 : 4 + len(name)] == name

    return _plain_text(decoded)


@lru_cache(maxsize=_REMEMBERED)
def _decoded(candidate: str) -> bytes | None:
    padded = candidate + "=" * (-len(candidate) % 4)

    for spelling in (padded, padded.translate(_URL_SAFE)):
        try:
            return base64.b64decode(spelling.encode(), validate=True)
        except binascii.Error:
            continue

    return None


@lru_cache(maxsize=_REMEMBERED)
def _plain_text(decoded: bytes) -> bool:
    try:
        text = decoded.decode("utf-8")
    except UnicodeDecodeError:
        return False

    letters = sum(char.isalpha() for char in text)
    words = _TEXT_WORD_RE.findall(text)

    return (
        all(char.isprintable() or char.isspace() for char in text)
        and len(text.split()) >= _TEXT_WORDS
        and len(words) >= _TEXT_WORDS
        and letters >= _TEXT_LETTERS * len("".join(text.split()))
    )


def _pieces(candidate: str, start: int, clock: _Clock) -> Iterator[Finding]:
    segments = candidate.split("/")
    path = segments[0] == "" or any(_WORD_RE.fullmatch(segment) for segment in segments)
    marked = [
        _identified(segment, clock) and (path or not _BASE62_RE.fullmatch(segment))
        for segment in segments
    ]

    if len(segments) == 1 or not any(marked):
        yield from _judged(candidate, start, clock)
        return

    run: list[str] = []
    offset = run_start = start
    whole = _base64_stretches(segments, marked)

    for index, (segment, mark) in enumerate(zip(segments, marked, strict=True)):
        if mark or (index not in whole and _splits(segments, marked, index)):
            if run:
                yield from _judged("/".join(run), run_start, clock)
                run = []
        else:
            run_start = offset if not run else run_start
            run.append(segment)

        offset += len(segment) + 1

    if run:
        yield from _judged("/".join(run), run_start, clock)


def _judged(candidate: str, start: int, clock: _Clock) -> Iterator[Finding]:
    if len(candidate) < _MIN_LENGTH or candidate.isdigit() or _identified(candidate, clock):
        return

    if (score := _score(candidate)) is not None:
        yield Finding("secret", start, start + len(candidate), score, _NAME)


@lru_cache(maxsize=_REMEMBERED)
def _score(candidate: str) -> float | None:
    prefix = _PREFIX_RE.match(candidate)
    body = candidate[prefix.end() :] if prefix else candidate
    body = body if len(body) >= _MIN_LENGTH else candidate
    unsuffixed = _SUFFIX_RE.sub("", body)

    if any(
        len(text) >= _MIN_LENGTH and not text.isdigit() and _HEX_RE.fullmatch(text)
        for text in (body, unsuffixed)
    ):
        return _HEX

    return _RANDOM if _random(body) else None


def _base64_stretches(segments: Sequence[str], marked: Sequence[bool]) -> set[int]:
    whole: set[int] = set()
    stretch: list[int] = []

    for index in range(len(segments) + 1):
        if index < len(segments) and not marked[index]:
            stretch.append(index)
            continue

        if stretch and _base64(segments[stretch[0] : stretch[-1] + 1]):
            whole.update(stretch)

        stretch = []

    return whole


def _base64(segments: Sequence[str]) -> bool:
    text = "/".join(segments)
    filled = [segment for segment in segments if segment]
    ends = filled[:1] + filled[-1:]
    worded = [bool(_WORD_RE.fullmatch(end)) for end in ends]

    return (
        len(text) % _BASE64_BLOCK == 0
        and _mixed(text)
        and not any(word and _readable(end) for word, end in zip(worded, ends, strict=True))
        and (text.endswith("=") or ("+" in text and not any(worded)))
    )


def _splits(segments: Sequence[str], marked: Sequence[bool], index: int) -> bool:
    segment = segments[index]

    if not segment:
        return True

    if not _WORD_RE.fullmatch(segment) or _dashed(segment):
        return False

    return _readable(segment) or not (
        _mixed_beside(segments, marked, index, -1) and _mixed_beside(segments, marked, index, 1)
    )


def _mixed_beside(segments: Sequence[str], marked: Sequence[bool], index: int, step: int) -> bool:
    index += step

    while 0 <= index < len(segments) and not marked[index] and segments[index]:
        segment = segments[index]

        if not _WORD_RE.fullmatch(segment):
            return _mixed(segment)

        if _readable(segment):
            return False

        index += step

    return False


def _dashed(segment: str) -> bool:
    parts = _PART_RE.split(segment)
    unreadable = sum(not _readable(part) for part in parts)

    return (
        len(parts) >= _DASHED_PARTS
        and len({len(part) for part in parts}) == 1
        and len(parts[0]) >= _WORD_HEAD
        and unreadable >= _UNREADABLE_SHARE * len(parts)
    )


@lru_cache(maxsize=_REMEMBERED)
def _readable(word: str) -> bool:
    head = _PART_RE.split(word, 1)[0]

    return len(head) >= _WORD_HEAD and (token_count(head) == 1 or token_ratio(head) > _WORD_RATIO)


def _mixed(text: str) -> bool:
    return any(char.islower() for char in text) and any(char.isupper() for char in text)


def _identified(candidate: str, clock: _Clock) -> bool:
    always, ulids, times = _identities(candidate)

    if always:
        return True

    clock.read = clock.read or bool(ulids or times)
    now = clock.now

    return any(
        _ULID_EARLIEST <= milliseconds <= (now + _YEAR) * 1000 for milliseconds in ulids
    ) or any(earliest <= seconds <= now + _YEAR for earliest, seconds in times)


@lru_cache(maxsize=_REMEMBERED)
def _identities(candidate: str) -> tuple[bool, tuple[int, ...], tuple[tuple[int, int], ...]]:
    # Cached, so nothing here reads the clock: the caller compares the embedded times with `now`.
    prefix = _PREFIX_RE.match(candidate)
    unprefixed = candidate[prefix.end() :] if prefix else candidate
    cores = {unprefixed, _SUFFIX_RE.sub("", unprefixed), _SUFFIX_RE.sub("", candidate)}
    always = False
    ulids: list[int] = []
    times: list[tuple[int, int]] = []

    for core in (candidate, *cores):
        if _UUID_RE.fullmatch(core):
            always = True
        elif _ULID_RE.fullmatch(core):
            ulids.append(_decode(core[:10].upper(), _CROCKFORD))

    if len(candidate) == 32 and _HEX_RE.fullmatch(candidate):
        always = always or (candidate[12] in "12345678" and candidate[16].lower() in "89ab")
    elif len(candidate) == 24 and _HEX_RE.fullmatch(candidate):
        times.append((_OBJECTID_EARLIEST, int(candidate[:8], 16)))
    elif _BASE62_RE.fullmatch(candidate) and (value := _decode(candidate, _BASE62)) < 1 << 160:
        times.append((_KSUID_EARLIEST, (value >> 128) + _KSUID_EPOCH))

    return always, tuple(ulids), tuple(times)


def _random(body: str) -> bool:
    return (
        sum(char.isdigit() for char in body) < _MAX_DIGITS * len(body)
        and _entropy(body) > _random_entropy(len(body)) - _ENTROPY_MARGIN
        and token_ratio(body.lower() if body.isupper() else body) < _MAX_RATIO
    )


def _decode(digits: str, alphabet: str) -> int:
    value = 0

    for char in digits:
        value = value * len(alphabet) + alphabet.index(char)

    return value


def _entropy(text: str) -> float:
    counts = Counter(text)

    return -sum(n / len(text) * math.log2(n / len(text)) for n in counts.values())


@cache
def _random_entropy(length: int) -> float:
    # Expected plug-in entropy of uniform draws (binomial per symbol); far below log2(62) when short.
    p = 1 / _ALPHABET
    expected = 0.0

    for hits in range(1, length + 1):
        log_pmf = (
            math.lgamma(length + 1)
            - math.lgamma(hits + 1)
            - math.lgamma(length - hits + 1)
            + hits * math.log(p)
            + (length - hits) * math.log1p(-p)
        )
        share = hits / length
        expected -= math.exp(log_pmf) * share * math.log2(share)

    return _ALPHABET * expected
