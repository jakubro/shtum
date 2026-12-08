"""Regenerate the person-name lists from Wikidata: given and family names that enough people carry.

Two queries on QLever's Wikidata endpoint count, for each given-name and family-name item carried by
at least two people, the humans carrying it, and return the item's native label and its English
and multilingual labels. A spelling's carriers are summed over the items spelling it alike; a
spelling carried by fewer than `MIN_CARRIERS` people, an initial, and a label holding anything but
letters, combining marks, an inner apostrophe or an inner hyphen are dropped. QLever updates its
index continuously, so `source.toml` records the index it reports, the date and each query's
sha256.

Usage: python scripts/fetch_names.py
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import unicodedata
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path


ENDPOINT = "https://qlever.dev/api/wikidata"
LISTS = Path(__file__).resolve().parents[1] / "src" / "shtum" / "detectors" / "people"
MIN_CARRIERS = 10
USER_AGENT = "shtum-fetch-names/1 (+https://github.com/jakubro/shtum)"

_INITIALS = "Q19803443"
_PREFIXES = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
"""
_QUERY = """SELECT DISTINCT ?item ?carriers ?name WHERE {{
  {{
    SELECT ?item (COUNT(DISTINCT ?human) AS ?carriers) WHERE {{
      ?class wdt:P279* wd:{root} .
      ?item wdt:P31 ?class .
      {exclude}?human wdt:{carries} ?item .
      ?human wdt:P31 wd:Q5 .
    }}
    GROUP BY ?item
    HAVING (COUNT(DISTINCT ?human) >= 2)
  }}
  {{ ?item wdt:P1705 ?name . }}
  UNION
  {{ ?item rdfs:label ?name . FILTER(LANG(?name) IN ("en", "mul")) }}
}}
"""
QUERIES = {
    "given": _PREFIXES
    + _QUERY.format(
        root="Q202444",
        carries="P735",
        exclude=f"FILTER NOT EXISTS {{ ?item wdt:P31 wd:{_INITIALS} }}\n      ",
    ),
    "family": _PREFIXES + _QUERY.format(root="Q101352", carries="P734", exclude=""),
}
_JOINERS = frozenset("'\u2019-")


def spelling(label: str) -> str | None:
    """The form a list holds for `label`, casefolded; None when the label is not one name."""

    name = unicodedata.normalize("NFC", label.strip()).casefold()
    letters = [char for char in name if char.isalpha()]

    if len(letters) < 2 or not name[0].isalpha() or not (name[-1].isalpha() or _mark(name[-1])):
        return None

    for index, char in enumerate(name):
        if char in _JOINERS:
            if not (name[index - 1].isalpha() or _mark(name[index - 1])):
                return None
        elif not (char.isalpha() or _mark(char)):
            return None

    return name


def carriers(rows: Iterable[tuple[str, int, str]]) -> Counter[str]:
    """Each spelling's carriers, summed over the distinct items spelling it alike."""

    per_item: dict[tuple[str, str], int] = {}

    for item, count, label in rows:
        if (name := spelling(label)) is not None:
            per_item[name, item] = count

    totals: Counter[str] = Counter()

    for (name, _), count in per_item.items():
        totals[name] += count

    return totals


def parse(tsv: str) -> list[tuple[str, int, str]]:
    """The `?item ?carriers ?name` rows of a QLever TSV result."""

    rows = []

    for line in tsv.splitlines()[1:]:
        item, count, name = line.split("\t")
        rows.append((item, int(count.split("^^")[0].strip('"')), _quoted_part(name)))

    return rows


def render(names: Counter[str], *, with_counts: bool) -> bytes:
    """A list file: one spelling per line, sorted, with its carriers when `with_counts`; gzipped."""

    lines = sorted(
        f"{name}\t{count}" if with_counts else name
        for name, count in names.items()
        if count >= MIN_CARRIERS
    )
    buffer = io.BytesIO()

    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0) as handle:
        handle.write(("\n".join(lines) + "\n").encode("utf-8"))

    return buffer.getvalue()


def update(folder: Path = LISTS) -> dict[str, object]:
    """Query both lists, write them and `source.toml` into `folder`, and return the source record."""

    index = json.loads(_get(f"{ENDPOINT}?cmd=stats", "application/json"))["name-index"]
    kept: dict[str, Counter[str]] = {}

    for name, query in QUERIES.items():
        body = urllib.parse.urlencode({"query": query})
        kept[name] = carriers(parse(_get(f"{ENDPOINT}?{body}", "text/tab-separated-values")))

    (folder / "given.tsv.gz").write_bytes(render(kept["given"], with_counts=True))
    (folder / "family.txt.gz").write_bytes(render(kept["family"], with_counts=False))
    source = {
        "name": "Wikidata",
        "url": "https://www.wikidata.org",
        "license": "CC0-1.0",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "endpoint": ENDPOINT,
        "index": index,
        "retrieved": datetime.now(UTC).date().isoformat(),
        "min_carriers": MIN_CARRIERS,
        **{
            f"{name}_query_sha256": hashlib.sha256(q.encode()).hexdigest()
            for name, q in QUERIES.items()
        },
        **{
            f"{name}_names": sum(1 for count in names.values() if count >= MIN_CARRIERS)
            for name, names in kept.items()
        },
    }
    lines = ["# Where the person-name lists come from; written by scripts/fetch_names.py.", ""]
    lines += [f"{key} = {json.dumps(value, ensure_ascii=False)}" for key, value in source.items()]
    (folder / "source.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    return source


def _mark(char: str) -> bool:
    return unicodedata.category(char).startswith("M")


def _quoted_part(cell: str) -> str:
    # QLever writes a label's own quotes unescaped: `"Ana "Ani" Silva"@en`.
    return cell[1 : cell.rindex('"')] if cell.startswith('"') else cell


def _get(url: str, accept: str) -> str:
    request = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": USER_AGENT})

    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read().decode("utf-8")


if __name__ == "__main__":
    print(json.dumps(update(), indent=2, ensure_ascii=False))
