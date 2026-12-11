# shtum

[![PyPI](https://img.shields.io/pypi/v/shtum.svg)](https://pypi.org/project/shtum/) [![Docs](https://img.shields.io/badge/docs-site-blue.svg)](https://jakubro.github.io/shtum/) [![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](https://github.com/jakubro/shtum/blob/main/LICENSE) [![Status](https://img.shields.io/badge/status-actively_developed-green.svg)](#)

[Example](#example) · [Quickstart](#quickstart) · [Using shtum](#using-shtum) · [Compared with other tools](#compared-with-other-tools) · [Measured accuracy](#measured-accuracy)

**shtum finds sensitive data in text, in values and in files, and names what each field of a table or document holds.** Personal data and credentials alike: a person's name, an email address, a national id, an API key, a password hash. It reports what it finds, where it sits and how sure it is; what a caller withholds, masks or publishes is the caller's decision.

A value means little without its field, and a field's name means little without its values. Read alone, either one misleads:

- An email pattern flags `alice@example.com` in a test fixture, though `example.com` is reserved for documentation and the address leaks nothing.
- A social security number pattern finds the number, but cannot say it sits in a `notes` column otherwise holding plain text.
- A list of column names does not know `cust_nm`, and calls `notes` harmless whatever its values hold.

A tool that writes sample rows out, a pipeline that shares an export and a job that fails a build on a leaked key each need the same two answers — what a field holds, and which values in it are a problem — and need them without the value being copied into a log.

What shtum does, and what it never does:

- **It reads a field the way a person reads a column.** A verdict weighs the field's name, its siblings' names, its values and its type, lists every piece of evidence it used with what each contributed, and scores the result with the precision measured for evidence like it — `first_name` beside `email` and `phone` is a person's name even when no value is a pattern.
- **It finds what a standard can prove.** Email addresses, phone numbers, payment cards, IBANs, IP and MAC addresses, national identity and tax numbers, private keys, JWTs, password hashes and the provider keys and tokens of a rule corpus, in one string, in each of many values or in files on disk — and names a value a standard reserves for testing as that, instead of dropping it or counting it.
- **It reports and never decides, and it never holds a value.** A finding is a span, a verdict holds no value and `shtum scan` prints none, so its log is safe to keep. No detector sends a value off the machine.

> On 105 hand-labelled columns of GitHub tables, shtum's verdicts were right 87.2% of the time and found 71.4% of the labelled columns. On 900 generated lines holding a secret, it found 851. [Measured accuracy](https://jakubro.github.io/shtum/accuracy/#head-to-head) gives every figure beside the other tools' on the same data.

## Example

`shtum scan` on a small invented export, the report a CI job gets before the file is shared:

```sh
cat > customers.csv <<'EOF'
email,first_name,notes,plan
ana.ruiz@example.com,Ana,renewal due,pro
li.wei@example.org,Li,paid in full,free
tom.okafor@example.net,Tom,SSN 536-90-4417 on file,pro
mia.kowal@example.com,Mia,asked for an invoice,free
omar.haddad@example.org,Omar,upgrade pending,pro
EOF
shtum scan customers.csv
```

```text
LOCATION                  ENTITY         SCORE  EXCERPT     STATUS
customers.csv:email       email_address  1.00   -           reported
customers.csv:first_name  person_name    0.94   -           counted
customers.csv:notes       us_ssn         0.80   in 1 value  counted
2 counted, 0 accepted and 1 reported at or above 0.5; 1 files scanned, 0 skipped as binary
```

Three things here no pattern states:

- `first_name` holds person names, though none of its values matches a pattern: its name and its values say so.
- `notes` is free text, except one value holding a social security number. That value gets an item of its own, and the number is never printed.
- `email` is `reported`, not `counted`: `example.com` and its siblings are reserved for documentation, so a test address never fails the build.

`plan` holds nothing sensitive and is not listed. The command exits `1`, since two items counted.

The same command runs with nothing installed but [uv](https://docs.astral.sh/uv/), reading the file written above:

```sh
uvx shtum scan customers.csv
```

## Quickstart

Requires **Python 3.11+**. Install the library, which brings the `shtum` command with it:

```sh
pip install shtum     # or, for the command alone: uv tool install shtum
```

The base install needs no model and no network. Everything heavier is an extra, named in the install — `pip install 'shtum[frames,parquet]'`, or `'shtum[all]'` for every extra; [installing and using the extras](https://jakubro.github.io/shtum/guide/extras/) lists the libraries each brings:

```sh
pip install 'shtum[frames]'     # or [parquet], [yaml], [xlsx], [speed], [ner], [presidio], [kingfisher], [all]
```

The `ner` extra runs [nvidia/gliner-PII](https://huggingface.co/nvidia/gliner-PII) under the NVIDIA Open Model License, which shtum never downloads on its own: `python -m shtum.extras.ner` fetches its pinned files once. To take the CPU build of PyTorch rather than the CUDA one, install with `pip install "shtum[ner]" --extra-index-url https://download.pytorch.org/whl/cpu`; `all` brings the `ner` extra and takes the same flag.

Scan a string:

```python
from shtum import Scanner

scanner = Scanner()

scanner.scan("Reach Ana at ana.ruiz@example.com or +44 20 7946 0958.")
```

```text
[Finding(entity='email_address', start=13, end=33, score=0.8, detector='formats', special_use='reserved domain', decoded=()),
 Finding(entity='phone_number', start=37, end=53, score=0.95, detector='formats', special_use=None, decoded=())]
```

Each finding names an entity, the span it covers counted in code points, a score and the detector behind it. The address is at a domain reserved for documentation, so `special_use` says why it is not a leak.

Classify the fields of a table, a dataframe or a document:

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

Fail a CI job when a file holds something sensitive:

```yaml
- run: pip install shtum
- run: shtum scan . --quiet
```

`shtum scan` exits `0` when nothing counts, `1` when an item at or above the threshold counts, and `2` when the run fails, such as a path that cannot be read or a config that is not trusted, so the step fails the job on `1`. No value is printed, so the log never holds one.

## Using shtum

The full documentation is on [the shtum site](https://jakubro.github.io/shtum/).

### What shtum does with data

- **It reads, and keeps nothing.** A scan holds a value only while it reads it. A finding is a span in the text and a verdict names an entity, a score and its evidence, so a result copied into a ticket or a log carries no value.
- **Values never leave the machine.** The base install never touches the network. The only command that does is the one that fetches the NER model's files, a local model adjudicator accepts only a loopback address, and nothing asks a provider whether a key is live.
- **It reports and never decides.** A value a standard reserves for testing, such as `127.0.0.1`, `alice@example.com`, a published test card or an example key, is kept and marked in `special_use`. Whether a value is a leak, whose it is and what a law requires of it are the caller's questions.

### What a result looks like

A verdict is a decision with its working shown. For a `customer_email` column of addresses:

```python
verdict = scanner.classify(
    [
        Field(
            ("crm", "customers", "customer_email"),
            ("ana.ruiz@example.com", "li.wei@example.org", "tom.okafor@example.net"),
        )
    ]
)[0]

print(verdict.entity, verdict.score)

for piece in verdict.support:
    print(piece.detector, piece.detail, piece.contribution)
```

```text
email_address 1.0
formats None 0.9853
names:en email token 0.6303
```

`entity` is the verdict and `score` the precision measured for evidence like it on the evaluation's labelled columns: 0.9 means right about nine times in ten on data like theirs. `support` lists every piece of evidence with what it contributed — here the field's name and all three values — so a verdict is never a number to trust blind; [the numbers behind a verdict](https://jakubro.github.io/shtum/how-it-works/numbers/) works through a bare `name` column that becomes a person's name only once its siblings add up. `alternates` holds the runners-up, and `leaks` each entity some of the field's values hold that the verdict does not cover, however few, with how many distinct values hold it and never a value: a `notes` field stays without an entity when one of fifty notes holds a social security number, and lists `us_ssn` in one value.

A finding's score differs: its detector sets it and nothing measures it. `Formats` scores 0.95 where a checksum or a numbering plan proves the match, 0.8 where only its structure does and 0.5 for a pattern alone. A card, an IBAN or a social security number that fails its own check is not reported.

### What it finds

Every finding and verdict names an entity from one taxonomy of nested groups, so a caller can act on `contact` or `credential` without listing what lies beneath.

| Group | Holds, for example |
|---|---|
| `personal` | person names, dates of birth, ages, gender, contact details, government ids, online identifiers and the special categories of personal data |
| `financial` | payment card numbers and security codes, bank account numbers and IBANs, crypto wallet addresses, compensation |
| `credential` | passwords, password hashes, PINs, private keys, API keys and access tokens, with each provider's keys beneath them, and random-looking secrets no rule explains |
| `location` | postal addresses, postal codes, geographic coordinates |

[Entities](https://jakubro.github.io/shtum/reference/entities/) lists every one with its description, and `Taxonomy().extend("loyalty_number", ["personal"])` adds an entity of your own.

### Ways in

| Call | What it does |
|---|---|
| `Scanner().scan(text)` | Findings in one string |
| `Scanner().scan_values(values)` | Findings per value; a pandas, polars or pyarrow series returns a findings frame of its own library |
| `Scanner().classify(fields)` | One verdict per field, from a list of `Field`s or a dataframe |
| `shtum scan PATH...` | One item per finding or field in the files named, masked, with an exit code for CI |
| `shtum.readers.read(path)` | The documents `shtum scan` reads from a file, so a tool of your own can classify a file's fields without the command |

Every way in runs the same detectors over the same taxonomy. Full reference: [the Python API](https://jakubro.github.io/shtum/reference/api/) and [the command line](https://jakubro.github.io/shtum/reference/cli/).

### Dataframes

A pandas, polars or pyarrow dataframe goes in as it is, with the `frames` extra: one verdict per column, its path prefixed with what you pass.

```python
import pandas as pd

df = pd.DataFrame(
    {
        "email": ["ana.ruiz@example.com", "li.wei@example.org", "tom.okafor@example.net"],
        "first_name": ["Ana", "Li", "Tom"],
        "plan": ["pro", "free", "pro"],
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

`scanner.scan_values(df["email"])` returns a findings frame of the same library, one row per finding with the index of its value.

### Scanning files in CI

`shtum scan PATH...` reads every file named and every file under each folder named: CSV, TSV, Parquet, JSON, JSON Lines, YAML, TOML, `.env`, INI, `.properties`, SQL dumps, XLSX and XML as fields, notebooks and archives member by member, and any other UTF-8 file as text. Its text report is one item per line, in the shape shown in [Example](#example), and `--format sarif` writes SARIF 2.1.0 for code scanning:

```yaml
name: shtum

on: [push, pull_request]

jobs:
  scan:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      security-events: write
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.13"
      - run: pip install shtum
      - run: shtum scan . --format sarif > shtum.sarif
      - uses: github/codeql-action/upload-sarif@v4
        if: always()
        with:
          sarif_file: shtum.sarif
```

A fixture holding invented values is accepted in a `.shtum-allow` file, a lower `--threshold` adds what scores lower, and `--workers` reads files in parallel. A `.shtum.toml` adds the opt-in detectors, a local model as adjudicator, languages, and detectors and entities of your own; a scan reads one once `shtum trust` records it, and a CI job passes it with `--config .shtum.toml` ([the config file](https://jakubro.github.io/shtum/config/)). [Scanning files in CI](https://jakubro.github.io/shtum/guide/ci/) covers the exit codes, the allow file, special-use values, SARIF and a scan of only the files a branch changed.

### Detectors

Every way in runs a built-in set: a field-name detector for each language pack, then `Formats` for the values a checksum, a grammar or a numbering plan can prove, `Credentials` for private keys, JWTs, password hashes and passwords in URIs, `Rules` for provider keys and tokens from the [Betterleaks](https://github.com/betterleaks/betterleaks) rule corpus, and `Randomness` for random-looking secrets no rule explains. `PersonNames`, a local model for free text, and adapters over Presidio and Kingfisher are opt-in. A detector is anything with a `name`, the `entities` it may report and a `detect(texts)` or an `assess(field, siblings)`, so `Scanner([*Scanner().detectors, mine])` adds yours. [The detectors reference](https://jakubro.github.io/shtum/reference/detectors/) lists each one, and [adding a detector](https://jakubro.github.io/shtum/guide/detectors/) writes one.

### Further features

- **Names attached to values.** In text, a name attached to a value — `password: ...`, `dob=1990-04-12`, a JSON key, an `INSERT` column list, a header line — is read as a field's name is, its block's other names as siblings, so `User name: lkernan` holds a username. The value is a finding only when it is plausible for what the name says, and never when it is a reference such as `${DB_PASSWORD}` or a placeholder such as `<your-token-here>`.
- **Encoded values.** A value in base64, percent-encoding or hex, up to five encodings deep, is decoded and scanned again. A finding inside is reported at the encoded run and names the encodings in `Finding.decoded`; the decoded value is never shown.
- **Language packs.** `Scanner()` reads English. A pack holds a language's column-name vocabulary and vetoes, the words its values hold and the street addresses and postcodes of its countries, and `Scanner(language=("en", "de"))` reads several at once, each column judged by the pack that knows it. Packs ship for `cs`, `de`, `es`, `fr`, `it`, `nl`, `pl`, `pt` and `sk`, each read only when named, and a pack of your own is one TOML file: [reading other languages](https://jakubro.github.io/shtum/guide/languages/).
- **Dataframes.** `scanner.classify(df, prefix=("export",))` gives one verdict per column of a pandas, polars or pyarrow frame, and `scanner.scan_values(df["email"])` a findings frame of the same library, with the `frames` extra.
- **A local model as adjudicator.** A field whose name and values point two ways can go to a model served on your own machine, through `Scanner(adjudicator=LocalModel(...))`, which accepts only a loopback address.
- **Free text, with a local model.** The `ner` extra adds person names, street addresses and the special categories of personal data — health, religion, political opinion, sexual orientation, ethnicity, biometric data — in running text, which the default install finds only by their formats.
- **A sample writer and a log scrubber in a few lines.** A tool that writes sample values out classifies each column and checks each value it is about to write; a scrubber replaces each finding with its entity, working from the end of the line so earlier spans stay valid. Both are worked through in [classifying fields](https://jakubro.github.io/shtum/guide/fields/) and [scanning text and values](https://jakubro.github.io/shtum/guide/text-and-values/).
- **Your own measurements.** `shtum.eval` ships the labelled-data formats and the scorers behind the accuracy page, so shtum can be measured on your own data the same way.

## Compared with other tools

### Closest neighbours

| Project | What it does | How shtum differs |
|---|---|---|
| [Presidio](https://github.com/data-privacy-stack/presidio) | Detects and anonymizes PII in text, images and structured data with pluggable recognizers: patterns with checksums, named-entity models and context words | A framework to build a pipeline from, where shtum is the field-level layer. It runs Presidio as one detector among its own (`shtum.extras.presidio`) and judges a field from its name, siblings and all its values, not from each value alone |
| [presidio-structured](https://pypi.org/project/presidio-structured/) | Runs Presidio over a dataframe or a JSON document and maps column and key names to the PII entities it detected | Its default strategy names a column by the type found most often among its values' findings. Measured on the same GitHub columns it is right 51.6% of the time, shtum 87.2% |
| [Betterleaks](https://github.com/betterleaks/betterleaks), [gitleaks](https://github.com/gitleaks/gitleaks), [Kingfisher](https://github.com/mongodb/kingfisher) | Scan code, git history and files for secrets with regex rules; Betterleaks validates a key with its provider on request and Kingfisher by default | Secrets only, with no notion of a field. shtum reads the Betterleaks rule corpus offline, never checks a key with its provider, and adds the personal data a column holds. On CredData gitleaks and Kingfisher are the more precise (0.854 and 0.867 against 0.697), and shtum finds more of the labelled secrets (0.617 against 0.444 and 0.105) |
| [Snowflake `SYSTEM$CLASSIFY`](https://docs.snowflake.com/en/sql-reference/stored-procedures/system_classify), [Amazon Macie](https://docs.aws.amazon.com/macie/latest/user/what-is-macie.html), [Google Sensitive Data Protection](https://cloud.google.com/sensitive-data-protection/docs/sensitive-data-protection-overview) | Classify the columns of a table in one vendor's warehouse, the objects in a bucket, or Google Cloud resources and the content sent to its API | They run inside one vendor's service over data kept there. shtum runs where the file is, sends nothing, and works on any data a program can hold as strings |

![Precision and recall of shtum, Presidio and presidio-structured on hand-labelled GitHub columns](https://github.com/jakubro/shtum/raw/main/docs/accuracy/head-to-head-trl-gittables.svg)

![Precision and recall of shtum, Betterleaks, gitleaks and Kingfisher on CredData](https://github.com/jakubro/shtum/raw/main/docs/accuracy/head-to-head-creddata.svg)

The figures are from [the head-to-head section of the accuracy page](https://jakubro.github.io/shtum/accuracy/), measured on the pinned versions it names; the page publishes every row, shtum's losses included.

### What shtum is not

- **Not a redaction tool.** It names what it found and where. Masking, dropping and publishing are the caller's, and a few lines turn its findings into either.
- **Not a live-key checker.** Nothing asks a provider whether a key is active.
- **Not a data catalog or a governance platform.** No hosted service, no tags written back to a warehouse, no policy about what to do with a finding.
- **Not a guarantee of recall.** Names are the weakest class: the default install finds no person name in running text, and a column whose values carry no pattern and whose name says nothing stays without an entity.
- **Not right on data unlike its evaluation's.** There a score can overstate precision, and the accuracy page says where.

## Measured accuracy

**shtum publishes what it gets right and wrong, per entity and per dataset, its losses beside its wins.** The numbers are measured on columns kept out of the fit that produced the scores, and the page is generated by a script, not written by hand.

[Measured accuracy](https://jakubro.github.io/shtum/accuracy/) holds precision and recall with their 95% intervals for each entity on each dataset, how far a score can be trusted, the same data run through pinned versions of Presidio, Betterleaks, gitleaks and Kingfisher, and how much personal data shtum masks in the free text of PIIMB, the PII Masking Benchmark, scored with PIIMB's own metrics.

The labelled-data formats and the scorers behind everything but the PIIMB scores ship in the package, so shtum can be measured on any data the same way, with no network or model:

```python
from shtum import Scanner
from shtum.eval import load_fields, score_fields

scanner = Scanner()

labelled = load_fields("fields.jsonl")
verdicts = scanner.classify([item.field for item in labelled])

print(score_fields(labelled, verdicts).render())
```

[Measuring shtum on your own data](https://jakubro.github.io/shtum/guide/measuring/) shows the file format and the report.

## License

Copyright 2026 Jakub Roman. Distributed under the [Apache License 2.0](https://github.com/jakubro/shtum/blob/main/LICENSE). Third-party material and its licences, including the Betterleaks rules, Presidio's patterns and the name lists, are listed in [NOTICE](https://github.com/jakubro/shtum/blob/main/NOTICE).
