# Architecture

Internal notes on how the code is organised: the packages, the rule that orders them, how a scan and a classification run through them, where the data files live and which script writes each. For using shtum, start at [what shtum is](index.md); for the stages a value and a field go through, named by what each does rather than by module, [from a value to a finding, from a field to a verdict](how-it-works/flow.md).

## Packages

Every package lives under `src/shtum/` and holds one subject. A module whose name starts with an underscore is internal: it is outside the public surface its package's `__all__` names, though other packages of `shtum`, the tests and the scripts may import it. Several packages hold one module per concern rather than one large file.

| Path | Holds |
|---|---|
| `types.py` | The results detectors produce and consumers read: `Finding`, `Field`, `Signal`, `Support`, `Leak`, `FieldVerdict` |
| `taxonomy/` | Entity ids and the groups each belongs to, from `entities.toml` and the rule corpus's own list |
| `classify/` | Fusion: one verdict per field from its signals and findings (`__init__.py`), the fitted `Weights`, the `Calibration` curves, and what a field's type permits |
| `detectors/` | The detector contracts and the detectors shtum ships: the built-in set (field names, formats, credentials, rules, randomness) and the opt-in person names, with the language packs, the rule corpus and the internal modules the detectors and the scanner import |
| `extras/` | Opt-in detectors and an adjudicator, never in the built-in set: NER, Presidio and Kingfisher, each behind the extra of its name, and the local model, which needs no extra |
| `scanner/` | `Scanner`: running detectors over values and resolving their spans into one set of findings per value, and the field path that ends in `fuse` |
| `readers/` | Files read as fields or as text, by their suffix |
| `frames.py` | Dataframe inputs through narwhals |
| `eval/` | The labelled-data formats and the scorers of precision, recall and F1 |
| `cli/` | The `shtum` command |

Beside the package: `scripts/` holds the dev scripts that fetch data, fit the weights and the calibration, measure and write the documents; `tests/` holds the suite, with `tests/eval/` the evaluation harness and its baseline; `docs/` and `site/` hold this documentation and the Astro site that publishes it.

## Layers

`[tool.importlinter]` in `pyproject.toml` declares one layers contract over `shtum`, highest first:

1. `cli`
2. `readers` and `scanner`
3. `classify`, `detectors`, `eval`, `extras` and `frames`
4. `taxonomy`
5. `types`

A layer may import only the layers below it. Packages named on one line are independent: `readers` and `scanner` never import each other, and `classify`, `detectors`, `eval`, `extras` and `frames` never import one another. The check reads every import, made inside a function or not, and `just lint` fails on one that goes up or sideways. A new package takes its place in the layers in the change that adds it.

## A scan

`Scanner` composes the detectors it is given and owns everything between them and a result. `Scanner.scan_values` and `Scanner.classify` call the same `_merged` step: the distinct texts of the call go to every value detector once, and each text's findings are resolved by `_resolved`.

- `scanner/_contract.py` holds what the scanner demands of a detector: distinct names, declared entities, well-formed findings and signals.
- `scanner/_keyed.py` reads names attached to values in a text as fields of that name and keeps the values that are plausible findings. It calls `fuse` on a one-value field and `scanner/_pairs.py` to find the pairs; `scanner/_plausible.py` decides whether a value could hold an entity.
- `scanner/_overlaps.py` drops a `secret` another finding explains and resolves overlaps one code point at a time.
- Encoded runs come from `detectors/_decoding.py`; `Scanner` decodes them and calls `_resolved` again at one more depth.
- Checksums and structures come from `detectors/_checks.py`, and the marks of reserved and published test values from `detectors/_special.py`.
- `scanner/_adjudication.py` holds how an adjudicator's pick is checked, the signals that halve each entity under a group pick and when the new verdict stands.

`Formats`, `Credentials` and `Rules` can also run their patterns, or the prechecks before them, over a polars or pyarrow column's distinct texts in the library's own engine: `detectors/_engines.py` holds the column wrapper, and `Scanner` builds it from the engine name that `frame_fields` or `scan_series` in `frames.py` gives it.

