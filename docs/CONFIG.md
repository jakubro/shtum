# The config file

A `.shtum.toml` chooses what `shtum scan` runs beyond the built-in detectors: the opt-in detectors, a local model as adjudicator, detectors and entities of your own, language packs, and the threshold and allow file a repository keeps. `Scanner.from_config(path)` builds the same scanner in Python. Without a config, `shtum scan` runs the built-in set in English, and `Scanner()` never reads one.

```toml
# .shtum.toml - paths are relative to this file

threshold = 0.8
allow = "ci/allow.txt"
language = ["en", "de", "packs/acme.toml"]

[entities]
loyalty_number = ["personal"]

[[detectors]]
use = "people"

[[detectors]]
use = "ner"
batch_size = 8

[[detectors]]
use = "acme_shtum.loyalty:LoyaltyCards"
prefix = "LC"

[adjudicator]
use = "llm"
url = "http://127.0.0.1:11434/v1"
model = "qwen3:8b"
```

## Finding a config

`shtum scan` reads the nearest `.shtum.toml` in the working folder or above it. The scanned paths play no part in the search.

| Flag | Effect |
|---|---|
| `--config FILE` | Reads exactly that file, with no search and no trust record needed; the summary line says `(named)` |
| `--no-config` | Ignores every config: the built-in set and the flags alone |

`--config` and `--no-config` together are a usage error. A config found by the search is read only while it is trusted.

## Trust

A detector named by an import path runs code when the scanner is built, and a keyword argument is passed to whatever the path names. A config found by the search could come from a repository that was only cloned, so `shtum scan` reads it only once `shtum trust` has recorded it.

```text
$ shtum scan .
shtum: ../.shtum.toml is not trusted; review it, then run `shtum trust`, or pass --config or --no-config

$ shtum trust
trusted ../.shtum.toml (sha256 3f9a1c...)
  detectors: built-in, people, ner, acme_shtum.loyalty:LoyaltyCards
  adjudicator: llm at http://127.0.0.1:11434/v1
  threshold 0.8, allow ../ci/allow.txt, language en de ../packs/acme.toml, 1 entity of its own
  not checked until `shtum scan` builds the scanner, since checking them runs code: that each module:Class imports, that each constructor takes its keys, that each extra and model is installed, and that each entity a detector reports is declared
```

`shtum trust [FILE]` checks the config, `FILE` or the nearest one, which is named `.shtum.toml`, and records its resolved path and the SHA-256 of its bytes under `$XDG_STATE_HOME/shtum/`, or `~/.local/state/shtum/` when that is unset, on every operating system. It then prints what the config runs. Nothing is recorded for an invalid config. Trust runs none of the config's code, so it checks only what the file states (see [Validation](#validation)): a trusted config can still be refused by the first scan, for a module that does not import, a key a constructor does not take, a missing extra or model, or an entity left undeclared. A file not named `.shtum.toml` is never found by the search, so `shtum trust` refuses it and `--config` reads it. `shtum trust --revoke [FILE]` removes the record.

A config that was never trusted, or whose bytes or resolved path differ from its record, makes `shtum scan` refuse before it reads any file, with exit code `2`. The message names the file, says whether it was never trusted or changed since, and names `shtum trust`, `--config` and `--no-config`. The same bytes at another path are a config that was never trusted.

The fingerprint covers the config's bytes alone, not the pack files, the allow file, the NER model or the code of a module the config imports.

## Keys

| Key | Holds | Meaning |
|---|---|---|
| `threshold` | number, 0 to 1 | The lowest score that counts; `--threshold` overrides it |
| `allow` | string | The path of the allow file; `--allow` overrides it. A file named here that cannot be read ends the run with exit code `2`. Without it the allow file is `.shtum-allow` beside the config, skipped when absent |
| `language` | string or list of strings | Shipped language codes, and pack files, each a path ending in `.toml`; `en` when absent |
| `entities` | table | Each entity of your own, with the list of its parent ids |
| `detectors` | array of tables | Detectors added to the built-in set, in order |
| `adjudicator` | table | A local model that settles the fields the evidence leaves two-sided |

