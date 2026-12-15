# What each extra adds

The base install runs the whole path in [from a value to a finding, from a field to a verdict](flow.md) with pure Python and no network. An extra joins one stage of that path, or adds one more detector to it. This page lists, for each extra, the stage it joins, the packages it installs, any model it needs and the licences of both. Licences are the ones each package declares; the licences of what shtum ships inside itself are in [`NOTICE`](../../NOTICE).

| Extra | Stage it joins | Installs | Model or data | Licence |
|---|---|---|---|---|
| none (the base install) | Everything | `phonenumbers`, `rich-click`, with `click`, `rich`, `markdown-it-py`, `mdurl` and `Pygments`, and `colorama` on Windows | The Betterleaks rule corpus, the Presidio patterns it ports, Wikidata name lists, the `cl100k_base` ranks | `phonenumbers` Apache-2.0, `rich-click` MIT, `click` BSD-3-Clause, `rich` MIT, `markdown-it-py` MIT, `mdurl` MIT, `Pygments` BSD-2-Clause, `colorama` BSD-3-Clause; shipped data in `NOTICE` |
| `frames` | Inputs and outputs of both paths | `narwhals` | None | MIT |
| `parquet` | Reading files | `pyarrow`, `narwhals` | None | Apache-2.0, MIT |
| `yaml` | Reading files | `ruamel.yaml` | None | MIT |
| `xlsx` | Reading files | `python-calamine` | None | MIT |
| `speed` | Token counts in the value path | `tiktoken` | None | MIT |
| `ner` | Value detectors | `gliner`, which brings `torch`, `transformers` and others | `nvidia/gliner-PII`, fetched once by a command | `gliner` Apache-2.0; the model, the NVIDIA Open Model License |
| `presidio` | Value detectors | `presidio-analyzer`, which brings `spacy` and others, and `tldextract` | None | MIT, BSD-3-Clause |
| `kingfisher` | Value detectors | `kingfisher-secret-scanner` | None | Apache-2.0 |
| `all` | Every stage above | The packages of every extra above | `nvidia/gliner-PII`, fetched once by a command, as for `ner` | Those of the extras above |
| none (`LocalModel`) | Adjudication | Nothing | A model the caller serves on the same machine | The model's own |

## frames

`frames` lets the value path take a pandas, polars or pyarrow series and returns its findings as a frame of the same library, and lets the field path take a dataframe, one field per column. Of the libraries narwhals reads, polars and pyarrow hold their columns in an engine that can answer which distinct texts a pattern or a keyword matches. `Formats`, `Credentials` and `Rules` use it as a precheck, so a text that cannot match is never read by the detector in Python. Findings are the same either way. The extra installs narwhals alone; the dataframe library is whichever one holds the data.

## parquet, yaml and xlsx

Each adds a reader for one file format to `shtum scan` and `shtum.readers.read`: Parquet through pyarrow, YAML through ruamel.yaml and XLSX workbooks through python-calamine. Each reader turns a file into fields or text; everything after that is the same two paths. Without the extra, the format raises `ImportError` naming it.

## speed

`Randomness` and the secret rules count how many tokens a candidate takes under `cl100k_base`: random text takes more tokens per byte than readable text. The base install carries the `cl100k_base` ranks and counts in Python. With `tiktoken` installed the same counts come from its encoder instead. The extra changes which code counts the tokens, never what a scan finds; [measured speed](../SPEED.md) times a scan with it and without it.

## ner

`NER` is a value detector that reads free text with a local model. It finds person names, street addresses and the special categories of personal data (health, religion, political opinion, sexual orientation, ethnicity and biometric data), and a finding scores the model's confidence. It joins a scanner's built-in set with `Scanner([*Scanner().detectors, NER()])`, or `shtum scan` through `use = "ner"` in a [config file](../CONFIG.md#detectors), and its findings go through the same overlap resolution as every other detector's.

| | |
|---|---|
| Library | `gliner`, which depends on `torch`, `transformers`, `huggingface_hub`, `safetensors`, `sentencepiece` and `numpy` |
| Model | [nvidia/gliner-PII](https://huggingface.co/nvidia/gliner-PII), at a pinned revision, its files fetched by `python -m shtum.extras.ner` and checked against their SHA-256 |
| Size | The weights file is about 1.8 GB |
| Licence | NVIDIA Open Model License; the library is Apache-2.0 |
| Where it lives | `shtum/models/gliner-pii` under `$XDG_CACHE_HOME`, or `~/.cache` when it is unset |
| Network | shtum never downloads the model on its own. The command is the only thing that does |
| Training data | The model's card names Nemotron-PII as its training dataset |

The last row bears on [reading the accuracy page](accuracy.md): shtum's `nemotron-pii` figures for this extra are measured on data from its model's training distribution. To take the CPU build of PyTorch rather than the CUDA one, `pip install "shtum[ner]" --extra-index-url https://download.pytorch.org/whl/cpu` installs it, and `shtum[all]` takes the same flag.

## presidio

`Presidio` is a value detector that runs Presidio's predefined recognizers and maps each Presidio type onto the taxonomy. It needs no NLP model: with no analyzer given it runs the recognizers for the language alone, and checks email domains against the public-suffix list that `tldextract` ships, so nothing is downloaded or fetched. Dates, URLs, places and organisation identifiers are dropped, and a type with no mapping is reported as `personal` and listed in `Presidio.unmapped`. The extra installs `presidio-analyzer`, which depends on `spacy`, `pydantic`, `numpy` and `tldextract` among others.

## kingfisher

`Kingfisher` is a value detector that runs Kingfisher's secret rules. It never checks a secret with its provider. A rule Kingfisher takes from Betterleaks reports the entity shtum's own rule corpus gives it; any other reports `credential`. The extra installs `kingfisher-secret-scanner`.

## LocalModel

`LocalModel` needs no extra. It is an adjudicator, which the field path asks when a field's name and values name unrelated entities. It asks a model served on the same machine over the OpenAI-compatible chat completions API, constrained to answer with one candidate or `none`. It refuses a URL whose host is not local and uses no proxy. The model is the caller's: llama.cpp's server, Ollama or anything that speaks that API. The calibration of verdicts an adjudicator changed was fitted on the recorded answers of one model, Qwen3-4B Instruct, and the accuracy page measures another, Qwen3-14B, on the same curves.