## Fusion

`classify/__init__.py` holds `fuse`, which turns signals and findings into one `FieldVerdict`, `disputed`, which names the candidates a verdict leaves undecided, and `evidence` and `evidence_kind`, which the fitting scripts and the documentation generator reuse. `classify/weights.py` holds `Weights`, and `classify/calibration.py` `Calibration`; each reads its shipped file through `resources.files` and falls back from entity to group to pooled. `classify/_kinds.py` reads `kinds.toml`. `fuse` takes the `Calibration` and the `Weights` as arguments, so a caller can fuse with curves or weights other than the shipped ones: the adjudicated curves are one such `Calibration`.

## Detectors

`detectors/__init__.py` holds the three contracts (`ValueDetector`, `FieldDetector`, `Adjudicator`) and exports the detectors shtum ships. Each detector is a module or a package of its own:

- `names/` is `FieldNames`, a field detector over a language pack.
- `formats/` is `Formats`, with one module per family of format: emails, phones, payments, networks, national ids, places.
- `credentials.py` and `randomness.py` are the other value detectors of the built-in set, and `people/` is `PersonNames`, a value detector outside it.
- `rules/` runs the vendored provider rules. The corpus under `rules/corpus/` is written by `scripts/convert_rules.py` and is never edited by hand. `_dialects.py` rewrites each rule's RE2 pattern for Python's `re` and for the polars and pyarrow engines, and `_filter_syntax.py`, `_filter_functions.py` and `_filters.py` parse and run the rules' filter programs.
- `packs/` reads and validates language packs: `_parse.py` parses a TOML file into the `Pack` of `_pack.py`, `_validation.py` refuses a malformed one naming the file and the key, `_words.py` splits names and values into words, and `_addresses.py` expands the address patterns.
- Internal modules beside them, with what imports each: `_tiers.py`, the shared scores (`Formats`, `Credentials`, `PersonNames` and `_checks.py`); `_engines.py`, the dataframe column (`Formats`, `Credentials`, `Rules` and the scanner); `_syntax.py`, what a pattern guarantees (`Formats` and `Rules`); `_tokenizer/`, token counts (`Randomness` and `Rules`); `_ssh.py`, SSH key type names (`Randomness` and `Formats`); `_runs.py`, fast runs of characters (`Randomness` and `_decoding.py`); `_identifiers.py`, national identity and tax numbers (`Formats`); and `_checks.py`, `_special.py` and `_decoding.py`, which the scanner alone imports.

An optional library is imported inside the function that needs it, so importing `shtum` loads only the standard library and `phonenumbers`. `NER`, `Presidio` and `Kingfisher` import theirs in their constructors, `frames.py` imports narwhals and `readers/_formats.py` imports pyarrow, ruamel.yaml and python-calamine where a frame or a file needs them; each raises `ImportError` naming the extra when the library is missing. `_tokenizer/` uses tiktoken when it is installed and its own ranks otherwise, and `LocalModel` uses only the standard library. `extras/ner/` holds the detector and, in `__main__.py`, the command that fetches the model.

## Data files

Data ships by location: the wheel packages `src/shtum` whole, so a data file beside the module that reads it needs no declaration.

| File | Read by |
|---|---|
| `classify/weights.toml`, `classify/calibration.toml`, `classify/kinds.toml` | `Weights`, `Calibration` and `_kinds` |
| `taxonomy/entities.toml`, `detectors/rules/corpus/entities.toml` | `Taxonomy`, which merges both |
| `detectors/packs/*.toml` | `packs/__init__.py`, one pack per language |
| `detectors/examples.toml`, `detectors/special_use.toml` | `_special.py` |
| `detectors/rules/corpus/rules.toml`, `detectors/rules/corpus/words.txt.gz` | `Rules` and its filter functions: the rules and the filters' word list; the folder also holds the corpus's licence and the converter's own inputs |
| `detectors/people/` | `PersonNames`: the Wikidata lists |
| `detectors/_tokenizer/` | Token counts: the `cl100k_base` ranks |
| `extras/ner.toml`, `extras/presidio.toml` | `extras/ner/_model.py`, the model's pins and labels, and `Presidio`, the type mapping |