Every path in the file is relative to the folder holding it, so the same file works from any working folder. The allow file's globs still match the paths the report shows, relative to the working folder. `--allow` and `--threshold` override the file; `--format`, `--workers` and `--quiet` stay flags.

### Entities

`[entities]` declares each entity a detector of your own reports, as `Taxonomy().extend(entity, parents)` does. A parent is a built-in entity or group, or another entity declared in the file, in any order. A built-in entity is not declared again.

```toml
[entities]
loyalty_number = ["personal"]
gold_card = ["loyalty_number"]
```

A detector reporting an entity that no table holds is refused, naming the entity.

### Detectors

Each `[[detectors]]` table has `use`, and every other key is a keyword argument of the detector's constructor. A detector adds to the built-in set and never replaces one.

| `use` | Detector | Keys |
|---|---|---|
| `people` | `PersonNames` | none |
| `ner` | `NER` | `model`, a model folder; `batch_size`, a whole number from 1 |
| `presidio` | `Presidio` | `language`, a string |
| `kingfisher` | `Kingfisher` | none |
| `module:Class` | The class `Class` of the importable module `module` | any keyword argument of the class |

A `module:Class` is imported through the interpreter's import path and called with the keys as keyword arguments, so the module is installed or on `PYTHONPATH`. A value TOML cannot spell is out of reach: `None`, and Python objects such as the `analyzer` of `Presidio` and the `rules` of `Kingfisher`. A missing extra or an NER model that is not fetched is a problem listed with the rest, with the one-line fix the detector names. With `ner`, each worker holds the model, about 4 GB, and runs 4 threads, and the command's own process holds one more copy, so `--workers` defaults to a quarter of the usable CPUs instead of all of them; `--workers` names a count.

### Adjudicator

`[adjudicator]` has `use`, `llm` for the [local model](guide/extras.md#a-local-model-as-adjudicator) or a `module:Class` of an adjudicator of your own, and every other key is a keyword argument.

| Key of `llm` | Holds |
|---|---|
| `url` | string, the API's base on this machine |
| `model` | string, the name the model is served under |
| `limit` | whole number from 0, the most fields asked per run |
| `values` | whole number from 0, the values sent per field |
| `timeout` | number above 0, seconds |

TOML has no null, so `limit` cannot be unlimited; absent, the model's own default applies. With an adjudicator the summary line adds the fields it was asked and the ones it left unanswered.

## Validation

An invalid config fails with exit code `2` and lists every problem in one pass, one line each naming the file and the key:

```text
shtum: .shtum.toml: bogus: unknown key; expected some of ['adjudicator', 'allow', ...]
shtum: .shtum.toml: entities.loyalty_number: unknown parent 'nobody'
shtum: .shtum.toml: detectors[1].batch_size: must be a whole number from 1
shtum: .shtum.toml: detectors[2]: acme_shtum.loyalty:LoyaltyCards: LoyaltyCards.__init__() got an unexpected keyword argument 'prefx'
shtum: .shtum.toml: detectors[3].use: acme_shtum.gold:GoldCards reports 'gold_number', which no entity holds; declare it under [entities]
```

Problems come from two checks, and a scan or `Scanner.from_config` runs both and lists them together:

| Check | Finds | Runs code |
|---|---|---|
| What the file states | Unknown keys, values of the wrong type, unknown language codes, missing or malformed pack files, unknown entity parents and loops, an unknown `use`, unknown keys of a shipped detector | No |
| Building the scanner | A `module:Class` that does not import, a constructor refusing its keys, a missing extra or NER model with the command that fixes it, an object that is not a detector or adjudicator, two detectors sharing a name, each entity a detector reports that nothing declares | Yes: every module the config names is imported and called |

`shtum trust` runs the first check alone, since recording trust must not run the code it is about to trust; a scan of a discovered config runs the second only once the config is trusted.

## In Python

```python
from shtum import Scanner

scanner = Scanner.from_config(".shtum.toml")
```

`Scanner.from_config(path)` builds the scanner the file's `language`, `entities`, `detectors` and `adjudicator` describe. It checks no trust record, since the caller names the file, and applies neither `threshold` nor `allow`, which belong to the command. It raises `FileNotFoundError` for a missing file and one `ValueError` listing every problem of both checks under [Validation](#validation), a missing extra or model among them.
