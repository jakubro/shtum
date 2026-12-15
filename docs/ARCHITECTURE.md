# Architecture

Internal notes on how the code is organised: the packages, the rule that orders them, how a scan and a classification run through them, the libraries it imports, which module reads each data file, what each script does and how the documentation site is built. For using shtum, start at [what shtum is](index.md); for the stages a value and a field go through, named by what each does rather than by module, [from a value to a finding, from a field to a verdict](how-it-works/flow.md).

The tables on this page are written from the code. A module, a data file or a script added, moved or removed changes them, and so does a changed first line of a module's docstring; `just pages` rewrites them and `just lint` fails until it has.

## Packages

Every module under `src/shtum/` is listed with the first line of its docstring; a package is its `__init__.py`. A module whose name starts with an underscore is internal: it is not a public import path, though a package may export names from it in its `__all__`. Other modules of `shtum`, the tests and the scripts may import an internal module, and the last column names the modules of `shtum` that do.

<!-- generated:modules -->
| Module | Holds | Imported by, when internal |
|---|---|---|
| `__init__.py` | shtum — find sensitive data in values, and classify named fields of structured data. |  |
| `_data.py` | The one way package code reads the data files shipped inside the package. | `classify/_kinds.py`, `classify/calibration.py`, `classify/weights.py`, `detectors/_special.py`, `detectors/_tokenizer/`, `detectors/packs/`, `detectors/people/`, `detectors/rules/`, `detectors/rules/_filter_functions.py`, `extras/kingfisher.py`, `extras/llm.py`, `extras/ner/_model.py`, `extras/presidio.py`, `taxonomy/` |
| `classify/` | One verdict per field, from its field detectors' signals and its distinct values' findings. |  |
| `classify/_kinds.py` | What a field's type permits: the kind its hint or values give it, and the entities it allows. | `classify/` |
| `classify/calibration.py` | Maps a candidate's fused score to the precision it measured, per entity and top-level group. |  |
| `classify/weights.py` | How much each kind of evidence counts toward a candidate, fitted per entity and group. |  |
| `cli/` | The `shtum` command: report the sensitive data in files, before they are shared or in CI. |  |
| `cli/_allow.py` | The allow file: which items a run accepts, and the folder its globs are relative to. | `cli/` |
| `cli/_counting.py` | An adjudicator that counts the fields put to it and the ones it left unanswered. | `cli/_scanning.py`, `cli/_setup.py` |
| `cli/_exit.py` | The exit codes of `shtum`: an item counts, nothing counts, the run failed. | `cli/`, `cli/_trust_command.py` |
| `cli/_files.py` | Which files a run reads: the paths named, the files under each folder, and why one gave none. | `cli/`, `cli/_allow.py`, `cli/_search.py`, `cli/_setup.py` |
| `cli/_item.py` | One item of the report: where a finding or a field verdict sits, what it is and how it stands. | `cli/_allow.py`, `cli/_report.py`, `cli/_sarif.py`, `cli/_scanning.py` |
| `cli/_masking.py` | Mask a value so a report never prints it: its excerpt, and the text a finding is cut from. | `cli/`, `cli/_scanning.py`, `cli/_trust_command.py` |
| `cli/_memory.py` | The memory a run can still use: what the host has available, bounded by any cgroup v2 limit. | `cli/` |
| `cli/_paths.py` | How a path is named and examined: its display form, its mode, whether it is a regular file. | `cli/`, `cli/_allow.py`, `cli/_files.py`, `cli/_report.py`, `cli/_scanning.py`, `cli/_search.py`, `cli/_setup.py`, `cli/_trust_command.py` |
| `cli/_progress.py` | The progress of a run on stderr: files scanned of all, drawn only on a terminal. | `cli/` |
| `cli/_report.py` | The text report: its table and summary line, plain text piped and a Rich table on a terminal. | `cli/`, `cli/_trust_command.py` |
| `cli/_sarif.py` | The SARIF report: one result per item, as SARIF 2.1.0 JSON. | `cli/` |
| `cli/_scanning.py` | Scan the files of a run, one process or several, into the items the report lists. | `cli/` |
| `cli/_search.py` | Find the nearest file of a name above the paths a run scans; refuse when they reach several. | `cli/_allow.py`, `cli/_setup.py`, `cli/_trust_command.py` |
| `cli/_setup.py` | What a run scans with: the config it reads, if any, and the scanner built from it. | `cli/`, `cli/_scanning.py` |
| `cli/_trust.py` | Whether a config is trusted: its fingerprint and the trust record kept under the state folder. | `cli/_setup.py`, `cli/_trust_command.py` |
| `cli/_trust_command.py` | The `shtum trust` command: record a config as trusted, or remove its record. | `cli/` |
| `detectors/` | The detector and adjudicator contracts a scanner takes, and the detectors needing no extra. |  |
| `detectors/_checks.py` | Offline checks a provider token's format defines: a checksum, or a structure that must parse. | `scanner/` |
| `detectors/_decoding.py` | Encoded runs in text — base64, percent-encoding and hex — and the text each decodes to. | `scanner/` |
| `detectors/_engines.py` | Distinct texts held in polars or pyarrow, asked which hold a pattern or a keyword. | `detectors/credentials.py`, `detectors/formats/`, `detectors/rules/`, `scanner/` |
| `detectors/_identifiers.py` | National identity and tax numbers: each one's grammar, and its issuer's check where it has one. | `detectors/formats/_national_ids.py`, `detectors/formats/_payments.py` |
| `detectors/_runs.py` | Runs of ASCII characters in text, found on a byte copy a scan skips through quickly. | `detectors/_decoding.py`, `detectors/randomness.py` |
| `detectors/_special.py` | Marks findings whose value a standard reserves or a vendor publishes for testing. | `scanner/` |
| `detectors/_ssh.py` | The type names SSH writes before a public key's or certificate's body, OpenSSH's own included. | `detectors/formats/_emails.py`, `detectors/randomness.py` |
| `detectors/_syntax.py` | What a pattern's syntax guarantees of every match: how it opens, what it holds, which lines. | `detectors/formats/_phones.py`, `detectors/formats/_places.py`, `detectors/rules/` |
| `detectors/_tiers.py` | Scores shared by several value detectors and the token checks, strongest evidence to weakest. | `detectors/_checks.py`, `detectors/credentials.py`, `detectors/formats/`, `detectors/formats/_emails.py`, `detectors/formats/_national_ids.py`, `detectors/formats/_networks.py`, `detectors/formats/_payments.py`, `detectors/formats/_phones.py`, `detectors/formats/_places.py`, `detectors/people/` |
| `detectors/_tokenizer/` | Token counts under cl100k_base, whose bytes per token tell random text from readable. | `detectors/randomness.py`, `detectors/rules/`, `detectors/rules/_filter_functions.py` |
| `detectors/credentials.py` | Self-describing credentials: private keys, JWTs, password hashes, URI passwords, auth headers. |  |
| `detectors/formats/` | Formats with a checksum or a grammar: email, phone, card, IBAN, IP, MAC, national ids, places. |  |
| `detectors/formats/_emails.py` | Email addresses: a local part, an at sign and a domain, found around each at sign. | `detectors/formats/` |
| `detectors/formats/_name.py` | The detector name every formats finding carries. | `detectors/formats/`, `detectors/formats/_emails.py`, `detectors/formats/_national_ids.py`, `detectors/formats/_networks.py`, `detectors/formats/_payments.py`, `detectors/formats/_phones.py`, `detectors/formats/_places.py` |
| `detectors/formats/_national_ids.py` | US Social Security numbers and the national identity and tax numbers of other countries. | `detectors/formats/` |
| `detectors/formats/_networks.py` | IP and MAC addresses: the shapes the standard library and a separator rule accept. | `detectors/formats/` |
| `detectors/formats/_payments.py` | Payment card numbers and IBANs, each proven by its checksum and its issuer's lengths. | `detectors/formats/` |
| `detectors/formats/_phones.py` | Phone numbers: international numbers a numbering plan reads, national ones by shape. | `detectors/formats/` |
| `detectors/formats/_places.py` | Street addresses and postcodes a language pack describes, and decimal coordinate pairs. | `detectors/formats/` |
| `detectors/formats/_text.py` | Text helpers the formats finders share: character-class gates, line spans, clean edges. | `detectors/formats/_emails.py`, `detectors/formats/_national_ids.py`, `detectors/formats/_networks.py`, `detectors/formats/_payments.py`, `detectors/formats/_phones.py`, `detectors/formats/_places.py` |
| `detectors/names/` | Signals from a field's name, its table, its siblings and its values, read from a language pack. |  |
| `detectors/packs/` | Language packs: what a language's field names, value words and street addresses say, as data. |  |
| `detectors/packs/_addresses.py` | A pack's `[addresses]` table: street formats and postcodes expanded from lists and patterns. | `detectors/packs/_parse.py` |
| `detectors/packs/_pack.py` | A language pack as parsed: its rules, value lists, ranges, folding and address formats. | `detectors/formats/_places.py`, `detectors/names/`, `detectors/packs/`, `detectors/packs/_addresses.py`, `detectors/packs/_parse.py` |
| `detectors/packs/_parse.py` | A pack file as TOML text: parsed into a `Pack`, or refused naming the file and the key. | `detectors/packs/` |
| `detectors/packs/_validation.py` | The checks a pack file's tables pass, each refusing with a message naming the file and key. | `detectors/packs/_addresses.py`, `detectors/packs/_parse.py` |
| `detectors/packs/_words.py` | The words of a field name and of a value, as a pack reads them. | `detectors/packs/_pack.py`, `detectors/packs/_parse.py` |
| `detectors/people/` | Person names in values, read from lists of the given and family names Wikidata records. |  |
| `detectors/randomness.py` | Random-looking strings, identifiers random by design aside. |  |
| `detectors/rules/` | Provider keys and tokens a secret-rule corpus finds, the vendored Betterleaks one by default. |  |
| `detectors/rules/_dialects.py` | RE2 patterns in the dialects that run them: Python's `re`, and the polars and pyarrow engines. | `detectors/rules/` |
| `detectors/rules/_filter_functions.py` | The functions a Betterleaks filter may call but its regex and confidence ones, as callables. | `detectors/rules/_filters.py` |
| `detectors/rules/_filter_syntax.py` | The syntax of a Betterleaks filter: its source split into tokens and read into a syntax tree. | `detectors/rules/_filters.py` |
| `detectors/rules/_filters.py` | Betterleaks' rule filters: a small expression language, parsed once and run on each match. | `detectors/rules/` |
| `eval/` | Measure detection on labelled data: the formats, the scorers and their reports. |  |
| `eval/labelled.py` | Labelled fields and strings, and the JSON Lines files that hold them. |  |
| `eval/scoring.py` | Precision, recall and F1 per entity, for field verdicts and for findings in strings. |  |
| `extras/` | Opt-in detectors and an adjudicator, never built in; those needing a library take an extra. |  |
| `extras/_jit_warning.py` | Hides torch's `torch.jit.script` deprecation warning while an extra first imports gliner. | `extras/ner/`, `extras/presidio.py` |
| `extras/kingfisher.py` | Kingfisher's secret rules as a value detector, behind the `kingfisher` extra. |  |
| `extras/llm.py` | A language model on this machine that settles fields whose evidence disagrees. |  |
| `extras/ner/` | Person names, street addresses and special categories in free text, found by a local model. |  |
| `extras/ner/__main__.py` | Fetch the default NER model's pinned files: `python -m shtum.extras.ner`. |  |
| `extras/ner/_model.py` | The default NER model: its pinned files and labels from `ner.toml`, and where it is kept. | `extras/ner/`, `extras/ner/__main__.py` |
| `extras/presidio.py` | Presidio's recognizers as a value detector, behind the `presidio` extra. |  |
| `frames.py` | Dataframe inputs through narwhals (the `frames` extra): series to findings, columns to fields. |  |
| `readers/` | Files read as fields or as text: what a file holds, by its name, for `classify` and `scan`. |  |
| `readers/_formats.py` | The readers of each file format: the fields a file's bytes hold, chosen by the file's name. | `readers/` |
| `scanner/` | Run detectors over values and fields: one set of findings per value, one verdict per field. |  |
| `scanner/_adjudication.py` | An adjudicator's answer put to a field: the pick it names, what it covers, how it is kept. | `scanner/` |
| `scanner/_assembly.py` | Assemble the detectors, taxonomy and adjudicator a scanner runs: built in, or from a config. | `cli/_setup.py`, `scanner/` |
| `scanner/_config.py` | Read a `.shtum.toml`: check every key, name each problem, hold its choices as plain data. | `cli/`, `cli/_allow.py`, `cli/_scanning.py`, `cli/_setup.py`, `cli/_trust_command.py`, `scanner/`, `scanner/_assembly.py` |
| `scanner/_contract.py` | What the scanner holds detectors to: distinct names, declared entities, well-formed results. | `cli/_sarif.py`, `cli/_setup.py`, `scanner/`, `scanner/_assembly.py` |
| `scanner/_keyed.py` | Values the text attaches to names, read as the fields they name and kept as findings. | `scanner/` |
| `scanner/_overlaps.py` | Findings overlapping in one text resolved: what another explains, then one finding per span. | `scanner/` |
| `scanner/_pairs.py` | Names attached to values anywhere in text: SQL inserts, quoted pairs, lines and inline pairs. | `scanner/_keyed.py` |
| `scanner/_plausible.py` | Whether a value could hold an entity: what is no value at all, and the entity's written shape. | `scanner/_keyed.py` |
| `taxonomy/` | Entity ids and the groups each belongs to: what a finding names, and what a consumer maps. |  |
| `types.py` | The results detectors produce and consumers read, and the field a caller asks about. |  |
<!-- /generated:modules -->

