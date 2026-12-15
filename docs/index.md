# shtum

**shtum finds sensitive data in text and in values, and classifies the named fields of structured data.** Personal data and credentials alike: a person's name, an email address, a national id, an API key, a password hash. It reports what it finds, where it sits and how sure it is. What a caller withholds, masks or publishes is the caller's decision.

## Four ways in

| Question | Call | Result |
|---|---|---|
| What is sensitive in this text? | `Scanner().scan(text)` | Findings, each an entity, a span in code points, a score and the detector behind it |
| What is sensitive in each of these values? | `Scanner().scan_values(values)` | Findings per value; a pandas, polars or pyarrow series returns a findings frame of its own library |
| What does each of these fields hold? | `Scanner().classify(fields)` | One verdict per field: an entity, a score, the runners-up, the evidence behind it and the entities leaked into it, never a value |
| What do these files hold? | `shtum scan PATH...` | One item per finding or field, masked, with an exit code for CI |

Every way in runs the same detectors over the same taxonomy.

## An example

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

The email address is a finding whose `special_use` names why it never counts as a leak: `example.com` is reserved for documentation. The `plan` field holds nothing sensitive, so its verdict has no entity. [Your first scan](start.md) walks through the same calls and the output of each.

## What it finds

Every finding and verdict names an entity from one taxonomy of nested groups, so a caller can act on `contact` or `credential` without listing what lies beneath.

| Group | Holds, for example |
|---|---|
| `personal` | person names, dates of birth, ages, gender, contact details (email addresses, phone numbers, postal addresses), government ids (national ids, tax ids, passports), online identifiers, and the special categories of personal data (health, ethnicity, religion, political opinion and the rest) |
| `financial` | payment card numbers and security codes, bank account numbers and IBANs, crypto wallet addresses, compensation |
| `credential` | passwords, password hashes, PINs, private keys, API keys and access tokens, with each provider's keys beneath them, and random-looking secrets no rule explains |
| `location` | postal addresses, postal codes, geographic coordinates |

[Entities](reference/entities.md) lists every one with its groups and description.

## Install

```bash
pip install shtum
```

shtum runs on Python 3.11 or newer. The base install depends on `phonenumbers` and `rich-click` — pure Python, with the click and Rich it brings — and never touches the network. Dataframes, Parquet, YAML and XLSX files, tiktoken's token count, a local model, and adapters over Presidio and Kingfisher each arrive through an extra: [installing and using the extras](guide/extras.md).

No detector sends a value off the machine. The base install never touches the network; the one command that does is `python -m shtum.extras.ner`, which fetches the NER model's files, the local model adjudicator accepts only a loopback address, and nothing asks a provider whether a key is live.

## Documentation

**Using shtum.** [Your first scan](start.md) is the first step. The guides cover [scanning text and values](guide/text-and-values.md), [classifying fields and dataframes](guide/fields.md), [scanning files in CI](guide/ci.md), [reading other languages](guide/languages.md), [adding a detector](guide/detectors.md), [the extras](guide/extras.md) and [measuring shtum on your own data](guide/measuring.md). The references list the [Python API](reference/api.md), the [command line](reference/cli.md), the [entities](reference/entities.md), the [detectors](reference/detectors.md), the [language pack format](PACKS.md), the [config file format](CONFIG.md), [measured accuracy](ACCURACY.md) and [measured speed](SPEED.md).

**How it decides.** [From a value to a finding, from a field to a verdict](how-it-works/flow.md) names every stage. [What each extra adds](how-it-works/extras.md) lists the dependencies, models and licences each brings. [The numbers behind a verdict](how-it-works/numbers.md) lists the fitted weights and calibration curves with the sets they were fitted on and the numbers the package's code and data files write in the forms its check reads, with what each is and how it was set; it names the forms the check leaves out and works examples through them, and [reading the accuracy page](how-it-works/accuracy.md) explains what the measured precision, recall and intervals say and what they leave out.

**Internals.** The [architecture](ARCHITECTURE.md) and the [contributor guidelines](GUIDELINES.md) describe the code.

## License

Apache License 2.0 — see [LICENSE](../LICENSE). Third-party material and its licences, including the Betterleaks rules, Presidio's patterns and the name lists, are listed in [NOTICE](../NOTICE).
