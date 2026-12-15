"""Convert the pinned Betterleaks rule file into the corpus the rule detector reads.

The upstream rule file, licence and word list are fetched at the commit `corpus/source.toml` pins
and checked against its sha256s, so moving to a new upstream version changes nothing outside the
corpus folder. Each rule becomes data: its regex as written, its keywords, the part of a match that
is the secret, and the filter checks a value scanner can evaluate, or the whole filter program
where its checks are more than a list of those. A rule the detector cannot run as written is
excluded and named with its reason; a check it cannot evaluate is dropped from the rule and listed
on it. The corpus keeps upstream's licence and the word list its filters read beside the data.

Usage: python scripts/convert_rules.py
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import tomllib
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

import polars  # noqa: F401 - the engine a Column reads, from sys.modules
import pyarrow as pa
import pyarrow.compute as pc

from shtum.detectors._engines import ENGINES, Column
from shtum.detectors.rules import CONFIDENCE, SPECIFICITY
from shtum.detectors.rules._dialects import compile_pattern, engine_pattern
from shtum.detectors.rules._filters import parse


# Run by path, sys.path[0] is scripts/, so scripts.rule_corpus needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.rule_corpus.filters import Checks, beyond_stop_lists, read_filter


CORPUS = Path(__file__).resolve().parents[1] / "src" / "shtum" / "detectors" / "rules" / "corpus"
SCORES = CONFIDENCE
NOT_A_SECRET = "identifies an account, an app or an endpoint, or is public by design; not a secret"
_FAMILY_RE = re.compile(r"\.\d+$")
_LITERAL_RE = re.compile(r"[A-Za-z0-9_-]+")
_IDENTIFIER_RE = re.compile(r"-(?:ids?|username|name|host|domain|url|address)$|(?:^|-)pub(?:lic)?-")


@dataclass
class Rule:
    """One converted rule, in the shape the corpus file holds it."""

    id: str
    entity: str
    regex: str
    keywords: list[str]
    score: float
    secret_group: int = 0
    specificity: int = SPECIFICITY
    min_entropy: float | None = None
    min_entropy_exclusive: bool = False
    max_token_ratio: float | None = None
    stop_patterns: list[str] = field(default_factory=list)
    stop_words: list[str] = field(default_factory=list)
    require_patterns: list[str] = field(default_factory=list)
    require_words: list[str] = field(default_factory=list)
    dropped: list[str] = field(default_factory=list)
    generic: bool = False
    filter: str | None = None


@dataclass
class Corpus:
    """Everything one conversion produces: rules, exclusions, provider entities, global filter."""

    rules: list[Rule]
    excluded: list[tuple[str, str]]
    entities: dict[str, tuple[str, str]]
    stop_patterns: list[str]
    stop_words: list[str]


def convert(
    upstream: Mapping[str, Any],
    overrides: Mapping[str, Mapping[str, Any]],
    built_in: Iterable[str],
    runs: Callable[[str], str | None],
) -> Corpus:
    """Convert an upstream rule file.

    `overrides` maps a rule id to an `entity`, a `parent` or an `exclude` reason; `built_in` holds
    the entity ids the taxonomy already has; `runs` returns why the detector cannot run a regex,
    or None when it can.
    """

    known = frozenset(built_in)
    rules: list[Rule] = []
    excluded: list[tuple[str, str]] = []
    entities: dict[str, tuple[str, str]] = {}
    global_filter = read_filter(str(upstream.get("filter", "")))

    if isinstance(global_filter, str) or beyond_stop_lists(global_filter):
        raise ValueError(f"the global filter is not one the converter evaluates: {global_filter!r}")

    for spec in upstream["rules"]:
        rule_id = spec["id"]
        family = _FAMILY_RE.sub("", rule_id)
        override = overrides.get(rule_id) or overrides.get(family) or {}
        reason = override.get("exclude") or _unrunnable(spec, family, runs, identifies=not override)

        if reason:
            excluded.append((rule_id, reason))
            continue

        checks = read_filter(str(spec.get("filter", "")))
        program = None

        if isinstance(checks, str):
            try:
                parse(str(spec["filter"]), compile_pattern)
            except (ValueError, re.error) as error:
                excluded.append((rule_id, f"{checks}, nor reads as a filter program ({error})"))
                continue

            checks, program = Checks(), str(spec["filter"])

        entity = override.get("entity") or family.replace("-", "_")
        rule = Rule(
            id=rule_id,
            entity=entity,
            regex=spec["regex"],
            keywords=sorted({keyword.lower() for keyword in spec.get("keywords", [])}),
            score=SCORES[spec.get("confidence", "medium")],
            secret_group=spec.get("secretGroup", 0),
            specificity=spec.get("specificity", SPECIFICITY),
            min_entropy=checks.min_entropy,
            min_entropy_exclusive=checks.min_entropy_exclusive,
            max_token_ratio=checks.max_token_ratio,
            stop_patterns=[
                _without_key_shape(pattern, spec["regex"]) for pattern in checks.stop_patterns
            ],
            stop_words=checks.stop_words,
            require_patterns=checks.require_patterns,
            require_words=checks.require_words,
            dropped=sorted(
                {*checks.dropped, *_dropped_fields(spec)},
            ),
            generic=bool(override.get("generic")),
            filter=program,
        )
        rules.append(rule)

        if entity not in known and entity not in entities:
            entities[entity] = (override.get("parent") or _parent(family), spec["description"])

    return Corpus(
        rules=sorted(rules, key=lambda rule: rule.id),
        excluded=sorted(excluded),
        entities=dict(sorted(entities.items())),
        stop_patterns=global_filter.stop_patterns,
        stop_words=global_filter.stop_words,
    )


def update(folder: Path = CORPUS) -> Corpus:
    """Convert the file `folder/source.toml` pins and write the corpus into `folder`; return it.

    Raises `SystemExit`, writing nothing, when a fetched file does not match its pinned sha256.
    """

    source = tomllib.loads((folder / "source.toml").read_text(encoding="utf-8"))
    upstream = tomllib.loads(_fetch(source, "rules").decode("utf-8"))
    licence = _fetch(source, "license")
    words = _fetch(source, "words")
    overrides = tomllib.loads((folder / "overrides.toml").read_text(encoding="utf-8"))
    built_in = tomllib.loads(
        resources.files("shtum").joinpath("taxonomy", "entities.toml").read_text(encoding="utf-8"),
    )
    corpus = convert(upstream, overrides, built_in, runs_on_both_engines)

    (folder / "rules.toml").write_text(
        render_rules(corpus, source, fingerprint()),
        encoding="utf-8",
    )
    (folder / "entities.toml").write_text(render_entities(corpus), encoding="utf-8")
    (folder / "LICENSE").write_bytes(licence)
    (folder / "words.txt.gz").write_bytes(words)

    return corpus


def render_rules(corpus: Corpus, source: Mapping[str, str], fingerprint: str) -> str:
    """The corpus rules file: where it came from, the global filter, every rule, every exclusion."""

    lines = [
        "# Converted by scripts/convert_rules.py from the upstream rule file named below; do not edit.",
        "",
        "[source]",
        *(
            f"{key} = {_toml(source[key])}"
            for key in ("name", "version", "commit", "url", "license")
        ),
        f"sha256 = {_toml(source['rules_sha256'])}",
        f"converted_by = {_toml(fingerprint)}",
        "",
        "[filter]",
        f"stop_patterns = {_toml(corpus.stop_patterns)}",
        f"stop_words = {_toml(corpus.stop_words)}",
    ]

    for rule in corpus.rules:
        lines += ["", "[[rules]]"]
        lines += [
            f"{key} = {_toml(value)}"
            for key, value in vars(rule).items()
            if value is not None
            and value != []
            and not (key in _DEFAULTS and value == _DEFAULTS[key])
        ]

    for rule_id, reason in corpus.excluded:
        lines += ["", "[[excluded]]", f"id = {_toml(rule_id)}", f"reason = {_toml(reason)}"]
        lines += ["secret = false"] if reason == NOT_A_SECRET else []

    return "\n".join(lines) + "\n"


def render_entities(corpus: Corpus) -> str:
    """The provider entities file the taxonomy loads: each entity's parent and description."""

    lines = ["# Provider entities the vendored rules report; written by scripts/convert_rules.py."]

    for entity, (parent, description) in corpus.entities.items():
        lines += [
            "",
            f"[{entity}]",
            f"parents = {_toml([parent])}",
            f"description = {_toml(description)}",
        ]

    return "\n".join(lines) + "\n"


