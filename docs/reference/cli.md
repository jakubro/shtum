# Command line

The `shtum` command reports the sensitive data in files, before they are shared or in CI. It never prints a value: each item shows where it is, the entity it holds, its score and, for a value, a masked excerpt.

```text
shtum [--version] [--debug] [-h | --help] COMMAND
shtum scan PATH... [--threshold SCORE] [--allow FILE] [--format text|sarif] [--config FILE | --no-config] [--workers N] [-q | --quiet]
shtum trust [FILE] [--revoke]
```

`shtum --help`, `shtum scan --help` and `shtum trust --help` print the same options with their exit codes and examples.

## Options

| Option | Default | Meaning |
|---|---|---|
| `PATH...` | required | A file or a folder; at least one |
| `--threshold SCORE` | `0.5`, or the config's `threshold` | The lowest score that counts, from 0 to 1 |
| `--allow FILE` | The config's `allow`, else `.shtum-allow` beside the config, or without a config the nearest above the paths scanned, or in the working folder with `--no-config`, when present | The allow file; its globs match paths relative to the working folder |
| `--format text\|sarif` | `text` | The report's format |
| `--config FILE` | the nearest `.shtum.toml` above the paths scanned, when trusted | Reads exactly this config, trusted or not; see [Config](#config) |
| `--no-config` | off | Ignores every config: the built-in detectors and the flags alone |
| `--workers N` | the CPUs usable; with `ner` in the config, a quarter of them or as many as the memory available holds, if fewer | How many files are read at once, at least 1 |
| `-q`, `--quiet` | off | Silences the progress on stderr; warnings and problems are still printed |
| `--debug` | off | Raises the traceback of an unexpected error instead of printing one line; given before the command: `shtum --debug scan ...` |
| `--version` | | Prints `shtum, version X` and exits |

A bad option or value prints the usage line and an error box naming the option and the value, and exits `2`. `--config` and `--no-config` together are a bad option.

## What it reads

Each file named, and every file under each folder named, recursively. Inside a git work tree git's ignore rules apply below a folder named, and a repository nested inside it is walked with its own; a folder named is read even when git ignores it, with only the `.gitignore` files inside it applying. Where git cannot list a folder, a warning says so and every file in it is read. Files named on the command line are read first, in the order given, and a file reached by more than one path is read once.

| File | Read as |
|---|---|
| CSV, TSV, Parquet, JSON, JSON Lines, YAML, TOML, `.env`, INI, `.properties`, SQL dumps, XLSX and XML | Fields, one verdict each: a column; a path of keys such as `users.email` or `db.password`, with every value of a repeated key included; a table column of an `INSERT ... VALUES` or `COPY ... FROM stdin` dump such as `customers.email`; a sheet column such as `People.email`; an element path |
| Notebooks (`.ipynb`) | Text: each cell's source and text outputs, located as `analysis.ipynb:cell-3:2:5`; images are skipped |
| Archives: `.zip`, `.tar`, `.tar.gz`, `.tgz` and `.gz` | Each member by the rules of its own type, located after the archive's name, as `exports.zip:people.csv:email` |
| Any other file that decodes as UTF-8 | Text: each finding with its line and column, counted in characters |
| A binary file, or one that is not UTF-8 | Skipped and counted in the summary |

Parquet needs the `parquet` extra, YAML the `yaml` extra and XLSX the `xlsx` extra. An XML file declaring an entity is refused rather than expanded. A member decompressing past 256 MiB, an archive past 1 GiB or 100,000 members, and archives nested more than three deep are refused rather than read.

A field's verdict is an item at the field. An entity some of a field's values hold that the verdict does not cover, such as one customer's social security number in a `notes` column, is an item of its own at the field, counted like a finding in text, its excerpt saying in how many distinct values. A column name or key that itself holds sensitive data is an item of its own, shown masked.

## The report

On a terminal the report is a Rich table, with the status coloured, followed by the summary line; piped, it is plain text, one item per line, in columns padded to their widest cell. The content is the same.

```text
LOCATION                  ENTITY         SCORE  EXCERPT          STATUS
exports/notes.txt:2:14    email_address  0.80   ana.…(20 chars)  reported
exports/notes.txt:2:38    phone_number   0.95   +44 …(16 chars)  counted
exports/people.csv:name   person_name    0.56   -                counted
exports/people.csv:email  email_address  1.00   -                reported
exports/people.csv:phone  phone_number   1.00   -                counted
3 counted, 0 accepted and 2 reported at or above 0.5; 2 files scanned, 0 skipped as binary
```

| Column | Holds |
|---|---|
| `LOCATION` | `path:line:column` for a finding in text; `path:field` for a field's verdict or leak |
| `ENTITY` | The entity id |
| `SCORE` | The finding's score, or the verdict's calibrated score |
| `EXCERPT` | For a finding in text, its first characters, at most four and at most a quarter of its length, then its length in characters and any encodings it was decoded from: `ghp_…(40 chars)`. For a field's leak, how many distinct values hold it: `in 3 values`. `-` for a verdict, which has no single value |
| `STATUS` | `counted`, `accepted` or `reported` |

| Status | Meaning |
|---|---|
| `counted` | An item at or above the threshold that neither the allow file accepts nor a standard reserves; it fails the run |
| `accepted` | An item an allow file entry matches, shown and never failing the run |
| `reported` | An item whose value a standard reserves or a vendor publishes for testing; never fails the run |

The summary line gives the number of `counted` and `accepted` items at or above the threshold, and of `reported` ones only when there are any, then how many files were scanned and how many were skipped as binary. With a config it adds the config and how it was read, as `config ../.shtum.toml (trusted)` or `(named)`, and with an adjudicator how many fields it was asked and how many it left unanswered, as `adjudicator llm asked 3 fields, 0 left unanswered`. Items under the threshold are not listed.

No value is ever printed. Every write to stdout and stderr is re-encoded with `backslashreplace`, so a character the stream's encoding cannot hold is escaped, never an error. On a terminal a progress bar on stderr counts the files scanned unless `-q` is given; piped, stderr holds warnings (`shtum: warning: ...`) and problems (`shtum: ...`) alone. Each is masked, so an error never prints a value.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Nothing counts |
| `1` | An item at or above the threshold counts: neither accepted nor reported |
| `2` | A usage error; a path named does not exist, a file cannot be read, or a path named gives no file to scan (a folder holding none, a folder that cannot be looked into, or files that are all binary); paths that reach different configs or, with no config, different allow files; a config that is not trusted, cannot be read or is invalid, or names a missing extra or model; an allow file named that cannot be read; or an error nothing foresaw |

Code `2` wins over `1` whatever the other files hold, and each such path is named on stderr with why. A missing path is not a usage error: the other paths are still scanned and reported. A folder found inside a folder named that cannot be looked into is passed over. An unforeseen error prints one `shtum: error:` line that never holds a value; `shtum --debug scan ...` raises its traceback instead.

## Config

A `.shtum.toml` adds the opt-in detectors, a local model as adjudicator, detectors and entities of your own, language packs, and a threshold and allow file. `shtum scan` uses the nearest one above the paths it scans, a folder searched from itself and a file from its folder, wherever the scan is started, and only while it is trusted; `--config FILE` reads exactly that file and `--no-config` reads none. Paths that reach different configs, or some a config and some none, are refused before any file is read, naming each config and the paths reaching it; a run reading several folders with configs of their own is one run per config, or one with `--config` or `--no-config`. Every key, and how a config is validated, is in [the config file](../CONFIG.md).

## Trust

`shtum trust [FILE]` checks what a config states, `FILE` (named `.shtum.toml`) or the nearest one in the working folder or above it, without running any of its code, records its resolved path and the SHA-256 of its bytes under `$XDG_STATE_HOME/shtum/` (`~/.local/state/shtum/` when that is unset), and prints what it runs. `shtum trust --revoke [FILE]` removes the record. A config found by the search that was never trusted, or whose bytes or path differ from its record, makes `shtum scan` refuse before reading any file and exit `2`, naming the `shtum trust` command for that file, `--config` and `--no-config`. A config named with `--config` needs no record. A module that does not import, a constructor refusing its keys, a missing extra or model and an undeclared entity are found only when a scan builds the scanner, listed with any other problem of the file in one pass; [the config file](../CONFIG.md#validation) lists both checks.

## Threshold

`--threshold` sets the lowest score that counts, 0.5 by default, or the config's `threshold`. A field's verdict scores 0.5 at least, so a lower threshold changes only what scores lower: a weaker leak in a field, a finding in a text file and one in a field name.

## Allow file

`.shtum-allow` beside the config, or without a config the nearest one above the paths scanned (in the working folder with `--no-config`), the config's `allow`, or the file `--allow` names, holds one entry per line; each later source replaces the one before. Paths that reach different `.shtum-allow` files, with no config read, are refused before any file is read unless `--allow` or `--no-config` is given. An absent `.shtum-allow` is skipped; a file the config's `allow` or `--allow` names that cannot be read ends the run with exit code `2` before any file is scanned.

| Entry | Accepts |
|---|---|
| `glob` | Every item in the files the glob matches |
| `glob:field` | Only the fields the second glob matches, in the files the first matches; a masked name matches in its masked form, such as `export.csv:ghp_*` |

Globs follow `fnmatch` rules, case-sensitively. They match the path as the report shows it, relative to the folder of the config read, the config's `allow` file included, or without a config to the folder of the `.shtum-allow` found; a file `--allow` names matches the path relative to the working folder. A line whose first non-blank character is `#` is a comment; a `#` anywhere else is part of the entry, since a repeated or unnamed column is named like `email#2` or `#5`. A byte order mark at the start of the file is ignored. An accepted item is shown as `accepted` and never fails the run.

## Special-use values

A value a standard reserves or a vendor publishes for testing is shown as `reported` and never counts, whatever the threshold:

- an address that is not globally routable: loopback, unspecified, private, link-local, documentation and the other special-purpose ranges;
- an email at `example.com`, `example.net` or `example.org`, or under `.example`, `.test`, `.invalid` or `.localhost`;
- a card number payment processors publish for testing;
- a key a vendor publishes as an example or marks as a test key;
- a token failing the check its own format defines: a GitHub or npm token whose checksum does not hold, a PyPI token that is no macaroon, a private key block whose body does not parse.

A field's item is reported when every value matching it is special-use, and counted when any is not. A public address such as `8.8.8.8` counts. An allow file entry that matches a reported item makes it `accepted`.

## Workers

`--workers` sets how many files are read at once, each in a process of its own. The report, its order and the exit code are the same for every count.

By default a run takes one worker per usable CPU. A config adding `ner` lowers that to one per four usable CPUs, and to no more than one per 4 GiB of the memory available, at least one: each worker holds the model, about 4 GB, and runs 4 threads, which `OMP_NUM_THREADS` overrides. On Linux the memory available is `MemAvailable` in `/proc/meminfo`, less where a cgroup v2 limit leaves less; elsewhere it is not read and the CPUs alone set the count. The command's own process holds no model while workers scan; `--workers 1` reads the files in the command's own process, which then holds it.

With a config, each worker is a new process that builds its own scanner from the config; without one, workers are forked from the command where the platform allows. [Measured speed](../SPEED.md) times a scan of two public repositories, one of source code and one of data files, beside gitleaks and Betterleaks, and at 1, 2, 4, 8, 16 and 32 workers.

## SARIF

`--format sarif` writes SARIF 2.1.0 to stdout for a CI to annotate:

- one result per item, its `ruleId` the entity;
- level `error` for an item that is not special-use, `note` for a special-use one, which names why in its message;
- a `suppressions` entry on an accepted item;
- columns counted in code points (`columnKind: unicodeCodePoints`);
- a field's item at line 1, with the field as a logical location of kind `member`;
- each file's URI percent-encoded from the bytes of its name;
- each detector a config added, and its adjudicator, under `tool.extensions` of the run, by name and class.

## The model download

`python -m shtum.extras.ner` is a command of its own, not part of `shtum`: it fetches the pinned files of the NER extra's default model once, checking each file's SHA-256, and `--to DIR` writes them elsewhere. [Installing and using the extras](../guide/extras.md) covers it.
