# shtum

Find sensitive data in values, and classify named fields of structured data.

shtum looks for personal data and credentials alike — a person's name, an email address, a national id, an API key, a password hash — in a string, in each of many values, in the named fields of a table or document, and in files on disk. It reports what it finds, where, and how sure it is. What a caller withholds, masks or publishes is the caller's decision.

## One engine, every way in

| You ask | You call | You get |
|---|---|---|
| What is sensitive in this text? | `Scanner().scan(text)` | Findings, each an entity, a span in code points, a score and the detector behind it |
| What is sensitive in each of these values? | `Scanner().scan_values(values)` | Findings per value; a pandas, polars or pyarrow series returns a findings frame of its own library |
| What does each of these fields hold? | `Scanner().classify(fields)` | One verdict per field: an entity, a score, the runners-up, the evidence behind it and the entities leaked into it, never a value |
| What do these files hold? | `shtum scan PATH...` | One item per finding or field, masked, with an exit code for CI |

Every way in runs the same detectors over the same taxonomy.

```python
from shtum import Field, Scanner

scanner = Scanner()

scanner.scan("Reach Ana at ana.ruiz@example.com or +44 20 7946 0958.")
# [Finding(entity='email_address', start=13, end=33, score=0.8, detector='formats', special_use='reserved domain', decoded=()),
#  Finding(entity='phone_number', start=37, end=53, score=0.95, detector='formats', special_use=None, decoded=())]

scanner.classify(
    [
        Field(("crm", "customers", "email"), ("ana.ruiz@example.com", "li.wei@example.org")),
        Field(("crm", "customers", "first_name"), ("Ana", "Li")),
        Field(("crm", "customers", "plan"), ("pro", "free")),
    ]
)
# [FieldVerdict(path=('crm', 'customers', 'email'), entity='email_address', score=1.0, ...),
#  FieldVerdict(path=('crm', 'customers', 'first_name'), entity='person_name', score=0.9375, ...),
#  FieldVerdict(path=('crm', 'customers', 'plan'), entity=None, score=0.0, ...)]
```

A dataframe goes in as it is: `scanner.classify(df, prefix=("export",))` gives one verdict per column, and `scanner.scan_values(df["email"])` a frame of findings, with the `frames` extra.

## What it promises, and what it does not

shtum promises:

- **It reports and never decides.** A finding or a verdict names an entity, a score and the evidence; withholding, masking and publishing stay with the caller. A value a standard reserves for testing is kept and marked, never dropped.
- **It never holds a value it found.** A finding is a span and a verdict holds no value, and `shtum scan` never prints one, so its log is safe to keep.
- **Values never leave the machine.** The base install never touches the network, a local model adjudicator accepts only a loopback address, and nothing asks a provider whether a key is live.
- **A score is a measured precision.** A score of 0.9 means right about nine times in ten on data like the evaluation's.

shtum does not promise:

- **To find every value.** Each entity's recall, and where it is weak, is on [the accuracy page](https://jakubro.github.io/shtum/accuracy/).
- **To be right on data unlike the evaluation's.** There a score can overstate precision.
- **To judge what a finding means.** Whether a value is a leak, whose it is and what a law requires of it are the caller's questions.

## Three uses

A tool that writes sample values out classifies each column, then checks each value it is about to write; what it withholds is its own decision. Here the verdict on `email` names the entity the column holds, and `notes` gets no entity but lists as a leak the address one of its values holds, the value the check flags at index 3:

```python
from shtum import Field, Scanner

scanner = Scanner()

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
# email: email_address, leaks [], flagged values [0, 1]
# notes: None, leaks ['email_address'], flagged values [3]
```

A CI job fails when a data file holds something sensitive. `shtum scan` exits `1` when an item counts and `0` when none does, so a step that runs it fails the job:

```yaml
- run: pip install shtum
- run: shtum scan tests/fixtures --quiet
```

A log scrubber replaces each finding with its entity, working from the end of the line so that the spans of the earlier findings stay valid:

```python
from shtum import Scanner

scanner = Scanner()

line = "2026-12-07 INFO login ok user=ana.ruiz@example.com from 8.8.8.8 card 4111 1111 1111 1111"

for finding in sorted(scanner.scan(line), key=lambda found: found.start, reverse=True):
    line = line[: finding.start] + f"[{finding.entity}]" + line[finding.end :]

print(line)
# 2026-12-07 INFO login ok user=[email_address] from [ip_address] card [payment_card_number]
```

## What it finds

Every finding and verdict names an entity from one taxonomy of nested groups, so a caller can act on `contact` or `credential` without listing what lies beneath.

