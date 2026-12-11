# Python API

The package exports the scanner, the result types, the taxonomy and the detector contracts from `shtum`:

```python
from shtum import (
    Adjudicator,
    Field,
    FieldDetector,
    FieldVerdict,
    Finding,
    Leak,
    Scanner,
    Signal,
    Support,
    Taxonomy,
    ValueDetector,
)
```

The built-in detectors are in `shtum.detectors`, the adapters and the local model in `shtum.extras`, the file readers in `shtum.readers` and the measurement tools in `shtum.eval`.

## Scanner

```python
Scanner(detectors=None, *, taxonomy=None, language="en", adjudicator=None)
```

| Parameter | Meaning |
|---|---|
| `detectors` | `None` runs the built-in set: a field-name detector per language pack, then `Formats`, `Credentials`, `Rules` and `Randomness`. A sequence of detectors replaces the set and leaves `language` unread, so `Scanner([*Scanner().detectors, mine])` adds one |
| `taxonomy` | The `Taxonomy` every entity a detector declares must belong to; the default taxonomy when `None` |
| `language` | A shipped language code, the path of a [pack file](../PACKS.md), or a sequence of both. Each pack is read by a field-name detector of its own and contributes its address formats to `Formats` |
| `adjudicator` | An `Adjudicator` that settles the fields `classify` leaves undecided; none when `None` |

The constructor raises `TypeError` for an object that is not a detector, an adjudicator that is not one, or a `language` that is neither a code, a path nor a sequence of them, and `ValueError` for two detectors sharing a name, an entity the taxonomy does not hold, an empty `language`, a code with no shipped pack or a malformed pack file.

`Scanner.detectors` is the tuple of detectors the scanner runs, in the order it runs them.

`Scanner.from_config(path)` builds the scanner a [config file](../CONFIG.md) describes: its `language`, `entities`, `detectors` and `adjudicator`, the detectors added to the built-in set. It checks no trust record and applies neither `threshold` nor `allow`. `Scanner()` reads no config. It raises `FileNotFoundError` for a missing file and one `ValueError` listing every problem in one pass, each naming the file and the key: what the file states, and what building finds — a module that does not import, a constructor refusing its keys, a missing extra or model, an entity a detector reports that nothing declares.

### scan

```python
Scanner.scan(text: str) -> list[Finding]
```

Returns every finding in one string. Offsets count code points.

### scan_values

```python
Scanner.scan_values(values: Sequence[object]) -> list[list[Finding]]
Scanner.scan_values(values: IntoSeries) -> IntoDataFrame
```

Returns the findings in each value, one list per value, in input order.