## Layers

`[tool.importlinter]` in `pyproject.toml` declares one layers contract over `shtum`, highest first:

<!-- generated:layers -->
1. `cli`
2. `readers` and `scanner`
3. `classify`, `detectors`, `eval`, `extras` and `frames`
4. `taxonomy`
5. `types` and `_data`
<!-- /generated:layers -->

A layer may import only the layers below it. Packages named on one line are independent: none of them imports another. The check reads every import, made inside a function or not, and `just lint` fails on one that goes up or sideways. A new package takes its place in the layers in the change that adds it, and `just pages` refuses a top-level module or package the contract leaves out.

## A scan

`Scanner` composes the detectors it is given and owns everything between them and a result. A call sends its distinct texts to every value detector once, and resolves each text's findings into one set:

- With field detectors, a name attached to a value in the text is read as a field of that name, and the value becomes a finding when it is plausible for the entity the name gives.
- The decoded text of a run of encoded text is scanned again, one depth deeper up to a limit. A finding inside it takes the span of the run it came from, or for percent-encoding the part encoding it, and is dropped where a plain finding of the same entity, or of an entity under it, overlaps that span. Decoded findings of one entity on one span become one: a finding that is not special-use wins, then the higher score.
- A `secret` finding that a finding of another entity overlaps is dropped. The findings the text holds itself, those not read out of encoded text, are merged where they overlap: each code point goes to the entity with the longest chain of groups above it in the taxonomy, then to the higher score.
- Each resolved finding is then checked against the offline checksum or structure a provider token's format defines, and marked when its value is one a standard reserves or a vendor publishes for testing.

