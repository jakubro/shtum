"""The SARIF report: one result per item, as SARIF 2.1.0 JSON."""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from typing import Any
from urllib.parse import quote

from ._item import Item, in_values
from .. import __version__
from ..detectors import Adjudicator
from ..scanner._contract import Detector


_SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
_INDENT = 2


def sarif(
    items: Sequence[Item],
    encoding: str,
    detectors: Sequence[Detector] = (),
    adjudicator: Adjudicator | None = None,
) -> str:
    """Return the items as SARIF 2.1.0 JSON, `detectors` and `adjudicator` listed as extensions."""

    results = []

    for item in items:
        location: dict[str, Any] = {
            "physicalLocation": {
                "artifactLocation": {"uri": quote(os.fsencode(item.path))},
                "region": (
                    {"startLine": 1}
                    if item.field is not None
                    else {"startLine": item.line, "startColumn": item.column}
                ),
            },
        }

        if item.field is not None:
            location["logicalLocations"] = [{"fullyQualifiedName": item.field, "kind": "member"}]

        result: dict[str, Any] = {
            "ruleId": item.entity,
            "level": "error" if item.special_use is None else "note",
            "message": {"text": _message(item)},
            "locations": [location],
        }

        if item.accepted:
            result["suppressions"] = [
                {"kind": "external", "justification": "accepted by the allow file"},
            ]

        results.append(result)

    components = [_component(detector, "detector") for detector in detectors]

    if adjudicator is not None:
        components.append(_component(adjudicator, "adjudicator"))

    tool: dict[str, Any] = {
        "driver": {
            "name": "shtum",
            "version": __version__,
            "informationUri": "https://github.com/jakubro/shtum",
        },
    }

    if components:
        tool["extensions"] = components

    log = {
        "version": "2.1.0",
        "$schema": _SARIF_SCHEMA,
        "runs": [
            {
                "tool": tool,
                "columnKind": "unicodeCodePoints",
                "results": results,
            },
        ],
    }

    text = json.dumps(log, indent=_INDENT, ensure_ascii=False)

    try:
        text.encode(encoding)
    except UnicodeEncodeError:
        text = json.dumps(log, indent=_INDENT)

    return text + "\n"


def _component(added: Detector | Adjudicator, role: str) -> dict[str, Any]:
    kind = type(added)

    return {
        "name": added.name,
        "fullName": f"{kind.__module__}.{kind.__qualname__}",
        "properties": {"role": role},
    }


def _message(item: Item) -> str:
    if item.named:
        held = f"the name {item.field} holds {item.entity}"
    elif item.values:
        held = f"{item.field} holds {item.entity} {in_values(item.values)}"
    elif item.field is not None:
        held = f"{item.field} holds {item.entity}"
    else:
        held = item.entity

    excerpt = f": {item.excerpt}" if item.excerpt else ""
    special = f"; reported, not counted: {item.special_use}" if item.special_use else ""

    return f"{held} (score {item.score:.2f}){excerpt}{special}"
