# Measuring shtum on your own data

`shtum.eval` ships the labelled-data formats and the scorers behind [Measured accuracy](../ACCURACY.md), so shtum can be measured on any data the same way: fields labelled with the entity each holds, and strings labelled with the spans a detector should find. The PIIMB scores in that page come from its own scorer and are not part of `shtum.eval`.

## Labelled fields

A labelled field file is JSON Lines, one object per field: its `path` (a list of strings), its `entity` (a string, or `null` for a field holding nothing sensitive) and optionally its `values`, `type_hint` and `description`.

```text
{"path": ["crm", "customers", "email"], "entity": "email_address", "values": ["ana.ruiz@example.com", "li.wei@example.org"]}
{"path": ["crm", "customers", "first_name"], "entity": "person_name", "values": ["Ana", "Li"]}
{"path": ["crm", "customers", "mobile"], "entity": "phone_number", "values": ["+44 20 7946 0958", "+44 20 7946 0321"]}
{"path": ["crm", "customers", "plan"], "entity": null, "values": ["pro", "free"]}
{"path": ["crm", "customers", "handle"], "entity": "person_name", "values": ["Ani", "Lee"]}
```

`load_fields` reads it into `LabelledField` objects, each a `Field` and its entity, and raises `ValueError` naming the file and line of the first malformed object. `score_fields` compares each verdict with its label:

```python
from shtum import Scanner
from shtum.eval import load_fields, score_fields

scanner = Scanner()

labelled = load_fields("fields.jsonl")
verdicts = scanner.classify([item.field for item in labelled])

report = score_fields(labelled, verdicts)

print(report.render())
```

```text
entity           support  predicted    correct  precision     recall         f1
email_address          1          1          1     1.0000     1.0000     1.0000
person_name            2          1          1     1.0000     0.5000     0.6667
phone_number           1          1          1     1.0000     1.0000     1.0000

confusion (expected -> predicted: fields)
  person_name -> (none): 1
```

The report holds one `Metrics` per entity, in `report.entities`, and every disagreement as `(expected, predicted, count)` in `report.confusion`. A field the verdict leaves without an entity counts as predicting none. `handle` holds names but nothing in its name says so, so its verdict has no entity: person names have a recall of 0.5 and a precision of 1.0.

| Metric | Meaning |
|---|---|
| `support` | Fields labelled with the entity |
| `predicted` | Fields whose verdict named it |
| `correct` | Fields where both agree |
| `precision` | `correct` over `predicted`; `None` when nothing was predicted |
| `recall` | `correct` over `support`; `None` when nothing was labelled |
| `f1` | The harmonic mean of the two; `None` when either is undefined |

A verdict's score is the precision measured for evidence like it on the evaluation's data. On data unlike that, scores can overstate precision, and the report is the measurement. [Reading the accuracy page](../how-it-works/accuracy.md) explains the comparison.

## Labelled strings

A labelled string file holds, per line, the `text` and its `spans`, each with `start`, `end` (code points) and `entity`.

```text
{"text": "Reach Ana at ana.ruiz@example.com today.", "spans": [{"start": 13, "end": 33, "entity": "email_address"}]}
{"text": "Call +44 20 7946 0958 or write to li.wei@example.org.", "spans": [{"start": 5, "end": 21, "entity": "phone_number"}, {"start": 34, "end": 52, "entity": "email_address"}]}
{"text": "Nothing to find here.", "spans": []}
```

```python
from shtum.eval import load_strings, score_strings

strings = load_strings("strings.jsonl")
found = scanner.scan_values([item.text for item in strings])

print(score_strings(strings, found).render())
```

```text
exact spans
entity           support  predicted    correct  precision     recall         f1
email_address          2          2          2     1.0000     1.0000     1.0000
phone_number           1          1          1     1.0000     1.0000     1.0000

overlapping spans
entity           support  predicted    correct  precision     recall         f1
email_address          2          2          2     1.0000     1.0000     1.0000
phone_number           1          1          1     1.0000     1.0000     1.0000
```

A span is correct when its entity matches and its start and end are exactly the label's; the second table credits a span that merely overlaps a labelled one of the same entity. An overlapping span is credited at most once on either side, and spans match within an entity.

## Building labelled data

`write_fields` and `write_strings` write the same formats from `LabelledField` and `LabelledString` objects, so a labelled set can be built in code, saved and reloaded. Values must be JSON values.

## Interval width

A small labelled set gives wide intervals, which is why the accuracy page reports each figure with its 95% Wilson interval. The datasets it rests on are listed there with the licence of each.
