# Installing and using the extras

The base install depends on `phonenumbers` and `rich-click` and never touches the network. Everything heavier is an extra, installed by name:

```bash
pip install "shtum[frames,parquet]"
```

`shtum[all]` installs every extra in the table below and none of the development tools.

| Extra | Adds | Uses |
|---|---|---|
| `frames` | pandas, polars and pyarrow inputs and outputs, through narwhals | [Series](text-and-values.md#series) and [dataframes](fields.md#dataframes) |
| `parquet` | Parquet files in `shtum scan` and `shtum.readers`, through pyarrow and narwhals | [`shtum scan`](../reference/cli.md#what-it-reads) |
| `yaml` | YAML files, through ruamel.yaml | `shtum scan`, `shtum.readers` |
| `xlsx` | XLSX workbooks, through python-calamine | `shtum scan`, `shtum.readers` |
| `speed` | tiktoken counts the tokens `Randomness` and the secret rules measure | `shtum scan` and `Scanner` alike |
| `ner` | The `NER` detector, through gliner | [NER](#ner) |
| `presidio` | The `Presidio` adapter | [Presidio](#presidio) |
| `kingfisher` | The `Kingfisher` adapter | [Kingfisher](#kingfisher) |
| `all` | Every extra above, the `ner` extra's dependencies included | Everything in this table |

Without an extra, a feature that needs it raises `ImportError` naming the extra. [What each extra adds](../how-it-works/extras.md) lists the dependencies, the model and the licence each brings.

## File formats and speed

`parquet`, `yaml` and `xlsx` add file formats to `shtum scan` and `shtum.readers.read`: without them, a Parquet, YAML or XLSX file raises `ImportError` naming the extra. `speed` changes which code counts the tokens, never what is found: tiktoken's encoder gives the same counts as shtum's own counter. Nothing else changes.

## Dataframes

`frames` is what lets `Scanner.scan_values` take a series and `Scanner.classify` a dataframe, of any library narwhals reads. Without it, such an input raises `ImportError` naming the extra. See [classifying fields and dataframes](fields.md#dataframes).

## NER

The `ner` extra adds a detector that runs a model on this machine to find person names, street addresses and the special categories of personal data (health, religion, political opinion, sexual orientation, ethnicity and biometric data) in free text. The model, [nvidia/gliner-PII](https://huggingface.co/nvidia/gliner-PII), is released under the NVIDIA Open Model License. shtum never downloads it on its own; one command fetches its pinned files once, checking each file's SHA-256:

```bash
python -m shtum.extras.ner
```

The files go to `shtum/models/gliner-pii` under `$XDG_CACHE_HOME`, or `~/.cache` when it is unset; `--to DIR` writes them elsewhere, and `NER("DIR")` reads the model there. To take the CPU build of PyTorch rather than the CUDA one:

```bash
pip install "shtum[ner]" --extra-index-url https://download.pytorch.org/whl/cpu
```

`shtum[all]` takes the same flag.

`NER` is opt-in. It joins the built-in set:

```python
from shtum import Scanner
from shtum.extras.ner import NER

scanner = Scanner([*Scanner().detectors, NER()])

text = "Tomas Novak lives at 12 Elm Street and was treated for diabetes last spring."

for finding in scanner.scan(text):
    print(
        finding.entity,
        round(finding.score, 2),
        finding.detector,
        repr(text[finding.start : finding.end]),
    )
```

```text
person_name 1.0 ner 'Tomas Novak'
postal_address 1.0 ner '12 Elm Street'
health 1.0 ner 'diabetes'
```

Only a value holding two words of letters in a row reaches the model, so a single word never does. A finding scores the model's confidence, at least 0.5. The default install finds the address by its format and neither the name nor the diagnosis.

## Presidio

The `presidio` extra adds a detector that runs Presidio's predefined recognizers and maps what they find onto the taxonomy. It needs no NLP model and fetches nothing: email domains are checked against the public-suffix list `tldextract` ships.

```python
from shtum.extras.presidio import Presidio

scanner = Scanner([*Scanner().detectors, Presidio()])
```

A finding names its Presidio type in `detector`, as `presidio:IBAN_CODE`. Types the mapping does not know are reported as `personal` and listed in `Presidio.unmapped`. `Presidio(analyzer=...)` runs an `AnalyzerEngine` the caller built instead.

## Kingfisher

The `kingfisher` extra adds a detector that runs Kingfisher's secret rules and never checks a secret with its provider.

```python
from shtum.extras.kingfisher import Kingfisher

scanner = Scanner([*Scanner().detectors, Kingfisher()])
```

A finding names its rule in `detector`, as `kingfisher:<rule id>`, and spans the secret.

## Using an extra from the command

`shtum scan` runs the built-in set. An extra's detector, and the adjudicator below, join a scan through a [config file](../CONFIG.md):

```toml
[[detectors]]
use = "ner"

[[detectors]]
use = "presidio"

[adjudicator]
use = "llm"
url = "http://127.0.0.1:8080/v1"
model = "qwen3-4b"
```

With `ner`, each worker holds the model, about 4 GB, so `--workers` defaults to fewer workers than without it; [Workers](../reference/cli.md#workers) gives the count. `shtum trust` records the file, or `--config .shtum.toml` reads it as named. A missing extra, or an NER model that was not fetched, ends the run with exit code `2` and the one-line fix the detector names.

## A local model as adjudicator

`LocalModel` needs no extra. It settles a field whose evidence points two ways: its name, with a signal of at least 0.4, and its values, with evidence of at least 0.3, naming unrelated entities, or its top candidate and the next unrelated one scoring within 0.1 of each other, the lower at least 0.3. It asks a model served on this machine over the OpenAI-compatible chat completions API, such as llama.cpp's server or Ollama:

```python
from shtum import Scanner
from shtum.extras.llm import LocalModel

scanner = Scanner(adjudicator=LocalModel("http://127.0.0.1:8080/v1", "qwen3-4b"))
```

The URL's host must be this machine's, so nothing leaves it. The model is shown the field's name, its parent path, its siblings' names, its type hint, its description and, by default, up to ten of its distinct values, each cut to 80 characters, with the candidates and their descriptions, and must answer with one of them or `none`. By default at most 50 fields are asked about per `classify` call. The adjudicator's answer joins the verdict's support as `<name>:<pick>`.

If the model cannot be reached the remaining verdicts are the deterministic ones, and one `RuntimeWarning` names the cause. [Measured accuracy](../ACCURACY.md) publishes the verdicts with and without a model, and [the numbers page](../how-it-works/numbers.md) explains how a pick changes a verdict.
