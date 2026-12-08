"""Convert the Text Anonymization Benchmark's court judgments into labelled strings."""

from __future__ import annotations

import json
import re
from pathlib import Path

from shtum.eval import LabelledString, Span
from .records import Outputs


def convert(source: Path) -> tuple[Outputs, dict[str, object]]:
    """Convert the judgments into strings labelled with their first annotator's person names."""

    documents = json.loads(source.read_text(encoding="utf-8"))
    strings = []

    for document in documents:
        first = min(document["annotations"], key=lambda name: int(re.sub(r"\D", "", name)))
        text = document["text"]
        spans = sorted(
            (mention["start_offset"], mention["end_offset"])
            for mention in document["annotations"][first]["entity_mentions"]
            if mention["entity_type"] == "PERSON"
        )
        strings.append(
            LabelledString(text, tuple(Span(start, end, "person_name") for start, end in spans)),
        )

    conversion = {
        "label_map": {"PERSON": "person_name"},
        "dropped_labels": ["CODE", "DATETIME", "DEM", "LOC", "MISC", "ORG", "QUANTITY"],
        "annotator": "each document's lowest-numbered annotator, the first in the file",
    }

    return {"strings": strings}, conversion