On Python 3.11, `importlib.resources.files` accepts a package and refuses a module, so a loader that names `__name__` sits in the package's `__init__.py`, and a loader in any other module, such as `classify/weights.py`, names its package explicitly. The data files `scripts/` writes are the fitted and the vendored ones; `docs/ACCURACY.md`, `docs/SPEED.md` and the generated regions of the documentation pages are written there too.

## Reading files and the command

`readers/__init__.py` turns a path into `Document`s, one per file, archive member or notebook cell, and `readers/_formats.py` holds the reader of each file format, chosen by suffix. Archives are read by the same rules and are refused past their limits.

`cli/__init__.py` holds the `shtum` group and its `scan` command, built with rich-click. The rest of the package is one module per concern: which files a run reads (`_files.py`), how a path is shown and examined (`_paths.py`), one item of the report (`_item.py`), the allow file (`_allow.py`), masking (`_masking.py`), the report as a table (`_report.py`) and as SARIF (`_sarif.py`), the progress bar (`_progress.py`) and the scan of each file (`_scanning.py`). With more than one worker and more than one file, files are read in a process pool, forked where the platform has `fork` and spawned elsewhere, submitted biggest first and returned in input order; with one of either they are read in the command's own process; a worker returns items and writes nothing. While files are scanned, the parent draws only the progress bar on a terminal's stderr; once every file is scanned it writes the report, then the warnings and problems on stderr, and exits, so the output is the same for every worker count.

## Scripts

`scripts/` is development tooling and ships in no wheel. An entry script that imports a helper package from `scripts/` puts the repository root on `sys.path` before it, so it runs by path; `fit_weights.py` and `calibrate.py` put the root there only when run, to import the evaluation harness, and `fetch_names.py` and `fetch_tokenizer.py` import only the standard library.

| Entry script | Helper package | Writes |
|---|---|---|
| `fetch_dataset.py` | `datasets/` | The public evaluation datasets, converted into the cache outside the repository |
| `fetch_names.py` | | `detectors/people/` |
| `fetch_tokenizer.py` | | `detectors/_tokenizer/` |
| `convert_rules.py` | `rule_corpus/` | `detectors/rules/corpus/` |
| `fit_weights.py` | | `classify/weights.toml` |
| `calibrate.py` | | `classify/calibration.toml`, with the shipped weights |
| `adjudicate.py` | `recording/` | The recorded model answers, `tests/eval/adjudicated.tsv`, and the sweep of the dispute settings |
| `accuracy.py` | `accuracy_report/` | `docs/ACCURACY.md` and `tests/eval/baseline.json` |
| `compare.py` | `head_to_head/`, and `datasets/` for PIIMB's tasks | The head-to-head and PIIMB sections of `docs/ACCURACY.md` |
| `speed.py` | `head_to_head/`, for its pins | `docs/SPEED.md` |
| `pages.py` | `docs_pages/` | The generated regions of the numbers, entities and accuracy-reading pages |

The order matters where one script reads another's output. Calibration is fitted with the shipped weights, so weights fitted again mean calibration fitted again; the accuracy page reads the shipped calibration and is keyed by the content of `src/shtum`, so any change there makes it measure again; the numbers page reads the two fitted files, the hand-kept `kinds.toml` and the constants in the code, and fails `just lint` until `just pages` rewrites it.

## The documentation site

`site/` is an Astro and Starlight build over `docs/`: every Markdown file there is a page, its slug the lower-cased path and its title its frontmatter `title` or else its first heading. `site/astro.config.mjs` holds the sidebar. Only inline links are rewritten: a link to another page becomes its route and a link to any other repository path becomes a link to the file on GitHub; the link check fails on a route or fragment that does not exist and on a repository path that is missing from the checkout. Mermaid fences are drawn in the browser. A warning in the build fails `just site`.
