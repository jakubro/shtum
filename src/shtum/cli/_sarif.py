"""The SARIF report: one result per item, as SARIF 2.1.0 JSON."""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from typing import Any
from urllib.parse import quote

from ._item import Item, in_values
from .. import __version__


_SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"


def sarif(items: Sequence[Item], encoding: str) -> str:
    """Return the items as SARIF 2.1.0 JSON."""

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

    log = {
        "version": "2.1.0",
        "$schema": _SARIF_SCHEMA,
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "shtum",
                        "version": __version__,
                        "informationUri": "https://github.com/jakubro/shtum",
                    },
                },
                "columnKind": "unicodeCodePoints",
                "results": results,
            },
        ],
    }

    text = json.dumps(log, indent=2, ensure_ascii=False)

    try:
        text.encode(encoding)
    except UnicodeEncodeError:
        text = json.dumps(log, indent=2)

    return text + "\n"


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
