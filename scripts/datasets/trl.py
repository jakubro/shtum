"""Convert TRL Lab's annotated GitTables into labelled fields."""

from __future__ import annotations

import json
import re
from pathlib import Path

from .records import EXCLUDED, Outputs, field_record, split_of


_TRL_COPY_RE = re.compile(r"(?:_\d+)?\.csv$")


_TRL_ENTITIES = {
    "AGE": "age",
    "DATE_OF_BIRTH": "date_of_birth",
    "EMAIL_ADDRESS": "email_address",
    "ETHNIC_GROUP": "ethnicity",
    "GENDER": "gender",
    "GENERIC_ID": None,
    "GEO_COORDINATES": "geo_coordinates",
    "IMEI_HARDWARE_ID": "device_id",
    "IP_ADDRESS": "ip_address",
    "MARITAL_STATUS": EXCLUDED,
    "None": None,
    "OCCUPATION": "occupation",
    "ORGANIZATION_NAME": None,
    "PERSON_NAME": "person_name",
    "PHONE_NUMBER": "phone_number",
    "SPOKEN_LANGUAGE": None,
    "STREET_ADDRESS": "postal_address",
    "URL": None,
    "ZIPCODE": "postal_code",
}


def convert(source: Path) -> tuple[Outputs, dict[str, object]]:
    """Convert the annotated tables into labelled fields, dev and hold-out."""

    tables = json.loads(source.read_text(encoding="utf-8"))
    labels = {column["pii_gt"] for table in tables.values() for column in table["columns"].values()}

    if unmapped := sorted(labels - set(_TRL_ENTITIES)):
        message = f"trl-gittables: labels with no mapping decision: {unmapped}"

        raise SystemExit(message)

    outputs: Outputs = {"fields-dev": [], "fields-holdout": []}

    for name, table in sorted(tables.items()):
        for column, spec in table["columns"].items():
            if _TRL_ENTITIES[spec["pii_gt"]] != EXCLUDED and any(spec["records"]):
                outputs[split_of(_TRL_COPY_RE.sub("", name).casefold(), 5, "fields-dev")].append(
                    field_record(
                        ("trl", name, column),
                        spec["records"],
                        _TRL_ENTITIES[spec["pii_gt"]],
                    ),
                )

    conversion = {
        "label_map": dict(sorted(_TRL_ENTITIES.items())),
        "left_out": "columns whose sampled records are all empty, which the annotators labelled None",
        "split": (
            "dev and hold-out by table name less the `_<n>` suffix telling copies apart, so a table "
            "copied between repositories stays on one side"
        ),
    }

    return outputs, conversion