`Scanner.classify` then fuses, for each field, the signals of the field detectors and the findings of its distinct values into one verdict. With an adjudicator, a field whose evidence points two ways is put to it, up to its per-call limit. A pick other than the verdict's entity fuses the field again, and the new verdict replaces the old one only when it names an entity and, where the pick covers other signals or findings of the field, that entity is a candidate or the old verdict's entity.

Given a dataframe or a series, `Scanner` may hold the distinct texts in a column of a dataframe library, and a value detector able to may run checks there in that library's engine, such as keyword gates and prechecks, to narrow the texts it then matches in Python; every other detector scans every text as usual.

## Fusion

`fuse` turns a field's signals and the findings of its distinct values into one `FieldVerdict`. Fitted weights and calibration curves are held for the entities and top-level groups with enough training data, and pooled; a candidate takes its entity's, else its group's, else the pooled ones, and below a curve's first knot the calibration also reads the next wider curve. `fuse` takes the `Calibration`, and optionally the `Weights`, as arguments, so a caller can fuse with curves or weights other than the shipped ones: the adjudicated curves are one such `Calibration`.

## Reading files, the config and the command

`readers.read` turns a path into `Document`s, one per file, archive member or notebook cell. A structured format's reader is picked by the file's suffix, or by its name for a `.env` file. Archives are read by the same rules and are refused past their limits.

