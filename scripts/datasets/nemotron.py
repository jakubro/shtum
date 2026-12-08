"""Convert Nemotron-PII's synthetic documents into labelled strings and `Label: value` fields."""

from __future__ import annotations

import ast
import re
from collections import Counter
from pathlib import Path
from typing import Any

from shtum.eval import LabelledString, Span
from .records import Outputs, field_record, split_of


# None marks a label dropped by decision; a label missing from this map stops the conversion.
_NEMOTRON_ENTITIES = {
    "account_number": None,
    "age": "age",
    "api_key": "api_key",
    "bank_routing_number": None,
    "biometric_identifier": "biometric_data",
    "blood_type": "health",
    "certificate_license_number": "professional_license_number",
    "city": None,
    "company_name": None,
    "coordinate": "geo_coordinates",
    "country": None,
    "county": None,
    "credit_debit_card": "payment_card_number",
    "customer_id": None,
    "cvv": "card_security_code",
    "date": None,
    "date_of_birth": "date_of_birth",
    "date_time": None,
    "device_identifier": "device_id",
    "education_level": "education_level",
    "email": "email_address",
    "employee_id": None,
    "employment_status": "employment_status",
    "fax_number": "phone_number",
    "first_name": "person_name",
    "gender": "gender",
    "health_plan_beneficiary_number": "health_insurance_number",
    "http_cookie": "session_id",
    "ipv4": "ip_address",
    "ipv6": "ip_address",
    "language": None,
    "last_name": "person_name",
    "license_plate": "vehicle_identifier",
    "mac_address": "mac_address",
    "medical_record_number": "medical_record_number",
    "national_id": "national_id_number",
    "occupation": "occupation",
    "password": "password",
    "phone_number": "phone_number",
    "pin": "pin",
    "political_view": "political_opinion",
    "postcode": "postal_code",
    "race_ethnicity": "ethnicity",
    "religious_belief": "religion",
    "sexuality": "sexual_orientation",
    "ssn": "us_ssn",
    "state": None,
    "street_address": "postal_address",
    "swift_bic": None,
    "tax_id": "tax_id",
    "time": None,
    "unique_id": None,
    "url": None,
    "user_name": "username",
    "vehicle_identifier": "vehicle_identifier",
}
_LABEL_LINE_RE = re.compile(
    r"^[ \t]*(?:[-*>]+[ \t]*|\d+(?:\.\d+)*\.?[ \t]+)?\**[ \t]*([A-Za-z][A-Za-z0-9 /&'()-]{0,48}?)"
    r"[ \t]*\**[ \t]*:[ \t]*\**[ \t]*(\S[^\n]*?)[ \t]*$",
    re.MULTILINE,
)
_FIELD_AGREEMENT = 0.8


def convert(source: Path) -> tuple[Outputs, dict[str, object]]:
    """Convert the parquet file into labelled strings, and labelled fields by document type."""

    from pyarrow import parquet

    table = parquet.read_table(
        source,
        columns=["document_type", "document_format", "text", "spans"],
    ).to_pylist()
    rows = [(row, ast.literal_eval(row["spans"])) for row in table]
    labels = {span["label"] for _, spans in rows for span in spans}

    if unmapped := sorted(labels - set(_NEMOTRON_ENTITIES)):
        message = f"nemotron-pii: labels with no mapping decision: {unmapped}"

        raise SystemExit(message)

    outputs: Outputs = {"strings": [_nemotron_string(row["text"], spans) for row, spans in rows]}
    outputs |= _nemotron_fields(rows)
    conversion = {
        "label_map": {
            label: entity for label, entity in sorted(_NEMOTRON_ENTITIES.items()) if entity
        },
        "dropped_labels": sorted(
            label for label, entity in _NEMOTRON_ENTITIES.items() if not entity
        ),
        "merged": "adjacent first_name and last_name spans separated only by spaces become one person_name span",
        "fields": (
            "each `Label: value` line of a structured document, grouped by document type and label; "
            "a group's entity is its values' majority, kept at 80% agreement or more; "
            "train and hold-out split by document type"
        ),
    }

    return outputs, conversion


def _nemotron_string(text: str, spans: list[dict[str, Any]]) -> LabelledString:
    kept: list[Span] = []

    for span in sorted(spans, key=lambda s: (s["start"], s["end"])):
        entity = _NEMOTRON_ENTITIES[span["label"]]

        if entity is None:
            continue

        start, end = span["start"], span["end"]

        if text[start:end].casefold() != str(span["text"]).casefold():
            message = f"nemotron-pii: span {start}-{end} reads {text[start:end]!r}, labelled {span['text']!r}"

            raise SystemExit(message)

        if (
            kept
            and entity == "person_name" == kept[-1].entity
            and not text[kept[-1].end : start].strip(" ")
        ):
            kept[-1] = Span(kept[-1].start, end, entity)
        else:
            kept.append(Span(start, end, entity))

    return LabelledString(text, tuple(kept))


def _nemotron_fields(rows: list[tuple[dict[str, Any], list[dict[str, Any]]]]) -> Outputs:
    groups: dict[tuple[str, str], tuple[str, list[str], list[str | None]]] = {}

    for row, spans in rows:
        if row["document_format"] != "structured":
            continue

        text = row["text"]

        for match in _LABEL_LINE_RE.finditer(text):
            start = match.start(2)
            value = text[start : match.end(2)].rstrip("*").rstrip()
            end = start + len(value)
            covering = [s for s in spans if s["start"] < end and start < s["end"]]

            if covering and not (
                len(covering) == 1 and (covering[0]["start"], covering[0]["end"]) == (start, end)
            ):
                continue

            entity = _NEMOTRON_ENTITIES[covering[0]["label"]] if covering else None
            key = (
                " ".join(row["document_type"].casefold().split()),
                " ".join(match.group(1).casefold().split()),
            )
            label, values, entities = groups.setdefault(key, (match.group(1), [], []))
            values.append(value)
            entities.append(entity)

    outputs: Outputs = {"fields-train": [], "fields-holdout": []}

    for (document_type, _), (label, values, entities) in sorted(groups.items()):
        entity, count = Counter(entities).most_common(1)[0]

        if len(set(values)) >= 2 and count >= _FIELD_AGREEMENT * len(entities):
            record = field_record(("nemotron", document_type, label), values, entity)
            outputs[split_of(document_type)].append(record)

    return outputs
