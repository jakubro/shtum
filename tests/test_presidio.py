"""Presidio's recognizers report through shtum's taxonomy, offline and faithful to its analyzer."""

from __future__ import annotations

import inspect
import random
import socket
import string
import sys
import tomllib
from pathlib import Path

import presidio_analyzer.predefined_recognizers as predefined
import pytest
import tldextract
from presidio_analyzer import (
    AnalyzerEngine,
    EntityRecognizer,
    Pattern,
    PatternRecognizer,
    RecognizerRegistry,
)
from presidio_analyzer.nlp_engine import NerModelConfiguration, NoOpNlpEngine
from presidio_analyzer.recognizer_registry import RecognizerRegistryProvider

from shtum import Finding, Scanner
from shtum.detectors import Credentials
from shtum.extras.presidio import Presidio


REPO_ROOT = Path(__file__).resolve().parents[1]
MAPPING = tomllib.loads(
    (REPO_ROOT / "src" / "shtum" / "extras" / "presidio.toml").read_text(encoding="utf-8"),
)
CRYPT = string.ascii_letters + string.digits + "./"
MODEL_LOADING = "presidio_analyzer.predefined_recognizers.ner."
WITHOUT_EMAIL = (
    "card 4111 1111 1111 1111 from 192.0.2.17, ssn 536-90-4417, iban DE89 3704 0044 0532 0130 00, "
    "device 02:1a:2b:3c:4d:5e, on 2026-10-24, see https://example.org"
)


@pytest.fixture(scope="module")
def presidio() -> Presidio:
    """The default adapter, built once per module."""

    return Presidio()


def analyzer(*recognizers: EntityRecognizer, predefined_too: bool = False) -> AnalyzerEngine:
    """A Presidio analyzer with no NLP model: `recognizers`, plus the predefined ones if asked."""

    engine = NoOpNlpEngine(models=[{"lang_code": "en", "model_name": "no_op"}])
    provider = RecognizerRegistryProvider(registry_configuration={"supported_languages": ["en"]})
    registry = provider.create_recognizer_registry()

    if not predefined_too:
        registry.recognizers = []

    registry.remove_recognizer("EmailRecognizer")

    for recognizer in recognizers:
        registry.add_recognizer(recognizer)

    return AnalyzerEngine(registry=registry, nlp_engine=engine, supported_languages=["en"])


def quokka_ids(entity: str = "QUOKKA_ID") -> PatternRecognizer:
    """A recognizer reporting `entity` for invented `QK-` and six digits."""

    return PatternRecognizer(
        supported_entity=entity,
        patterns=[Pattern("quokka", r"\bQK-\d{6}\b", 0.6)],
    )


class TestJoins:
    def test_presidio_findings_appear_beside_shtums_on_its_taxonomy(
        self,
        presidio: Presidio,
    ) -> None:
        bcrypt = "$2" + "b$12$" + "".join(random.Random(5).choices(CRYPT, k=53))
        text = f"mail ada@example.org, hash {bcrypt}"

        assert [
            (f.entity, f.detector, text[f.start : f.end])
            for f in Scanner([presidio, Credentials()]).scan(text)
        ] == [
            ("email_address", "presidio:EMAIL_ADDRESS", "ada@example.org"),
            ("password_hash", "credentials", bcrypt),
        ]

    @pytest.mark.parametrize(
        ("value", "entity", "kind"),
        [
            ("4111 1111 1111 1111", "payment_card_number", "CREDIT_CARD"),
            ("192.0.2.17", "ip_address", "IP_ADDRESS"),
            ("536-90-4417", "us_ssn", "US_SSN"),
            ("DE89 3704 0044 0532 0130 00", "iban", "IBAN_CODE"),
        ],
    )
    def test_each_type_is_reported_as_its_shtum_entity(
        self,
        presidio: Presidio,
        value: str,
        entity: str,
        kind: str,
    ) -> None:
        found = presidio.detect([f"value: {value}."])[0]

        assert [(f.entity, f.detector, f.start, f.end) for f in found] == [
            (entity, f"presidio:{kind}", 7, 7 + len(value)),
        ]

    def test_dates_urls_places_and_organisations_are_dropped(self, presidio: Presidio) -> None:
        places = analyzer(quokka_ids("LOCATION"), quokka_ids("ORGANIZATION"))

        assert presidio.detect(["on 2026-10-24, see https://example.org"]) == [[]]
        assert Presidio(places).detect(["QK-123456"]) == [[]]


