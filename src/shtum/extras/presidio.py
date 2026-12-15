"""Presidio's recognizers as a value detector, behind the `presidio` extra."""

from __future__ import annotations

import tomllib
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ._jit_warning import without_jit_script_warning
from .. import _data
from ..types import Finding


if TYPE_CHECKING:
    from presidio_analyzer import AnalyzerEngine


__all__ = ["Presidio"]

_MAPPING = tomllib.loads(_data.read_text("extras/presidio.toml"))
_ENTITIES: dict[str, str] = _MAPPING["entities"]
_DROPPED = frozenset(_MAPPING["dropped"]["types"])
_FALLBACK = "personal"


class Presidio:
    """Reports what a Presidio analyzer finds, each Presidio type mapped onto shtum's taxonomy.

    `analyzer=None` runs Presidio's predefined recognizers for `language` with no NLP model, and
    checks email domains against the public-suffix list tldextract ships, so nothing is downloaded
    or fetched. Dates, URLs, places and organisation identifiers are dropped; a type the mapping
    does not know is reported as `personal` and listed in `unmapped`. Each finding names its type
    as `presidio:<TYPE>`.
    """

    def __init__(self, analyzer: AnalyzerEngine | None = None, *, language: str = "en") -> None:
        self._analyzer = _default_analyzer(language) if analyzer is None else analyzer
        self._language = language
        reported = set(self._analyzer.get_supported_entities(language))
        self._unmapped = frozenset(reported - set(_ENTITIES) - _DROPPED)

    @property
    def name(self) -> str:
        """`presidio`."""

        return "presidio"

    @property
    def entities(self) -> frozenset[str]:
        """Every entity the mapping reports, and the fallback `personal`."""

        return frozenset({*_ENTITIES.values(), _FALLBACK})

    @property
    def unmapped(self) -> frozenset[str]:
        """The Presidio types the analyzer can report that are reported as `personal`."""

        return self._unmapped

    def detect(self, texts: Sequence[str]) -> list[list[Finding]]:
        """Return Presidio's findings in each text, one list per text, in order."""

        return [
            [
                Finding(
                    _ENTITIES.get(result.entity_type, _FALLBACK),
                    result.start,
                    result.end,
                    result.score,
                    f"presidio:{result.entity_type}",
                )
                for result in self._analyzer.analyze(text, language=self._language)
                if result.entity_type not in _DROPPED
            ]
            for text in texts
        ]


def _default_analyzer(language: str) -> AnalyzerEngine:
    try:
        import tldextract

        with without_jit_script_warning():
            from presidio_analyzer import AnalyzerEngine
            from presidio_analyzer.nlp_engine import NoOpNlpEngine
            from presidio_analyzer.predefined_recognizers import EmailRecognizer
            from presidio_analyzer.recognizer_registry import RecognizerRegistryProvider
    except ImportError as error:
        raise ImportError(
            "the Presidio adapter needs its extra: pip install shtum[presidio]",
        ) from error

    suffixes = tldextract.TLDExtract(
        cache_dir=None,
        suffix_list_urls=(),
    )

    # Presidio's own check calls tldextract's module-level extractor, which fetches the suffix list.
    class OfflineEmail(EmailRecognizer):
        def validate_result(self, pattern_text: str) -> bool:
            return suffixes(pattern_text).fqdn != ""

    model = {
        "lang_code": language,
        "model_name": "no_op",
    }
    engine = NoOpNlpEngine(models=[model])
    provider = RecognizerRegistryProvider(
        registry_configuration={"supported_languages": [language]},
    )
    registry = provider.create_recognizer_registry()
    registry.remove_recognizer("EmailRecognizer")
    registry.add_recognizer(OfflineEmail(supported_language=language))

    return AnalyzerEngine(registry=registry, nlp_engine=engine, supported_languages=[language])
