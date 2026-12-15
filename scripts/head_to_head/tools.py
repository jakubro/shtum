"""Run the tools compared with shtum: its NER extra, Presidio, and the secret scanners."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import tomllib
from collections import Counter
from collections.abc import Mapping, Sequence
from functools import cache, partial
from pathlib import Path
from typing import Any, cast

from .work import THREADS, parallel, saved


def ner_verdicts(fields: list[Any]) -> list[str | None]:
    """Return the built-in entity each field's verdict names with the NER extra added."""

    from tests.eval._harness import built_in_entity

    return [v.entity and built_in_entity(v.entity) for v in _ner_scanner().classify(fields)]


def ner_findings(texts: list[str]) -> list[list[Any]]:
    """Return the findings of each text with the NER extra added."""

    return _ner_scanner().scan_values(texts)


def ner_sentences(texts: list[str]) -> list[list[Any]]:
    """Return the findings of each sentence with the NER extra added, in its default batches."""

    return _sentence_scanner().scan_values(texts)


def default_findings(texts: list[str]) -> list[list[Any]]:
    """Return the findings of each text from the detectors the package ships."""

    from tests.eval._harness import SCANNER

    return SCANNER.scan_values(texts)


def presidio_findings(texts: list[str], characters: int) -> list[list[Any]]:
    """Return the findings of each text from Presidio run as a detector.

    Presidio's own results are kept keyed by its pins and the texts, in chunks of at most
    `characters`, and read through shtum's adapter afresh; a text the scanner decodes out of one is
    analyzed afresh.
    """

    from shtum import Scanner
    from shtum.extras.presidio import Presidio

    results = parallel(presidio_results, texts, characters, pinned=True)
    supported = saved("presidio-supported", "en", _supported, pinned=True)
    replayed = _Replayed(supported, dict(zip(texts, results, strict=True)))

    return Scanner([Presidio(cast("Any", replayed))]).scan_values(texts)


def presidio_results(texts: list[str]) -> list[list[tuple[str, int, int, float]]]:
    """Return the type, span and score of each result Presidio's analyzer gives for each text."""

    return [
        [(r.entity_type, r.start, r.end, r.score) for r in _analyzer().analyze(text, language="en")]
        for text in texts
    ]


def presidio_verdicts(fields: list[Any]) -> list[tuple[str | None, str | None]]:
    """Return each field's entity as presidio-structured and as most of its values name it.

    Presidio's own types are kept keyed by its pins and the fields, and mapped onto shtum's afresh.
    """

    return [
        (_mapped(structured), _mapped(majority))
        for structured, majority in parallel(presidio_types, fields, pinned=True)
    ]


def presidio_types(fields: list[Any]) -> list[tuple[str | None, str | None]]:
    """Return each field's type as presidio-structured names it and as most values hold it."""

    import pandas as pd
    from presidio_analyzer import BatchAnalyzerEngine, RecognizerResult
    from presidio_structured import PandasAnalysisBuilder

    analyzer = _analyzer()
    builder = PandasAnalysisBuilder(analyzer, batch_size=64)
    batch = BatchAnalyzerEngine(analyzer)
    types: list[tuple[str | None, str | None]] = []

    for field in fields:
        values = [str(value) for value in field.values if value is not None and str(value).strip()]
        name = str(field.path[-1]) or "column"

        if not values:
            types.append((None, None))
            continue

        structured = builder.generate_analysis(pd.DataFrame({name: values})).entity_mapping
        results = next(iter(batch.analyze_dict({name: values}, language="en", batch_size=64)))
        found = cast("list[list[RecognizerResult]]", results.recognizer_results)
        tops = Counter(max(each, key=_score).entity_type for each in found if each)
        top, count = tops.most_common(1)[0] if tops else (None, 0)
        types.append((structured.get(name), top if 2 * count > len(values) else None))

    return types


def scanner_spans(texts: Sequence[str]) -> dict[str, list[list[tuple[int, int]]]]:
    """Return the spans each secret scanner finds in each text, by scanner.

    Each scanner's spans are kept keyed by its pin and the texts, not by shtum's code.
    """

    return {
        "Betterleaks": saved(
            "betterleaks",
            texts,
            partial(_leaks, "betterleaks", texts),
            pinned=True,
        ),
        "gitleaks": saved("gitleaks", texts, partial(_leaks, "gitleaks", texts), pinned=True),
        "Kingfisher": parallel(kingfisher_spans, texts, pinned=True),
    }