`cli` holds the `shtum` group and its `scan` and `trust` commands, built with rich-click.

A config is settled before any file is read, in two stages. The first, `scanner._config.check`, reads what the file states and imports nothing: keys, types, language codes, pack files and entity parents. The second, `scanner._assembly.assemble`, builds every detector and the adjudicator the file names, importing each `module:Class`, and raises one `ValueError` holding the problems of both stages. `scan` finds the nearest `.shtum.toml` above the scanned paths through `cli._search`, refusing paths that reach different ones, and runs the second stage only once the file's resolved path and SHA-256 match the record `shtum trust` wrote under `$XDG_STATE_HOME/shtum/trusted/`, one JSON file per config named by the SHA-256 of its path; a config `--config` names skips the record. `trust` runs the first stage alone, so recording trust runs none of the code it trusts. `Scanner.from_config` runs both stages and reads no record.

The allow file is settled in the same step, by `cli._allow`: the file `--allow` names, else the config's `allow`, else `.shtum-allow` beside the config, else `.shtum-allow` in the working folder with `--no-config`, else the nearest `.shtum-allow` the scanned paths reach through `cli._search`, refused when they reach different ones. Its globs match an item's report path rewritten relative to the folder of the config or of the `.shtum-allow` found; a file `--allow` names, and `.shtum-allow` read with `--no-config`, match the report path as shown.