class TestUnmapped:
    def test_a_type_the_mapping_lacks_is_reported_as_personal_and_listed(self) -> None:
        adapter = Presidio(analyzer(quokka_ids()))

        assert adapter.unmapped == {"QUOKKA_ID"}
        assert adapter.detect(["member QK-123456"]) == [
            [Finding("personal", 7, 16, 0.6, "presidio:QUOKKA_ID")],
        ]

    def test_a_type_reported_only_in_another_language_is_not_listed(self) -> None:
        models = [{"lang_code": code, "model_name": "no_op"} for code in ("en", "es")]
        registry = RecognizerRegistry(supported_languages=["en", "es"])
        registry.add_recognizer(quokka_ids("LOCATION"))
        registry.add_recognizer(
            PatternRecognizer(
                supported_entity="QUOKKA_ID",
                patterns=[Pattern("quokka", r"\bQK-\d{6}\b", 0.6)],
                supported_language="es",
            ),
        )
        engine = AnalyzerEngine(
            registry=registry,
            nlp_engine=NoOpNlpEngine(models=models),
            supported_languages=["en", "es"],
        )

        assert Presidio(engine).unmapped == frozenset()
        assert Presidio(engine, language="es").unmapped == {"QUOKKA_ID"}

    def test_every_predefined_presidio_type_is_mapped_or_dropped(self) -> None:
        types = set()
        model_loading = set()

        for name, recognizer in inspect.getmembers(predefined, inspect.isclass):
            if recognizer.__module__.startswith(MODEL_LOADING):
                model_loading.add(name)
                continue

            try:
                types.update(recognizer().supported_entities)
            except (ImportError, TypeError, ValueError):
                continue

        gliner = NerModelConfiguration().model_to_presidio_entity_mapping
        assert gliner is not None
        types.update(gliner.values())
        types.update(predefined.HuggingFaceNerRecognizer.DEFAULT_LABEL_MAPPING.values())
        types.update(predefined.MedicalNERRecognizer.ENTITIES)
        known = set(MAPPING["entities"]) | set(MAPPING["dropped"]["types"])

        assert model_loading == {
            "GLiNERRecognizer",
            "HuggingFaceNerRecognizer",
            "MedicalNERRecognizer",
        }
        assert len(types) > 60
        assert sorted(types - known) == []


class TestFaithful:
    def test_spans_and_types_match_presidios_own_analyzer(self) -> None:
        stock = analyzer(predefined_too=True)
        expected = sorted(
            (r.start, r.end, r.entity_type)
            for r in stock.analyze(WITHOUT_EMAIL, language="en")
            if r.entity_type not in {"DATE_TIME", "URL"}
        )
        found = Presidio(stock).detect([WITHOUT_EMAIL])[0]

        assert len(expected) >= 5
        assert (
            sorted((f.start, f.end, f.detector.removeprefix("presidio:")) for f in found)
            == expected
        )

    def test_an_email_is_checked_against_the_public_suffix_list(self) -> None:
        text = "ada@example.org and bob@example.notasuffix"

        assert [text[f.start : f.end] for f in Presidio().detect([text])[0]] == ["ada@example.org"]

    def test_another_language_gets_its_own_recognizers(self) -> None:
        text = "correo ada@example.org"

        assert [
            (f.entity, text[f.start : f.end]) for f in Presidio(language="es").detect([text])[0]
        ] == [
            ("email_address", "ada@example.org"),
        ]


class TestOffline:
    def test_the_default_adapter_never_opens_a_connection(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: Path,
    ) -> None:
        attempts: list[object] = []

        def refuse(*args: object, **kwargs: object) -> None:
            attempts.append(args[:1])

            raise OSError("no network in this test")

        # tldextract's shared extractor keeps a list it already loaded; a fresh one has to fetch.
        monkeypatch.setattr(
            tldextract.tldextract,
            "TLD_EXTRACTOR",
            tldextract.TLDExtract(cache_dir=str(tmp_path)),
        )
        monkeypatch.setattr(socket, "getaddrinfo", refuse)
        monkeypatch.setattr(socket.socket, "connect", refuse)
        found = Presidio().detect(["mail ada@example.org"])[0]

        assert [f.entity for f in found] == ["email_address"]
        assert attempts == []

    def test_without_the_extra_the_install_is_named(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(sys.modules, "presidio_analyzer", None)

        with pytest.raises(
            ImportError,
            match=r"pip install shtum\[presidio\]",
        ):
            Presidio()
