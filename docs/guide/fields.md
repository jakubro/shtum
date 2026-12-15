# Classifying fields and dataframes

`Scanner.classify` takes named fields of structured data and returns one verdict per field: the entity it holds, or none, how sure shtum is and the evidence behind it. A field's name, its siblings' names and its values all count. The exact signatures are in the [Python API reference](../reference/api.md).

## Fields

A `Field` is a path, the values the field holds and, optionally, a type hint and a description. The last segment of the path is the field's name and the segments before it are its context: a schema, a table, a parent key. Fields sharing a parent path are siblings.

```python
from shtum import Field, Scanner

scanner = Scanner()

verdicts = scanner.classify(
    [
        Field(("crm", "customers", "email"), ("ana.ruiz@example.com", "li.wei@example.org")),
        Field(("crm", "customers", "first_name"), ("Ana", "Li")),
        Field(("crm", "customers", "plan"), ("pro", "free")),
    ]
)
```

Each distinct value is scanned once, whatever the number of fields, and the verdicts come back in input order.

## Reading a verdict

```python
for support in verdicts[1].support:
    print(support.detector, support.detail, support.contribution)
```

```text
names:en first_name token 0.6291
names:en sibling: email_address 0.1243
```

| Part | Holds |
|---|---|
| `entity` | The entity the field holds; `None` when no candidate scored 0.5 |
| `score` | The calibrated score of `entity`: the precision measured for evidence like it on labelled columns. 0 when `entity` is `None` |
| `alternates` | The other candidates with their scores, highest first |
| `support` | Every piece of evidence behind the verdict. A field detector's piece names what it read in `detail`; a value detector's gives the `share` and count of the field's distinct values it matched. The contributions sum to the fused score that calibration turns into `score` |
| `leaks` | Each entity some of the values hold that the verdict neither names nor sits above |

No verdict holds a value. [The numbers behind a verdict](../how-it-works/numbers.md) shows how contributions become a score.

## Classifying a column, then checking each value

A tool that writes sample values out classifies each column, then checks each value it is about to write; what it withholds is its own decision. The verdict on `email` names the entity the column holds. `notes` gets no entity, lists as a leak the address one of its values holds, and the value check flags that value at index 3:

```python
columns = {
    "email": ["ana.ruiz@example.com", "li.wei@example.org"],
    "notes": [
        "renewal due",
        "paid in full",
        "asked for an invoice",
        "call ana.ruiz@example.com first",
        "no answer",
        "upgrade pending",
        "sent a reminder",
        "paid in full",
    ],
}
verdicts = scanner.classify(
    [Field(("crm", "customers", name), values) for name, values in columns.items()]
)

for verdict, values in zip(verdicts, columns.values()):
    flagged = [i for i, findings in enumerate(scanner.scan_values(values)) if findings]
    leaks = [leak.entity for leak in verdict.leaks]
    print(f"{verdict.path[-1]}: {verdict.entity}, leaks {leaks}, flagged values {flagged}")
```

```text
email: email_address, leaks [], flagged values [0, 1]
notes: None, leaks ['email_address'], flagged values [3]
```

## A field with nothing to find

A `plan` column holds nothing sensitive: its verdict has no entity and a score of 0.

```python
scanner.classify([Field(("crm", "customers", "plan"), ("pro", "free"))])[0]
```

```text
FieldVerdict(path=('crm', 'customers', 'plan'), entity=None, score=0.0, alternates=(), support=(), leaks=())
```

## Groups

When the values of a field are spread over several entities under one group, the group is itself a candidate and can be the verdict. A field mixing email addresses and phone numbers holds `contact`, with its parts as alternates:

```python
scanner.classify(
    [
        Field(
            ("crm", "customers", "contact"),
            ("ana.ruiz@example.com", "+44 20 7946 0958", "li.wei@example.org", "+44 20 7946 0321"),
        ),
    ]
)[0]
```

```text
FieldVerdict(path=('crm', 'customers', 'contact'), entity='contact', score=0.9849,
             alternates=(('phone_number', 0.9792), ('email_address', 0.8947), ('person_name', 0.1053)), ...)
```

A group is a candidate when the entities under it together hold most of the field's distinct values and no entity or group directly under it holds four fifths of the values the group holds. [The numbers page](../how-it-works/numbers.md) lists both thresholds.

## Leaks

An entity that only a few values hold does not give a field its verdict, but it is reported in `leaks`, however few values hold it.

```python
notes = [f"called about invoice {i}" for i in range(6)] + ["SSN 536-90-4417 on file"]

scanner.classify([Field(("crm", "customers", "notes"), tuple(notes))])[0].leaks
```

```text
(Leak(entity='us_ssn', distinct=1, score=0.8, special_use=False),)
```

A leak holds the entity, how many distinct values hold it and its best finding's score, never a value. Its `special_use` is true when every value holding it is a reserved or published test value. A credential differs: a credential's evidence is its best score alone, so a single leaked key among a thousand values gives the field that key's entity as its verdict instead of being averaged away.

`shtum scan` reports each leak as an item of its own at the field.

## Types

A field's `type_hint` limits what it can hold. A numeric, temporal, boolean or UUID type holds only what such a type can carry: a boolean field holds no phone number, a date field only a date of birth. A boolean field, or an integer one of at most 20 distinct values, may also hold a category its name names, such as `gender_code` or `is_female`.

```python
scanner.classify(
    [
        Field(("survey", "responses", "gender_code"), (0, 1, 1, 0, 2), type_hint="integer"),
        Field(("survey", "responses", "zip"), (90210, 10001, 60601), type_hint="integer"),
    ]
)
```

The first verdict is `gender` at 1.0 and the second `postal_code` at 0.7419. Without a hint, the kind comes from the values' Python types, or from texts such as `true`/`false` and `yes`/`no` in any case. The hint names the type the way a database or a dataframe does; it is matched lower-cased and without its parameters, so `NUMERIC(10, 2)` reads as `numeric`.

## Dataframes

A dataframe gives one field per column, its path the `prefix` plus the column's name and its type hint the column's dtype. This needs the `frames` extra, and pandas, polars, pyarrow and every other library narwhals reads work.

```python
import pandas as pd

df = pd.DataFrame(
    {
        "email": ["ana.ruiz@example.com", "li.wei@example.org"],
        "first_name": ["Ana", "Li"],
        "plan": ["pro", "free"],
    }
)

for verdict in scanner.classify(df, prefix=("export",)):
    print(verdict.path, verdict.entity, verdict.score)
```

```text
('export', 'email') email_address 1.0
('export', 'first_name') person_name 0.9375
('export', 'plan') None 0.0
```

All columns of a frame are siblings of each other. A lazy frame raises `TypeError`: collect it first. Nested and object columns give every value, not their distinct ones. `prefix` beside a list of fields raises `TypeError`, since a field carries its own path.

## Names without values

A field with no values is classified from its name and its siblings alone:

```python
scanner.classify([Field(("crm", "customers", "date_of_birth"))])[0].entity
```

```text
'date_of_birth'
```

That is the form for a schema read from a catalog, where the values are not available.

## Disputed fields

When a field's name, with a signal of at least 0.4, and its values, with evidence of at least 0.3, name unrelated entities, or its top candidate and the next unrelated one score within 0.1 of each other, the lower at least 0.3, an adjudicator can settle it. A scanner built without one returns the deterministic verdict. [Installing and using the extras](extras.md) covers `LocalModel`, the adjudicator that asks a model on the same machine.