Without `--workers`, a run reads as many files at once as there are usable CPUs. A config adding `ner` lowers that to one worker per four CPUs and, where `cli._memory` can read it, to one per 4 GiB of the memory available: `MemAvailable` in `/proc/meminfo`, lowered to the headroom of the process's cgroup v2 and of each cgroup above it that sets `memory.max`. With more than one worker and more than one file, files are read in a process pool, forked where the platform has `fork` and no config is read, and spawned otherwise, each spawned worker building its own scanner from the config, submitted biggest first and returned in input order; with one of either they are read in the command's own process; a worker returns items and writes nothing. While files are scanned, the parent draws only the progress bar on a terminal's stderr; once every file is scanned it writes the report, then the warnings and problems on stderr, and exits, so the output is the same for every worker count.

## Libraries

Importing `shtum` loads only the standard library and `phonenumbers`: every other library is imported inside the function that needs it, or, for the command line, by `cli`, which `shtum` does not import.

<!-- generated:libraries -->
| Library | Imported at module level by | Imported inside a function by | Imported for type checking by |
|---|---|---|---|
| `click` | `cli/` |  |  |
| `gliner` |  | `extras/ner/` | `extras/ner/` |
| `kingfisher_sdk` |  | `extras/kingfisher.py` | `extras/kingfisher.py` |
| `narwhals` |  | `frames.py` | `scanner/` |
| `phonenumbers` | `detectors/formats/_phones.py` |  |  |
| `presidio_analyzer` |  | `extras/presidio.py` | `extras/presidio.py` |
| `pyarrow` |  | `readers/_formats.py` |  |
| `python_calamine` |  | `readers/_formats.py` |  |
| `rich` | `cli/_progress.py`, `cli/_report.py` |  |  |
| `rich_click` | `cli/`, `cli/_trust_command.py` |  |  |
| `ruamel` |  | `readers/_formats.py` |  |
| `tiktoken` |  | `detectors/_tokenizer/` |  |
| `tldextract` |  | `extras/presidio.py` |  |
<!-- /generated:libraries -->

## Data files

