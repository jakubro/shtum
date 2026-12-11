"""Kingfisher's secret rules as a value detector, behind the `kingfisher` extra."""

from __future__ import annotations

import re
import tomllib
from collections.abc import Sequence
from importlib import resources
from typing import TYPE_CHECKING

from ..types import Finding


if TYPE_CHECKING:
    import kingfisher_sdk


__all__ = ["Kingfisher"]

_CORPUS = resources.files("shtum").joinpath("detectors", "rules", "corpus")
_CONVERTED = tomllib.loads(_CORPUS.joinpath("rules.toml").read_text(encoding="utf-8"))
_RULES = _CONVERTED["rules"]
_OVERRIDES = tomllib.loads(_CORPUS.joinpath("overrides.toml").read_text(encoding="utf-8"))
_BETTERLEAKS = {
    **{f"betterleaks.{spec['id']}": spec["entity"] for spec in _RULES},
    **{
        f"betterleaks.{rule_id}": spec["entity"]
        for rule_id, spec in _OVERRIDES.items()
        if "entity" in spec
    },
}
_VARIANT_RE = re.compile(r"\.\d+$")
_NOT_SECRETS = frozenset(
    f"betterleaks.{rule_id}"
    for entry in _CONVERTED["excluded"]
    if entry.get("secret") is False
    for rule_id in (entry["id"], _VARIANT_RE.sub("", entry["id"]))
)
_SCORES = {"high": 0.9, "medium": 0.7, "low": 0.5}
_WIDE = (("utf-16-le", 2), ("utf-16-be", 2), ("utf-32-le", 4), ("utf-32-be", 4))
_FALLBACK = "credential"


class Kingfisher:
    """Reports what Kingfisher's rules find, never checking a secret with its provider.

    `rules=None` loads Kingfisher's built-in rules. A rule Kingfisher takes from Betterleaks
    reports the entity shtum's rule corpus gives it or its rule family; one the corpus leaves out
    as an identifier or a public value is not reported, and any other rule reports `credential`.
    Each finding spans the secret and names its rule as `kingfisher:<rule id>`; a finding
    Kingfisher marks invisible, a part another rule needs, is not reported. Where Kingfisher read a
    value as UTF-16 or UTF-32, the finding spans the secret's characters there, and a secret that
    cannot be placed in the text is not reported.
    """

    def __init__(self, rules: kingfisher_sdk.Rules | None = None) -> None:
        try:
            from kingfisher_sdk import Scanner
        except ImportError as error:
            raise ImportError(
                "the Kingfisher adapter needs its extra: pip install shtum[kingfisher]",
            ) from error

        self._scanner = Scanner(rules)

    @property
    def name(self) -> str:
        """`kingfisher`."""

        return "kingfisher"

    @property
    def entities(self) -> frozenset[str]:
        """Every entity the rule corpus gives a Betterleaks rule, and the fallback `credential`."""

        return frozenset({*_BETTERLEAKS.values(), _FALLBACK})

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Return Kingfisher's findings in each text, one list per text, in order."""

        return [self._findings(text) for text in texts]

    def _findings(self, text: str) -> list[Finding]:
        data = text.encode(errors="surrogatepass")
        findings = []

        for found in self._scanner.scan(data):
            span = _span(text, data, found)

            if found.visible and span and _VARIANT_RE.sub("", found.rule_id) not in _NOT_SECRETS:
                findings.append(
                    Finding(
                        _entity(found.rule_id),
                        *span,
                        _SCORES[found.confidence],
                        f"kingfisher:{found.rule_id}",
                    ),
                )

        return findings


def _entity(rule_id: str) -> str:
    return _BETTERLEAKS.get(_family(rule_id), _FALLBACK)


def _family(rule_id: str) -> str:
    return rule_id if rule_id in _BETTERLEAKS else _VARIANT_RE.sub("", rule_id)


def _span(text: str, data: bytes, found: kingfisher_sdk.Finding) -> tuple[int, int] | None:
    start = _code_points(data, found.location["start_offset"])
    end = _code_points(data, found.location["end_offset"])

    if found.is_base64_encoded or text[start:end] == found.secret:
        return start, end

    # Kingfisher reads a UTF-16 or UTF-32 value whole, so its offsets count the decoded characters.
    for encoding, width in _WIDE:
        needle = found.secret.encode(encoding).decode(errors="replace")
        places = [match.start() for match in re.finditer(re.escape(needle), text)]

        if places:
            at = min(places, key=lambda place: abs(place - start * width))

            return at, at + len(needle)

    return None


def _code_points(data: bytes, offset: int) -> int:
    return len(data[:offset].decode(errors="surrogatepass"))