- A `None` holds nothing. `bytes` are decoded as UTF-8, an invalid sequence read as U+FFFD, and offsets count code points of the decoded text. Any other value is scanned as `str(value)`.
- Each distinct text reaches each detector once.
- Where findings outside an encoded run overlap, each code point goes to the entity with the longest chain of groups above it in the taxonomy, then the higher score, the lower entity id and the lower detector name. Overlapping findings of one entity become one. Findings decoded from an encoded run are not merged with the others; findings of one entity on the same span become one, a finding that is not special-use outranking one that is, then the higher score. A `secret` finding is dropped wherever a finding of another entity overlaps it.
- A finding whose value is reserved by a standard or published by a vendor for testing keeps its place and names why in `special_use`. So does a GitHub, npm or PyPI token failing the checksum or structure its format defines; a token passing it scores 0.95 or more. Every check runs offline.
- A name attached to a value in text — `key: value`, `key=value`, a quoted pair, an `INSERT` column list, a header line — is read as a field's name is, and the value is a finding of the entity the name gives when it is plausible for that entity and is neither a reference such as `${X}` nor a placeholder such as `<your-token>`.
- A run of base64, percent-encoding or hex that decodes to readable text is scanned again, five encodings deep at most. A finding inside spans the whole run, or for percent-encoding the part encoding what it found, and names the encodings in `decoded`, never the decoded value.
- A pandas, polars or pyarrow series, or any other series narwhals reads, returns a frame of its own library instead, one row per finding with the columns `value_index` (the row's position), `entity`, `start`, `end`, `score`, `detector`, `special_use` and `decoded` (the encodings joined by commas). This needs the `frames` extra. A series' index, extension arrays, categoricals and list or tuple subclasses are sequences of values.

Raises `TypeError` for a bare `str`, `bytes`, `bytearray` or `memoryview` (one value, which `scan` takes), for a dataframe and for any other object of those libraries, and `ImportError` naming the extra when a series arrives without it.

### classify

```python
Scanner.classify(fields: Sequence[Field]) -> list[FieldVerdict]
Scanner.classify(fields: IntoDataFrame, *, prefix: tuple[str, ...] = ()) -> list[FieldVerdict]
```

Returns one verdict per field, in input order, naming the entity it holds or `None`.

- Fields sharing a parent path are siblings, which the field detectors read, and every distinct value is scanned once.
- A dataframe gives one field per column: its path is `prefix` plus the column's name, its type hint the column's narwhals dtype. This needs the `frames` extra.
- The verdict is the highest calibrated score of at least 0.5. [The numbers behind a verdict](../how-it-works/numbers.md) shows how the evidence adds up and how a sum becomes a score.
- With an `adjudicator`, each field whose evidence points two ways is put to it, in input order and up to its `limit` per call. An adjudicator that cannot be reached leaves the remaining verdicts as they are and raises one `RuntimeWarning` naming the cause.
- No input value appears in a verdict.

Raises `TypeError` for a lone `Field`, an item that is not one, a series, a lazy frame, any other object of a dataframe library but a list or tuple, or a `prefix` beside fields, which carry their own paths; `ValueError` for an empty path or an adjudicator's pick that is not a candidate; and `ImportError` naming the extra when a dataframe arrives without it.

## Result types

All are frozen dataclasses.

### Finding

A sensitive span in one string.

| Field | Type | Holds |
|---|---|---|
| `entity` | `str` | The entity id |
| `start`, `end` | `int` | The span, in code points |
| `score` | `float` | 0 to 1 |
| `detector` | `str` | The detector's name; a rule's finding names its rule as `<corpus>:<rule id>` |
| `special_use` | `str \| None` | Why the value is reserved or published for testing, such as `reserved domain` or `fails its checksum`; `None` for any other value |
| `decoded` | `tuple[str, ...]` | The encodings the finding was found under, outermost first, such as `("base64",)`; empty for a finding in the text as given |

### Field

A named field of structured data.

| Field | Type | Holds |
|---|---|---|
| `path` | `tuple[str, ...]` | The last segment is the field's name, the rest its context: a table, a schema, a parent key |
| `values` | `Sequence[object]` | The values; empty by default |
| `type_hint` | `str \| None` | A type name such as `integer` or `varchar(20)`; a numeric, temporal, boolean or UUID type limits what the field can hold |
| `description` | `str \| None` | Free text the field carries, passed to an adjudicator |

### FieldVerdict

| Field | Type | Holds |
|---|---|---|
| `path` | `tuple[str, ...]` | The field's path |
| `entity` | `str \| None` | The entity the field holds, `None` when none scored 0.5 |
| `score` | `float` | The calibrated score of `entity`; 0 without one |
| `alternates` | `tuple[tuple[str, float], ...]` | The other candidates with their scores, highest first |
| `support` | `tuple[Support, ...]` | Each piece of evidence behind the verdict |
| `leaks` | `tuple[Leak, ...]` | Each entity the field's values hold that the verdict neither names nor sits above |

### Support

One piece of a verdict's evidence and what it contributed to the score before calibration. The contributions of a verdict's support sum to its fused score.

| Field | Type | Holds |
|---|---|---|
| `detector` | `str` | The detector behind the piece; an adjudicator's answer is `<name>:<pick>` |
| `share`, `distinct` | `float \| None`, `int \| None` | For a value detector, the share and the count of the field's distinct values it matched; `None` for a field detector's signal |
| `special_use` | `bool` | True when every matched value holds the entity in special-use findings only |
| `contribution` | `float` | The amount the piece added: its weight times its score |
| `detail` | `str \| None` | For a field detector's signal, what it read, such as `email token` or `sibling: email_address` |

### Leak

An entity some of a field's values hold that its verdict does not cover. A leak never carries a value.

| Field | Type | Holds |
|---|---|---|
| `entity` | `str` | The entity |
| `distinct` | `int` | How many of the field's distinct values hold it |
| `score` | `float` | The best finding's score among values that are not special-use, or the best finding's when all are |
| `special_use` | `bool` | True when every one of those values holds it in special-use findings only |

### Signal

What a field detector concludes about a whole field: `entity`, `score` from -1 to 1 (below zero argues against the entity), `detector` and `detail`.

## Taxonomy

```python
Taxonomy()
```

The default taxonomy: every [entity](entities.md) and the groups it belongs to; a group is an entity id too.

| Method | Returns |
|---|---|
| `ancestors(entity)` | The entity's parent groups, nearest first: `email_address` gives `contact` and `personal`. Raises `KeyError` for an id the taxonomy does not hold |
| `extend(entity, parents)` | A copy that also knows a caller-defined `entity` under `parents`. Raises `ValueError` for a built-in entity, for no parents, for an unknown parent or for a parent chain that loops |

## Detector contracts

The contracts are runtime-checkable protocols. A detector is anything that meets one; [adding a detector](../guide/detectors.md) shows both.

| Protocol | Members | Contract |
|---|---|---|
| `ValueDetector` | `name`, `entities`, `detect(texts)` | `detect` returns one list of findings per text, in order |
| `FieldDetector` | `name`, `entities`, `assess(field, siblings)` | `assess` returns signals about the field; `siblings` are the other fields sharing its parent path |
| `Adjudicator` | `name`, `limit`, `settle(field, siblings, candidates)` | `settle` returns which candidate the field holds, `none` if it holds none, or `None` to abstain; `limit` is the most fields one `classify` call asks about, `None` for no limit |

`name` is unique among the detectors one scanner runs, and `entities` is every entity the detector's findings or signals may carry. The scanner refuses a detector that returns the wrong shape, a span outside its text, a score outside 0 to 1 (a signal's outside -1 to 1) or an entity it does not declare.