| Group | Holds, for example |
|---|---|
| `personal` | person names, dates of birth, ages, gender, contact details (email addresses, phone numbers, postal addresses), government ids (national ids, tax ids, passports), online identifiers, and the special categories of personal data (health, ethnicity, religion, political opinion and the rest) |
| `financial` | payment card numbers and security codes, bank account numbers and IBANs, crypto wallet addresses, compensation |
| `credential` | passwords, password hashes, PINs, private keys, API keys and access tokens, with each provider's keys beneath them, and random-looking secrets no rule explains |
| `location` | postal addresses, postal codes, geographic coordinates |

A finding whose value a standard reserves or a vendor publishes for testing — `127.0.0.1`, `alice@example.com`, a published test card, an example key — or that fails the checksum or structure its own format defines is kept and names why in `special_use`, so a caller can tell it apart. The full list, with a description of each entity, is [`src/shtum/taxonomy/entities.toml`](https://github.com/jakubro/shtum/blob/main/src/shtum/taxonomy/entities.toml). `Taxonomy().extend("loyalty_number", ["personal"])` adds an entity of your own.

## Names in text

In text, a name attached to a value — `password: ...`, `dob=1990-04-12`, a JSON key, an `INSERT` column list, a header line — is read as a field's name is, its block's other names as siblings, so `User name: lkernan` holds a username. The value is a finding only when it is plausible for what the name says — a password of four characters or more, a name made of letters — and never when it is a reference such as `${DB_PASSWORD}` or a placeholder such as `<your-token-here>`.

An encoded value — base64, standard or URL-safe, percent-encoding, hex, up to five encodings deep — is decoded and scanned again. A finding inside is reported at the encoded run, names the encodings in `Finding.decoded`, and never shows the decoded value.

## How a field gets its verdict

- **Its name**, read against a vocabulary for its language, glued, abbreviated and numbered names such as `lastname`, `cust_nm` and `street_2` included, with vetoes: `mac_address` is not a postal address, and `company_name` is not a person.
- **Its values**, each distinct one scanned once. An entity's evidence is its best score times the share of distinct values holding it; a credential's is its best score alone, so one leaked key is never averaged away.
- **Its words and ranges**: values drawn mostly from one of the language's word lists — gender or ethnicity words — name their entity on their own; education and occupation words, single letters such as `M` and `F`, country names, and numbers within a range, such as a latitude's, only back what the field's name says.
- **Its siblings**: fields sharing a parent path are context for each other.
- **Its type**: a numeric, temporal or boolean field holds only what such a type can carry; a boolean field, or an integer one of 20 distinct codes or fewer, may also hold a category its name names, such as `is_female` or `gender_code`.
- **Its weights**: each kind of evidence — a name, a sibling, value words, a backing, the values, a lowering — counts by a weight fitted per entity on real labelled columns (a lowering keeps its starting weight, which no training column moves), shipped in [`src/shtum/classify/weights.toml`](https://github.com/jakubro/shtum/blob/main/src/shtum/classify/weights.toml), and the evidence adds up. `support` lists every piece with what it contributed: for a `customer_email` column of addresses, `names:en` `email token` +0.63 and `formats` on every value +0.99. A bare `name` column of two-word values beside `email` and `phone` columns is `person_name` from its name, +0.28, and each sibling, +0.12.
- **Its score** is the precision measured for evidence like it on held-out data: 0.9 means right about nine times in ten on data like the evaluation's.
- **A dispute** — name and values pointing two ways — can go to a model running on your own machine, through `Scanner(adjudicator=LocalModel(...))`.
- **What leaked into it**: `leaks` lists each entity some of its values hold that the verdict does not cover, however few, with how many distinct values hold it and its best score. A `notes` field stays without an entity when one of fifty notes holds a social security number, and lists `us_ssn` in one value.

`Scanner()` reads English. `language` takes several language packs at once, shipped codes or pack files in the format [Language packs](https://jakubro.github.io/shtum/packs/) documents, each column judged by the pack that knows it: `Scanner(language=("en", Path("mine.toml")))`. A pack holds a language's column-name vocabulary and vetoes, the words its values hold, and the street addresses and postcodes of its countries. Besides `en`, packs ship for `cs`, `de`, `es`, `fr`, `it`, `nl`, `pl`, `pt` and `sk`, each read only when named, as in `Scanner(language=("en", "de"))`; [Measured accuracy](https://jakubro.github.io/shtum/accuracy/) says what measures each.

## Detectors

| Detector | Finds | Comes with |
|---|---|---|
| `FieldNames` | what a field's name says it holds, per language | the base install, in the built-in set |
| `Formats` | email addresses, phone numbers, payment cards (Luhn), IBANs (mod-97), IP and MAC addresses, US Social Security numbers, the national identity and tax numbers of Germany, France, Spain, Portugal, Italy, the Netherlands, Poland, Czechia, Slovakia, the UK, Ireland, Sweden, Finland, Norway, Denmark, Canada, Australia, Brazil and India by their checks (a bare run of digits only after a word naming it, as in `BSN: 123456782`), coordinates, and the street addresses and postcodes of each language pack the scanner reads: for `en`, of the US, the UK, Canada, Australia and Ireland, and UK and Canadian postcodes | the base install, in the built-in set |
| `Credentials` | private key blocks, JWTs, password hashes, passwords in URIs, `Bearer` tokens and `Basic` credentials | the base install, in the built-in set |
| `Rules` | provider keys and tokens, and passwords and keys no provider prefix gives away, from the [Betterleaks](https://github.com/betterleaks/betterleaks) rule corpus and its filters; GitHub and npm tokens are checked against the CRC32 they end in and PyPI tokens against the macaroon they encode, offline | the base install, in the built-in set |
| `Randomness` | random-looking secrets no rule explains, judged by token efficiency; UUIDs, ULIDs and other ids random by design are left alone, as are digests, base64 text and SSH public keys that declare themselves | the base install, in the built-in set |
| `PersonNames` | person names in lone values, from lists of given and family names | the base install, opt-in |
| `shtum.extras.ner.NER` | person names, street addresses and the special categories — health, religion, political opinion, sexual orientation, ethnicity, biometric data — in free text, with a local model | the `ner` extra, opt-in |
| `shtum.extras.presidio.Presidio` | whatever a [Presidio](https://github.com/data-privacy-stack/presidio) analyzer finds, mapped onto the taxonomy | the `presidio` extra, opt-in |
| `shtum.extras.kingfisher.Kingfisher` | whatever [Kingfisher](https://github.com/mongodb/kingfisher)'s rules find, never checking a secret with its provider | the `kingfisher` extra, opt-in |
| `shtum.extras.llm.LocalModel` | settles disputed fields, as the scanner's adjudicator | the base install, opt-in |

A detector is anything with a `name`, the `entities` it may report, and either `detect(texts)` returning findings or `assess(field, siblings)` returning signals about a field. `Scanner([*Scanner().detectors, mine])` adds yours to the built-in set.

## Install

```bash
pip install shtum
```

shtum runs on Python 3.11 or newer. The base install depends on `phonenumbers` and `rich-click` — pure Python, with the click and Rich it brings — and never touches the network. Everything heavier is an extra:

| Extra | Adds |
|---|---|
| `frames` | pandas, polars and pyarrow inputs and outputs, through narwhals |
| `parquet` | Parquet files in `shtum scan` and `shtum.readers` |
| `yaml` | YAML files, through ruamel.yaml |
| `xlsx` | XLSX workbooks, through python-calamine |
| `speed` | tiktoken counts the tokens `Randomness` and the secret rules measure, in place of shtum's own counter, in `shtum scan` and `Scanner` alike; the counts are the same |
| `ner` | the NER detector |
| `presidio` | the Presidio adapter |
| `kingfisher` | the Kingfisher adapter |

The `ner` extra runs [nvidia/gliner-PII](https://huggingface.co/nvidia/gliner-PII), released under the NVIDIA Open Model License. shtum never downloads it on its own: `python -m shtum.extras.ner` fetches its pinned files once. To take the CPU build of PyTorch rather than the CUDA one, install with `pip install "shtum[ner]" --extra-index-url https://download.pytorch.org/whl/cpu`.

## Readers

`shtum.readers.read(path)` turns a file into the documents `shtum scan` reads: one per file, archive member or notebook cell, each with its `fields` when structured or its `text`, so a tool of your own can classify a file's fields without the command.

## `shtum scan`

The `shtum` command reports the sensitive data in files, before they are shared or in CI. It never prints a value: each item shows where it is, the entity it holds, its score and, for a value, a masked excerpt.

```text
shtum scan PATH... [--threshold SCORE] [--allow FILE] [--format text|sarif] [--workers N] [--quiet]
```

```text
$ shtum scan exports
LOCATION                  ENTITY         SCORE  EXCERPT          STATUS
exports/notes.txt:3:5     github_pat     0.95   ghp_…(40 chars)  counted
exports/people.csv:email  email_address  1.00   -                accepted
1 counted and 1 accepted at or above 0.5; 2 files scanned, 0 skipped as binary
```

The text above is the report piped, one item per line, with stderr holding warnings and problems alone. On a terminal the same items are a table, and a progress bar on stderr counts the files scanned; `-q` silences the progress. `shtum --help` and `shtum scan --help` list the options with their exit codes and examples.

### What it reads

Each file named, and every file under each directory named, recursively. Inside a git work tree git's ignore rules apply below a directory named, and a repository nested inside it is walked with its own; a directory named is read even when git ignores it, with only the `.gitignore` files inside it applying. Where git cannot list a folder, a warning says so and every file in it is read. Files named on the command line are read first, in the order given, and a file reached by more than one path is read once.

- **CSV, TSV, Parquet, JSON, JSON Lines, YAML, TOML, `.env`, INI, `.properties`, SQL dumps, XLSX and XML** give one verdict per field: a column, a path of keys such as `users.email` or `db.password`, every value of a repeated key included, a table column of an `INSERT ... VALUES` or `COPY ... FROM stdin` dump such as `customers.email`, a sheet column such as `People.email`, an element path. An entity some of a field's values hold that its verdict does not cover, such as one customer's social security number in a `notes` column, is an item of its own at the field, counted like a finding in text, its excerpt saying in how many distinct values. A column name or key that itself holds sensitive data is an item of its own, shown masked. Parquet needs the `parquet` extra, YAML the `yaml` extra and XLSX the `xlsx` extra. An XML file declaring an entity is refused rather than expanded.
- **Notebooks** have each cell's source and text outputs scanned as text, located as `analysis.ipynb:cell-3:2:5`; images are skipped.
- **Archives** — `.zip`, `.tar`, `.tar.gz`, `.tgz` and `.gz` — have each member read by the same rules and located after the archive's name, as `exports.zip:people.csv:email`. A member decompressing past 256 MiB, an archive past 1 GiB or 100,000 members, or archives nested more than three deep are refused rather than read.
- **Any other file that decodes as UTF-8** gives each finding with its line and column, counted in characters. A binary file, or one that is not UTF-8, is skipped and counted.

### Exit codes

`0` when nothing counts, `1` when an item at or above the threshold counts — neither accepted nor special-use — `2` when a path named does not exist, a file cannot be read, or a path named gives no file to scan — a folder holding none or one that cannot be looked into, or files that are all binary — whatever the other files hold; each such path is named on stderr with why. A folder found inside a folder named that cannot be looked into is passed over. An error nothing foresaw also exits `2`, with one `shtum: error:` line on stderr that never prints a value; `shtum --debug scan ...` raises its traceback instead.

### Threshold

`--threshold` sets the lowest score that counts, 0.5 by default. A field's verdict scores 0.5 at least, so a lower threshold changes only what scores lower: a weaker leak in a field, a finding in a text file and one in a field name.

### Allow file

`.shtum-allow` in the working directory, or the file `--allow` names, holds one entry per line. `glob` accepts every item in the files it matches; `glob:field` accepts only the fields it matches, a masked name in its masked form, such as `export.csv:ghp_*`. Paths are matched as the report shows them. A line whose first non-blank character is `#` is a comment; a `#` anywhere else is part of the entry, since a repeated or unnamed column is named like `email#2` or `#5`. An accepted item is shown as accepted and never fails the run.

### Special-use values

A value a standard reserves or a vendor publishes for testing is shown as `reported` and never counts, whatever the threshold: an address that is not globally routable — loopback, unspecified, private, link-local, documentation and the other special-purpose ranges — an email at `example.com`, `example.net`, `example.org` or under `.example`, `.test`, `.invalid` or `.localhost`, a card number payment processors publish for testing, a key a vendor publishes as an example or marks as a test key, and a token failing the check its own format defines — a GitHub or npm token whose checksum does not hold, a PyPI token that is no macaroon, a private key block whose body does not parse. A field's item is reported when every value matching it is special-use, and counted when any is not; a public address such as `8.8.8.8` counts.

### Workers

`--workers` sets how many files are read at once, each in a process of its own; the default is the CPUs usable. `--workers 1` reads them in the command's own process. The report, its order and the exit code are the same for every count. [Measured speed](https://jakubro.github.io/shtum/speed/) times a scan of a public repository beside gitleaks and Betterleaks.

### SARIF

`--format sarif` writes SARIF 2.1.0 for a CI to annotate: one result per item, columns counted in characters, an accepted item marked as suppressed, a special-use one at level `note` with why, and each file's URI percent-encoded from the bytes of its name.

## Accuracy

[Measured accuracy](https://jakubro.github.io/shtum/accuracy/) publishes what `classify` gets right and wrong, per entity and per dataset, where it is weak as plainly as where it is strong, how far its scores can be trusted, the same data run through pinned versions of Presidio, Betterleaks, gitleaks and Kingfisher, and how much personal data it masks in the free text of PIIMB, the PII Masking Benchmark, scored with PIIMB's own metrics. `shtum.eval` ships the labelled-data formats and scorers behind everything but the PIIMB scores, so you can measure shtum on your own data the same way.

## License

Apache License 2.0 — see [LICENSE](https://github.com/jakubro/shtum/blob/main/LICENSE). Third-party material and its licences, including the Betterleaks rules, Presidio's patterns and the name lists, are listed in [NOTICE](https://github.com/jakubro/shtum/blob/main/NOTICE).
