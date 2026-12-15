# Scanning files in CI

`shtum scan` reads files and reports the sensitive data in them. Its exit code says whether anything counts, so a pipeline can fail on it, and its SARIF output feeds code-scanning annotations. The base install has no network access and needs no model. Every option is in the [command line reference](../reference/cli.md).

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Nothing counts |
| `1` | An item at or above the threshold counts |
| `2` | A usage error, a path that does not exist, a file that cannot be read, a path that gives no file to scan, paths that reach different configs or allow files, a config that is not trusted or is invalid, an allow file named that cannot be read, or an unforeseen error |

`2` wins over `1`. A job that must tell a leak from a broken run reads the code; one that fails on any non-zero code needs nothing more.

## A workflow job

```yaml
name: shtum

on: [push, pull_request]

jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: actions/setup-python@v7
        with:
          python-version: "3.13"
      - run: pip install shtum
      - run: shtum scan . --quiet
```

The step fails on exit `1`, with the report on stdout. No value is printed, so the log never holds one.

## Annotations

`--format sarif` writes SARIF 2.1.0 instead of the text report. GitHub's code scanning reads it:

```yaml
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

The scan step fails when an item counts, so the upload runs under `if: always()`. Each result's rule is the entity, an item at the field of a CSV or JSON file sits on line 1 of the file with the field as a logical location, an item the allow file accepts carries a suppression, and a reported item has level `note`.

## Only the files that changed

```bash
git diff --name-only --diff-filter=d origin/main... | xargs -r -d '\n' shtum scan
```

`--diff-filter=d` leaves out deleted files, since a path that does not exist exits `2`; `-r` skips the run when nothing changed. Each changed file is its own path, so in a repository with a `.shtum.toml` below its root, a change in that folder and one outside it reach different configs and the run exits `2`; run it once per config, or add `--config` or `--no-config`. With no config read, the same holds for `.shtum-allow` files: changes reaching different allow files, or one and none, exit `2` unless `--allow` or `--no-config` is given.

## The threshold

`--threshold` sets the lowest score that counts. A field's verdict scores 0.5 at least, so at the default 0.5 every verdict is at or above the threshold; a higher threshold drops the items scoring lower, and a lower one adds what scores lower: a weaker leak in a field, a finding in a text file, a finding in a field name.

```bash
shtum scan exports --threshold 0.9
```

## Accepting an item

An item that is not a leak, such as a fixture holding invented values or a documented example, is accepted in an allow file. The file is `.shtum-allow` beside the [config](#a-config) when one is read, else the nearest above the paths scanned, or the one the config's `allow` or `--allow` names, one entry per line:

```text
# invented values for the tests
tests/fixtures/*
exports/people.csv:email
docs/*.md
```

| Entry | Accepts |
|---|---|
| `tests/fixtures/*` | Every item in the files that match |
| `exports/people.csv:email` | The `email` field of that file, whatever it holds |

An accepted item is still shown, with the status `accepted`, and never fails the run. Entries match the path as the report shows it, relative to the folder of the config read, or without a config to the folder of the `.shtum-allow` found; a file `--allow` names matches relative to the working folder. A field that is itself sensitive, such as a column named after a token, is shown masked and is accepted in its masked form.

## A config

A `.shtum.toml` in the repository runs more than the built-in detectors in English: the opt-in detectors, languages, entities and detectors of your own, and a threshold and allow file kept with the repository. [The config file](../CONFIG.md) lists the keys.

A job passes the file with `--config`, which reads exactly that file and needs no record:

```bash
shtum scan . --config .shtum.toml --format sarif > shtum.sarif
```

Without `--config`, the nearest `.shtum.toml` above the paths scanned is read only after `shtum trust` recorded its path and bytes on that machine, so a job that did not run `shtum trust` and finds a config fails with exit code `2` unless it passes `--config` or `--no-config`.

## Reported values

A value a standard reserves or a vendor publishes for testing is `reported`, never `counted`: an address at `example.com`, a card number payment processors publish for testing, a loopback address, a token whose checksum does not hold. Nothing needs accepting for these. The [command line reference](../reference/cli.md#special-use-values) lists them all, and a finding's `special_use` names which applies.

## Speed

`--workers N` reads N files at once, each in a process of its own, and the report, its order and the exit code are the same for every N. The `speed` extra counts the tokens `Randomness` and the secret rules measure with tiktoken, and the counts are the same. [Measured speed](../SPEED.md) times a scan of two public repositories, one of source code and one of data files, at 1, 2, 4, 8, 16 and 32 workers.