## Detectors and extras

`shtum.detectors` exports `Credentials`, `FieldNames`, `Formats`, `PersonNames`, `Randomness` and `Rules`, and the three protocols. `shtum.extras.ner.NER`, `shtum.extras.presidio.Presidio`, `shtum.extras.kingfisher.Kingfisher` and `shtum.extras.llm.LocalModel` are opt-in. [Detectors](detectors.md) lists what each finds and its constructor.

## Readers

```python
shtum.readers.read(path, name=None) -> list[Document]
```

Turns the file at `path` into the documents `shtum scan` reads: one per file, per archive member and per notebook cell. `name` replaces the path as the document's location. A structured file gives fields, each named by its key path and led by the file's stem: `people.csv` gives `("people", "email")`. Any other UTF-8 file gives text. A binary file, one that is not UTF-8, or a member of an archive that is neither, gives no document.

| `Document` field | Holds |
|---|---|
| `name` | The location: the path as given, an archive member after the archive's name and a colon (`exports.zip:people.csv`), a notebook cell after a colon (`analysis.ipynb:cell-3`) |
| `fields` | The structured file's fields; empty for text |
| `text` | The text of an unstructured file; `None` for a structured one |

`read` raises `ValueError` for a file its format cannot parse, an XML file declaring an entity, or an archive past its limits (members of 256 MiB, 1 GiB in all, 100,000 members, three archives deep); `ImportError` naming the extra a format needs; and `OSError` when the file cannot be read.

## Evaluation

`shtum.eval` exports the labelled-data formats and scorers behind [measuring shtum on your own data](../guide/measuring.md): `LabelledField`, `LabelledString` and `Span`; `load_fields`, `load_strings`, `write_fields` and `write_strings`; `score_fields` and `score_strings`; and the results `Metrics`, `FieldReport` and `StringReport`.