def report(corpus: Corpus) -> str:
    """A readable summary: rules kept, excluded with reasons, checks dropped, rules run in Python."""

    reasons = Counter(reason for _, reason in corpus.excluded)
    dropped = Counter(check for rule in corpus.rules for check in rule.dropped)
    in_python = python_only(corpus.rules)
    lines = [f"{len(corpus.rules)} rules converted, {len(corpus.excluded)} excluded"]
    lines += [f"  excluded, {reason}: {count}" for reason, count in sorted(reasons.items())]
    lines += [
        f"  converted without the {check} check: {count}"
        for check, count in sorted(dropped.items())
    ]
    lines += [
        f"  run in Python under {engine}, which cannot run their regex as Python reads it: {len(ids)}"
        for engine, ids in in_python.items()
        if ids
    ]
    lines += [f"  {rule_id}: {reason}" for rule_id, reason in corpus.excluded]
    lines += [
        f"  {rule.id}: converted without the {', '.join(rule.dropped)} check"
        for rule in corpus.rules
        if rule.dropped
    ]
    lines += [
        f"  {rule_id}: runs in Python under {engine}"
        for engine, ids in in_python.items()
        for rule_id in ids
    ]

    return "\n".join(lines)


def python_only(rules: Iterable[Rule]) -> dict[str, list[str]]:
    """The ids of the rules each engine cannot run as Python reads them, in order, per engine."""

    columns = {engine: Column([""], engine) for engine in sorted(ENGINES)}

    return {
        engine: [
            rule.id
            for rule in rules
            if (pattern := engine_pattern(rule.regex, engine)) is None
            or column.search(pattern) is None
        ]
        for engine, column in columns.items()
    }


