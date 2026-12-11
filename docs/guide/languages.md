# Reading other languages

`Scanner()` reads English. A language pack carries everything shtum reads in one language: the words column names are written in, the words and ranges a column's values hold, and the street addresses and postcodes of the countries that write in it. `language` chooses the packs.

## Choosing packs

```python
from pathlib import Path

from shtum import Scanner

Scanner()  # en alone
Scanner(language="de")  # de alone
Scanner(language=("en", "de"))  # two shipped packs
Scanner(language=("en", Path("mine.toml")))  # en and a pack file of your own
```

Shipped packs exist for `cs`, `de`, `en`, `es`, `fr`, `it`, `nl`, `pl`, `pt` and `sk`. A pack is read only when named. Passing a code with no shipped pack, or a file that does not follow the [pack format](../PACKS.md), raises `ValueError`; for a file, the message names the file and the key.

Each pack is read by a field-name detector of its own, `names:<language>`, and its address formats join the `formats` detector's. A column is judged by the pack that knows its name, and the pack behind each piece of evidence shows in the verdict's support.

## Column names

German columns read with and without the `de` pack:

```python
from shtum import Field

fields = [
    Field(("kunden", "vorname"), ("Anna", "Lukas")),
    Field(("kunden", "nachname"), ("Berger", "Huber")),
    Field(("kunden", "geburtsdatum"), ("1990-04-12", "1985-11-02")),
]

for language in ("en", ("en", "de")):
    for verdict in Scanner(language=language).classify(fields):
        print(language, verdict.path[-1], verdict.entity, verdict.score)
```

```text
en vorname None 0.0
en nachname None 0.0
en geburtsdatum None 0.0
('en', 'de') vorname person_name 1.0
('en', 'de') nachname person_name 1.0
('en', 'de') geburtsdatum date_of_birth 0.9314
```

The values alone, `Anna` and `1990-04-12`, say nothing to the English detectors; the German names do. A verdict's support names `names:de` for each signal the pack gave.

## Addresses

A pack's `addresses` table adds the streets and postcodes of its countries to what `Formats` finds in values:

```python
Scanner(language=("en", "de")).scan("Lieferung an Hauptstrasse 12, 10115 Berlin")
```

```text
[Finding(entity='postal_address', start=13, end=42, score=0.8, detector='formats', special_use=None, decoded=())]
```

`Scanner()` finds nothing in the same text. For `en`, addresses are those of the US, the UK, Canada, Australia and Ireland.

## Writing a pack

A pack is one TOML file. The [pack format](../PACKS.md) documents every key, from the rules that map runs of name words to an entity to the patterns that describe a street, and ends with a complete invented pack. A pack that holds an unknown key, a value of the wrong type or a regular expression outside RE2 syntax is refused with a `ValueError` naming the file and the key.

```python
Scanner(language=("en", Path("packs/eo.toml")))
```

## From the command

`shtum scan` reads English unless a [config file](../CONFIG.md) names more:

```toml
language = ["en", "de", "packs/eo.toml"]
```

An entry ending in `.toml` is a pack file, read relative to the config's folder; any other entry is a shipped code. The same key serves `Scanner.from_config(path)`.

## What is measured

Not every pack has published numbers. [Measured accuracy](../ACCURACY.md) lists, per pack, what measures it: a hold-out set labelled by the data's own markup, dev data for column names only (whose counts are not published), or nothing. [Reading the accuracy page](../how-it-works/accuracy.md) explains why a pack with dev data only publishes no counts.