Data ships by location: the wheel packages `src/shtum` whole, so a data file beside the module that reads it needs no declaration. Package code reads its data through `shtum._data` alone, the one module that imports `importlib.resources`: `read_text(path, *fields)` and `read_bytes(path, *fields)` return a file's text or bytes, and `names(folder, *fields)` the names of the entries directly in a folder. A path is a string literal relative to the package, and each `{}` in it takes the next field. `_data` raises `ValueError` for an empty field, a field holding `/` or `\`, a field that is `.` or `..`, and a count of fields other than the count of `{}`, so a field names part of one entry and the table can name what a call reads.

The table lists the modules of `shtum` that read each file; the scripts and the tests read and write some of them by path. A module calling `names` on a folder is listed beside every file directly in it, and a module whose path holds `{}` beside every file the path can name. `just pages` refuses, naming the file and line:

- a call of `_data` other than `read_text`, `read_bytes` or `names` with a literal path and then one field for each `{}` in it, `_data` used any other way than that call, `_data` imported any other way than `from <package> import _data`, and anything else imported, defined, bound or taken as a parameter under the name `_data`
- a path that names no data file or folder, and a data file named in a string literal other than such a path
- `importlib` used for anything but `import_module`, and `pkgutil`, `pkg_resources`, `importlib_resources`, `importlib_metadata`, `inspect`, `zipimport`, `site`, `sysconfig`, `traceback`, `builtins`, `runpy`, `pyclbr`, `pydoc` and `modulefinder`
- a string literal naming one of those modules, `importlib`, `sys` or a module `_data`, as in `import_module("pkgutil")`
- `__file__`, `__path__`, `__spec__`, `__loader__`, `__cached__`, `__builtins__`, `__globals__`, `co_filename` and `_getframe`, the frame attributes `tb_frame`, `gi_frame`, `cr_frame`, `ag_frame`, `f_back`, `f_code`, `f_globals` and `f_locals`, and `findCaller`, as a name, an attribute or a string literal
- `sys` reached other than as `sys.<name>`, and `sys.path`, `sys.meta_path`, `sys.path_hooks`, `sys.path_importer_cache`, `sys.prefix`, `sys.base_prefix`, `sys.exec_prefix`, `sys.base_exec_prefix` and `sys._current_frames`, also when imported from `sys`
- `eval`, `exec`, `compile` and `__import__`
- a data file that no module reads and the table does not account for

The check reads syntax, so what a program builds as it runs stays open: a module or attribute named by a string built at runtime, as in `import_module(name)` or `getattr(module, "__fi" + "le__")`; a value found by a computed key or a scan in `globals()`, `vars()` or a module's `__dict__`; a library call outside the refused modules that reports where a module lives; and a data file named by a string built at runtime. The table names every module that reads through `_data`; the refusals close the direct ways around it, not every way.

<!-- generated:data-files -->
| File | Read by |
|---|---|
| `classify/calibration.toml` | `classify/calibration.py` |
| `classify/kinds.toml` | `classify/_kinds.py` |
| `classify/weights.toml` | `classify/weights.py` |
| `detectors/_tokenizer/LICENSE` | The licence of the data beside it; no module reads it |
| `detectors/_tokenizer/cl100k_base.bin.gz` | `detectors/_tokenizer/` |
| `detectors/_tokenizer/source.toml` | Where the data beside it came from, pinned; no module reads it |
| `detectors/examples.toml` | `detectors/_special.py` |
| `detectors/packs/cs.toml` | `detectors/packs/` |
| `detectors/packs/de.toml` | `detectors/packs/` |
| `detectors/packs/en.toml` | `detectors/packs/` |
| `detectors/packs/es.toml` | `detectors/packs/` |
| `detectors/packs/fr.toml` | `detectors/packs/` |
| `detectors/packs/it.toml` | `detectors/packs/` |
| `detectors/packs/nl.toml` | `detectors/packs/` |
| `detectors/packs/pl.toml` | `detectors/packs/` |
| `detectors/packs/pt.toml` | `detectors/packs/` |
| `detectors/packs/sk.toml` | `detectors/packs/` |
| `detectors/people/family.txt.gz` | `detectors/people/` |
| `detectors/people/given.tsv.gz` | `detectors/people/` |
| `detectors/people/source.toml` | Where the data beside it came from, pinned; no module reads it |
| `detectors/people/vetoes.toml` | `detectors/people/` |
| `detectors/rules/corpus/LICENSE` | The licence of the data beside it; no module reads it |
| `detectors/rules/corpus/entities.toml` | `taxonomy/` |
| `detectors/rules/corpus/overrides.toml` | `extras/kingfisher.py` |
| `detectors/rules/corpus/rules.toml` | `detectors/rules/`, `extras/kingfisher.py` |
| `detectors/rules/corpus/source.toml` | Where the data beside it came from, pinned; no module reads it |
| `detectors/rules/corpus/words.txt.gz` | `detectors/rules/_filter_functions.py` |
| `detectors/special_use.toml` | `detectors/_special.py` |
| `extras/ner.toml` | `extras/ner/_model.py` |
| `extras/presidio.toml` | `extras/presidio.py` |
| `py.typed` | The marker that the package ships type hints; no module reads it |
| `taxonomy/entities.toml` | `extras/llm.py`, `taxonomy/` |
<!-- /generated:data-files -->