def converter_sources() -> list[Path]:
    """The files a conversion is made from: this script and the `rule_corpus` modules it runs."""

    return [Path(__file__), *sorted((Path(__file__).parent / "rule_corpus").glob("*.py"))]


def fingerprint() -> str:
    """The sha256 of the converter's sources, recorded in the corpus it writes."""

    digest = hashlib.sha256()

    for source in converter_sources():
        digest.update(source.read_bytes())

    return digest.hexdigest()


def runs_on_both_engines(regex: str) -> str | None:
    """Return why RE2 or the rule detector cannot run `regex`, or None when both can."""

    try:
        pc.call_function("match_substring_regex", [pa.array([""])], pc.MatchSubstringOptions(regex))
    except pa.ArrowInvalid as error:
        return f"is outside RE2 ({str(error).splitlines()[0]})"

    try:
        compile_pattern(regex)
    except (ValueError, re.error) as error:
        return f"does not translate to Python ({error})"

    return None


_DEFAULTS = {
    "secret_group": 0,
    "specificity": SPECIFICITY,
    "min_entropy_exclusive": False,
    "generic": False,
}


def _unrunnable(
    spec: Mapping[str, object],
    family: str,
    runs: Callable[[str], str | None],
    *,
    identifies: bool,
) -> str:
    if "regex" not in spec:
        return "matches file paths only"

    if identifies and _IDENTIFIER_RE.search(family):
        return NOT_A_SECRET

    problem = runs(str(spec["regex"]))

    return f"regex {problem}" if problem else ""


def _dropped_fields(spec: Mapping[str, Any]) -> list[str]:
    components = spec.get("components", [])
    required = [part for part in components if not part.get("optional")]

    return [*(["companion match"] if required else []), *(["file path"] if "path" in spec else [])]


def _parent(family: str) -> str:
    words = family.split("-")

    if "password" in words:
        return "password"

    if "private" in words and "key" in words:
        return "private_key"

    if {"token", "pat", "cookie", "session", "oauth", "bearer"} & set(words):
        return "access_token"

    return "api_key"


def _without_key_shape(pattern: str, regex: str) -> str:
    if _LITERAL_RE.fullmatch(pattern) and compile_pattern(regex).search(pattern):
        return f"\\x{ord(pattern[0]):02x}{pattern[1:]}"

    return pattern


def _toml(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"

    if isinstance(value, list):
        return "[" + ", ".join(_toml(item) for item in value) + "]"

    if isinstance(value, float):
        return repr(value)

    return json.dumps(value, ensure_ascii=False) if isinstance(value, str) else str(value)


def _fetch(source: Mapping[str, str], file: str) -> bytes:
    repository = source["url"].replace("https://github.com/", "https://raw.githubusercontent.com/")
    url = f"{repository}/{source['commit']}/{source[f'{file}_path']}"

    with urllib.request.urlopen(url, timeout=60) as response:
        body = response.read()

    if hashlib.sha256(body).hexdigest() != source[f"{file}_sha256"]:
        raise SystemExit(
            f"{url}: sha256 does not match the pinned {source[f'{file}_sha256']}; nothing written",
        )

    return body


if __name__ == "__main__":
    print(report(update()))