def kingfisher_spans(texts: list[str]) -> list[list[tuple[int, int]]]:
    """Return the spans Kingfisher finds in each text, in code points."""

    spans = []

    for text in texts:
        data = text.encode()
        spans.append(
            [
                (
                    len(data[: f.location["start_offset"]].decode(errors="replace")),
                    len(data[: f.location["end_offset"]].decode(errors="replace")),
                )
                for f in _kingfisher().scan(data)
                if f.visible
            ],
        )

    return spans


@cache
def _ner_scanner() -> Any:
    from shtum import Scanner
    from shtum.extras.ner import NER as NamedEntities

    # A batch pads every window to its longest; CredData windows reach thousands of subword tokens
    return Scanner([*Scanner().detectors, NamedEntities(batch_size=1)])


@cache
def _analyzer() -> Any:
    from presidio_analyzer import AnalyzerEngine

    return AnalyzerEngine()


@cache
def _kingfisher() -> Any:
    import kingfisher_sdk

    return kingfisher_sdk.Scanner(None)


def _supported() -> list[str]:
    return _analyzer().get_supported_entities("en")


class _Replayed:
    def __init__(self, supported: list[str], results: dict[str, list[Any]]) -> None:
        self._supported = supported
        self._results = results

    def get_supported_entities(self, language: str) -> list[str]:
        return self._supported

    def analyze(self, text: str, language: str) -> list[Any]:
        from presidio_analyzer import RecognizerResult

        if text in self._results:
            return [RecognizerResult(*result) for result in self._results[text]]
        else:
            return _analyzer().analyze(text, language=language)


@cache
def _sentence_scanner() -> Any:
    from shtum import Scanner
    from shtum.extras.ner import NER as NamedEntities

    return Scanner([*Scanner().detectors, NamedEntities()])


def _score(result: Any) -> float:
    return result.score


def _mapped(presidio_type: str | None) -> str | None:
    from tests.eval._harness import built_in_entity

    mapping = _presidio_mapping()

    if presidio_type is None or presidio_type in mapping["dropped"]["types"]:
        return None

    return built_in_entity(mapping["entities"].get(presidio_type, "personal"))


@cache
def _presidio_mapping() -> dict[str, Any]:
    from importlib import resources

    return tomllib.loads(
        resources.files("shtum.extras").joinpath("presidio.toml").read_text(encoding="utf-8"),
    )


def _leaks(binary: str, texts: Sequence[str]) -> list[list[tuple[int, int]]]:
    spans: list[list[tuple[int, int]]] = [[] for _ in texts]

    with tempfile.TemporaryDirectory() as work:
        folder = Path(work, "texts")
        folder.mkdir()

        for index, text in enumerate(texts):
            (folder / f"{index}.txt").write_text(text, encoding="utf-8")

        report = Path(work, "report.json")
        subprocess.run(
            [
                binary,
                "dir",
                str(folder),
                "-f",
                "json",
                "-r",
                str(report),
                "--no-banner",
                "--exit-code",
                "0",
            ],
            check=True,
            capture_output=True,
            env={**os.environ, "GOMAXPROCS": str(THREADS)},
        )

        for finding in json.loads(report.read_text(encoding="utf-8") or "[]"):
            index = int(Path(finding["File"]).stem)
            spans[index].append(_located(texts[index], finding))

    return spans


def _located(text: str, finding: Mapping[str, Any]) -> tuple[int, int]:
    starts = [0, *(i + 1 for i, char in enumerate(text) if char == "\n")]
    line = starts[min(finding["StartLine"], len(starts)) - 1]
    secret = finding.get("Secret") or finding.get("Match") or ""
    at = text.find(secret, line) if secret else -1

    if at != -1:
        return at, at + len(secret)

    last = starts[min(finding["EndLine"], len(starts)) - 1]
    end = text.find("\n", last)

    return line, len(text) if end == -1 else end