## Scripts

`scripts/` is development tooling and ships in no wheel. An entry script that imports a helper package from `scripts/` puts the repository root on `sys.path` before it, so it runs by path.

<!-- generated:scripts -->
| Script | Does | Helper packages |
|---|---|---|
| `accuracy.py` | Write `docs/ACCURACY.md`: field verdicts on every hold-out set, and how scores track precision. | `accuracy_report/` |
| `adjudicate.py` | Record a local model's answers for the evaluation, and measure the rule that picks what to ask. | `progress/`, `recording/` |
| `calibrate.py` | Fit the verdict calibration on real labelled columns and write it into the package. | `progress/` |
| `compare.py` | Measure other tools, pinned, on the evaluation datasets and write them beside shtum in ACCURACY.md. | `datasets/`, `head_to_head/`, `progress/` |
| `convert_rules.py` | Convert the pinned Betterleaks rule file into the corpus the rule detector reads. | `rule_corpus/` |
| `fetch_dataset.py` | Fetch the public evaluation datasets into a cache outside the repository, verified and converted. | `datasets/` |
| `fetch_names.py` | Regenerate the person-name lists from Wikidata: given and family names that enough people carry. |  |
| `fetch_tokenizer.py` | Vendor the cl100k_base tokenizer ranks, checked against their pinned sha256 and repacked smaller. |  |
| `fit_weights.py` | Fit how much each kind of evidence counts toward each entity and write it into the package. | `progress/` |
| `pages.py` | Write the generated regions and charts of the documentation pages, or check them against the shipped files. | `docs_pages/`, `head_to_head/` |
| `speed.py` | Time `shtum scan` on pinned public repositories beside gitleaks and Betterleaks, and save every run. | `docs_pages/`, `head_to_head/` |
<!-- /generated:scripts -->

The order matters where one script reads another's output. Calibration is fitted on scores fused with the shipped weights, so fitting the weights again means fitting the calibration again. The accuracy measurement is keyed by the content of `src/shtum`, among other things, so any change there makes it measure again.

## The documentation site

`site/` is an Astro and Starlight build over `docs/`: every Markdown file there is a page, its slug the lower-cased path and its title its frontmatter `title` or else the first line that starts with `# `. `site/astro.config.mjs` holds the sidebar. Only inline links are rewritten: a link to another page becomes its route and a link to any other repository path becomes a link to the file on GitHub; the link check fails on a route or fragment that does not exist and on a repository path that is missing from the checkout. A chart is an SVG file beside its page, written by `just pages` and shown by the page as an image; the site replaces the image with the file's markup so the theme switch reaches the chart, and `just lint` fails on a chart that differs from what its data draws or that no page shows. A number the package's Python or TOML files write as a literal, past the exceptions the numbers page names, has a row in `scripts/docs_pages/fixed.toml` saying what it is and how it was set, which the numbers page shows; `just lint` fails on a number with no row and on a row whose number is gone. Mermaid fences are drawn in the browser. A warning in the build fails `just site`.
