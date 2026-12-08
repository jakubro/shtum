"""The label files under `tests/eval` the converters read, and readers of their lines."""

from __future__ import annotations

import hashlib
from pathlib import Path


EVAL = Path(__file__).resolve().parents[2] / "tests" / "eval"
SCHEMAPILE_LABELS = EVAL / "schemapile-labels.tsv"
SCHEMAPILE_LANGUAGES = EVAL / "schemapile-languages.tsv"
UCI_VARIABLES = EVAL / "uci-variables.tsv"
SOTAB_LANGUAGES = EVAL / "sotab-languages.tsv"
OPENDATA_LANGUAGES = EVAL / "opendata-languages.tsv"
LABEL_FILES = (
    SCHEMAPILE_LABELS,
    SCHEMAPILE_LANGUAGES,
    UCI_VARIABLES,
    SOTAB_LANGUAGES,
    OPENDATA_LANGUAGES,
)


def tsv_rows(path: Path, fields: int) -> list[tuple[str, ...]]:
    """Return `path`'s rows of `fields` tab-separated cells, comments and blank lines left out."""

    return [
        tuple(line.split("\t"))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#") and line.count("\t") == fields - 1
    ]


def text_key(text: str) -> str:
    """Return the sha256 hex digest of `text`, the key a label file names a row by."""

    return hashlib.sha256(text.encode()).hexdigest()
