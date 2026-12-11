# Your first scan

This page installs shtum and calls each of its four ways in once: a string, a list of values, a set of fields and a folder of files. Every output shown is what the code prints.

## Install

```bash
pip install shtum
```

shtum runs on Python 3.11 or newer. The base install needs no network and no model. The extras in [installing and using the extras](guide/extras.md) add dataframes, more file formats and more detectors.

## Scan a string

```python
from shtum import Scanner

scanner = Scanner()

scanner.scan("Reach Ana at ana.ruiz@example.com or +44 20 7946 0958.")
```

```text
[Finding(entity='email_address', start=13, end=33, score=0.8, detector='formats', special_use='reserved domain', decoded=()),
 Finding(entity='phone_number', start=37, end=53, score=0.95, detector='formats', special_use=None, decoded=())]
```

Each `Finding` names an entity from the [taxonomy](reference/entities.md), the span it covers counted in code points (`text[13:33]` is the address), a score between 0 and 1, and the detector that found it. `special_use` is `None` for an ordinary value. The address is at `example.com`, a domain reserved for documentation, so it says why: a finding is kept and marked, never dropped, so a caller can tell a test value from a leak.

## Scan values

```python
scanner.scan_values(["ana.ruiz@example.com", None, "nothing sensitive here", "+44 20 7946 0958"])
```

```text
[[Finding(entity='email_address', start=0, end=20, score=0.8, detector='formats', special_use='reserved domain', decoded=())],
 [],
 [],
 [Finding(entity='phone_number', start=0, end=16, score=0.95, detector='formats', special_use=None, decoded=())]]
```

The result holds one list per value, in input order. `None` holds nothing.

## Classify fields

A `Field` is a named column or key with its values. Fields that share a parent path are siblings, and a field's name, its siblings' names and its values all count toward its verdict.

```python
from shtum import Field

verdicts = scanner.classify(
    [
        Field(("crm", "customers", "email"), ("ana.ruiz@example.com", "li.wei@example.org")),
        Field(("crm", "customers", "first_name"), ("Ana", "Li")),
        Field(("crm", "customers", "plan"), ("pro", "free")),
    ]
)

for verdict in verdicts:
    print(verdict.path[-1], verdict.entity, verdict.score)
```

```text
email email_address 1.0
first_name person_name 0.9375
plan None 0.0
```

Each `FieldVerdict` also carries the runners-up in `alternates`, the evidence behind the verdict in `support` and the entities some of the values hold beyond it in `leaks`. No verdict holds a value. A verdict's score is the precision measured for evidence like it on labelled columns: 0.9375 is the share of verdicts backed by that much evidence that named the right entity. [The numbers behind a verdict](how-it-works/numbers.md) shows where 0.9375 comes from.

## Scan files

`shtum scan` reads files and folders. Two files to try:

```csv
name,email,phone,plan
Ana Ruiz,ana.ruiz@example.com,+44 20 7946 0958,pro
Li Wei,li.wei@example.org,+44 20 7946 0321,free
Tom Okafor,tom.okafor@example.net,+44 20 7946 0777,pro
```

saved as `exports/people.csv`, and

```text
Call notes
Reach Ana at ana.ruiz@example.com or +44 20 7946 0958.
No other contact details.
```

saved as `exports/notes.txt`.

```bash
shtum scan exports
```

```text
LOCATION                  ENTITY         SCORE  EXCERPT          STATUS
exports/notes.txt:2:14    email_address  0.80   ana.…(20 chars)  reported
exports/notes.txt:2:38    phone_number   0.95   +44 …(16 chars)  counted
exports/people.csv:name   person_name    0.56   -                counted
exports/people.csv:email  email_address  1.00   -                reported
exports/people.csv:phone  phone_number   1.00   -                counted
3 counted, 0 accepted and 2 reported at or above 0.5; 2 files scanned, 0 skipped as binary
```

The CSV gives one verdict per column, so its items name a column; the text file gives each finding with its line and column. An item is `reported` when its value is reserved for documentation or testing, and `counted` otherwise; the command exits `1` because three items counted. No value is ever printed: the excerpt of a text finding shows its first characters and its length.

[Scanning files in CI](guide/ci.md) covers the threshold, the allow file and SARIF output, [the config file](CONFIG.md) adds detectors, languages and entities to a scan, and the [command line reference](reference/cli.md) lists every option.

## Related pages

- [Scanning text and values](guide/text-and-values.md) and [classifying fields and dataframes](guide/fields.md) cover the two library calls in depth.
- [From a value to a finding, from a field to a verdict](how-it-works/flow.md) names every stage between an input and its result.
- [Measured accuracy](ACCURACY.md) publishes how often each entity is right and wrong.
