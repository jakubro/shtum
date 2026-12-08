"""A caller who opts in finds person names in lone values; the default scanner never does."""

from __future__ import annotations

import pytest

from shtum import Scanner
from shtum.detectors import PersonNames


GEORGIAN_GIVEN = "\u10d2\u10d8\u10dd\u10e0\u10d2\u10d8"
CYRILLIC = "\u0410\u043d\u043d\u0430 \u0418\u0432\u0430\u043d\u043e\u0432\u0430"
ARABIC = "\u0645\u062d\u0645\u062f \u0639\u0644\u064a"
FOUND = [
    ("Maria Lopez", "Maria Lopez"),
    ("Please call Maria Lopez tomorrow.", "Maria Lopez"),
    ("Owner: Maria Lopez", "Maria Lopez"),
    ("Signed by Maria Elena Lopez on site", "Maria Elena Lopez"),
    ("Lopez, Maria", "Lopez, Maria"),
    ("Lopez, Maria Elena", "Lopez, Maria Elena"),
    ("Lopez, Maria Jr", "Lopez, Maria Jr"),
    ("LOPEZ, MARIA A", "LOPEZ, MARIA A"),
    ("Lopez, Maria A", "Lopez, Maria A"),
    ("Lopez, Maria III", "Lopez, Maria III"),
    ("Lopez, Maria A\u0301", "Lopez, Maria A\u0301"),
    ("MARIA LOPEZ", "MARIA LOPEZ"),
    ("maria lopez", "maria lopez"),
    ("MARIA", "MARIA"),
    ("Maria", "Maria"),
    (GEORGIAN_GIVEN, GEORGIAN_GIVEN),
    ("Jos\u00e9 Garc\u00eda", "Jos\u00e9 Garc\u00eda"),
    ("Jose Garcia", "Jose Garcia"),
    (CYRILLIC, CYRILLIC),
    (ARABIC, ARABIC),
    ("\U0001f600 Maria Lopez", "Maria Lopez"),
    ("Red", "Red"),
    ("Ruby Lopez", "Ruby Lopez"),
]
NOT_FOUND = [
    "Lopez, Maria Total Amount",
    "Lopez, Maria \u682a",
    "Lopez, III",
    "II, Maria",
    "II, Maria A",
    "maria",
    "please ask maria lopez about it",
    "Please ask Maria about the order",
    "Maria Lopez Holdings",
    "Maria San Lopez",
    "Acme Holdings Ltd",
    "Red Lopez",
    "The Lopez",
    "Total Amount",
    "Order Status",
    "Quarterly Revenue Report",
    "May",
    "April",
    "Monday",
    "maria lopez inc",
    "M. Lopez",
    "Maria 2 Lopez",
    "In Case",
]


def spans(text: str) -> list[str]:
    """The text each finding spans, through a scanner holding names alone."""

    return [text[f.start : f.end] for f in Scanner([PersonNames()]).scan(text)]


def score(text: str) -> float:
    """The score of the one finding `text` holds, through a scanner holding names alone."""

    (finding,) = Scanner([PersonNames()]).scan(text)

    return finding.score


@pytest.mark.parametrize(("text", "name"), FOUND, ids=[text for text, _ in FOUND])
def test_a_name_is_found_spanning_only_the_name(text: str, name: str) -> None:
    assert spans(text) == [name]


@pytest.mark.parametrize("text", NOT_FOUND)
def test_an_organisation_a_label_or_an_ordinary_word_is_no_name(text: str) -> None:
    assert spans(text) == []


def test_a_lone_given_name_scores_below_a_full_name() -> None:
    assert score("Maria") < score("Maria Lopez")


def test_the_default_scanner_finds_no_name_in_a_lone_value() -> None:
    assert Scanner().scan("Maria Lopez") == []
