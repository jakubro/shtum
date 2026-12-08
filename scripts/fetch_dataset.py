"""Fetch the public evaluation datasets into a cache outside the repository, verified and converted.

Each dataset is pinned by sha256 - of its one file, or of the pins of the files it is made of - and
converted into the labelled-string and labelled-field formats `shtum.eval` reads, beside a
provenance file recording its source, its license and a fingerprint of this script, of the
converters in `scripts/datasets` and of the label files they read. The cache is `$SHTUM_DATA`, else
`$XDG_CACHE_HOME/shtum/datasets`, else `~/.cache/shtum/datasets`. A dataset already converted from
its pins by this exact code is left alone; any edit to the script, a converter, pins and label maps
included, converts it again.

Usage: python scripts/fetch_dataset.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from shtum.eval import write_fields, write_strings


# Run by path, sys.path[0] is scripts/, so scripts.datasets needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.datasets import creddata, nemotron, opendata, piimb, schemapile, sotab, tab, trl, uci
from scripts.datasets.files import download_file, file_sha256, remove_path
from scripts.datasets.labels import LABEL_FILES
from scripts.datasets.records import Outputs


@dataclass(frozen=True)
class Dataset:
    """A public labelled dataset: its location, pinned checksum, license and conversion.

    `download`, when given, fetches a dataset made of several files into the source directory and
    returns the digest of their pins; otherwise `url` is one file whose sha256 is `sha256`.
    """

    url: str
    sha256: str
    license: str
    license_url: str
    attribution: str
    convert: Callable[[Path], tuple[Outputs, dict[str, object]]]
    download: Callable[[Path], str] | None = None


def cache_root() -> Path:
    """The directory datasets are cached under, outside any repository."""

    if explicit := os.environ.get("SHTUM_DATA"):
        return Path(explicit)

    base = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"

    return Path(base) / "shtum" / "datasets"


def output_path(name: str, output: str) -> Path:
    """Where output `output` (`strings`, `fields`, `fields-train`, ...) of dataset `name` lives."""

    return cache_root() / name / f"{output}.jsonl"


def strings_path(name: str) -> Path:
    """Where the converted labelled strings of dataset `name` live."""

    return output_path(name, "strings")


def converter_sources() -> list[Path]:
    """The files a conversion is made from: this script, its converters and the label files."""

    converters = sorted((Path(__file__).parent / "datasets").glob("*.py"))

    return [Path(__file__), *converters, *LABEL_FILES]


def converter_fingerprint() -> str:
    """The sha256 of the converter's sources, recorded with every conversion."""

    digest = hashlib.sha256()

    for source in converter_sources():
        digest.update(source.read_bytes())

    return digest.hexdigest()


def cached_strings(name: str) -> Path:
    """The converted strings of dataset `name`, provided this script made them from the pins.

    Raises `FileNotFoundError`, naming the recipe that fetches them, when they are missing or stale.
    """

    return cached(name, "strings")


def cached(name: str, output: str) -> Path:
    """The converted output `output` of dataset `name`, provided this script made it from the pins.

    Raises `FileNotFoundError`, naming the recipe that fetches it, when it is missing or stale.
    """

    if not _is_current(name, DATASETS[name]) or not output_path(name, output).is_file():
        message = (
            f"public dataset {name!r} at {cache_root() / name} is missing, or was converted from "
            "another pin or by another version of the fetch script; run `just fetch-data`"
        )

        raise FileNotFoundError(message)

    return output_path(name, output)


def cached_lines(name: str) -> list[dict[str, Any]]:
    """The converted labelled lines of dataset `name`, provided this script made them from the pins.

    Raises `FileNotFoundError`, naming the recipe that fetches them, when they are missing or stale.
    """

    text = cached(name, "lines").read_text(encoding="utf-8")

    return [json.loads(line) for line in text.split("\n") if line]


def fetch(name: str, dataset: Dataset) -> Path:
    """Download, verify and convert one dataset, unless this script already converted the pins."""

    directory = cache_root() / name
    provenance_path = directory / "provenance.json"

    if _is_current(name, dataset):
        print(f"{name}: cached at {directory}")

        return directory

    directory.mkdir(parents=True, exist_ok=True)
    source = directory / "source"

    if dataset.download is not None:
        print(f"{name}: downloading from {dataset.url}")
        digest = dataset.download(source)
    elif source.is_file() and file_sha256(source) == dataset.sha256:
        digest = dataset.sha256
    else:
        print(f"{name}: downloading {dataset.url}")
        digest = download_file(dataset.url, source)

    if digest != dataset.sha256:
        remove_path(source)
        message = (
            f"{name}: sha256 {digest} does not match the pinned {dataset.sha256}; nothing kept"
        )

        raise SystemExit(message)

    provenance_path.unlink(missing_ok=True)
    outputs, conversion = dataset.convert(source)

    for output, items in outputs.items():
        if output == "lines":
            _write_lines(items, output_path(name, output))
        else:
            writer = write_strings if output == "strings" else write_fields
            writer(items, output_path(name, output))

    provenance = {
        "dataset": name,
        "url": dataset.url,
        "sha256": dataset.sha256,
        "license": dataset.license,
        "license_url": dataset.license_url,
        "attribution": dataset.attribution,
        "converted_by": converter_fingerprint(),
        "outputs": {output: len(items) for output, items in sorted(outputs.items())},
        **conversion,
    }
    partial = provenance_path.with_suffix(".partial")
    partial.write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    partial.replace(provenance_path)
    print(f"{name}: {provenance['outputs']} at {directory} ({dataset.license})")

    return directory


def _is_current(name: str, dataset: Dataset) -> bool:
    provenance_path = cache_root() / name / "provenance.json"

    if not provenance_path.is_file():
        return False

    try:
        provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
    except ValueError:
        return False

    return (
        isinstance(provenance, dict)
        and provenance.get("sha256") == dataset.sha256
        and provenance.get("converted_by") == converter_fingerprint()
        and all(
            output_path(name, output).is_file() for output in provenance.get("outputs", ["strings"])
        )
    )


def _write_lines(items: Iterable[dict[str, Any]], path: Path) -> None:
    partial = path.with_suffix(".partial")
    partial.write_text(
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in items),
        encoding="utf-8",
    )
    partial.replace(path)


DATASETS = {
    "nemotron-pii": Dataset(
        url=(
            "https://huggingface.co/datasets/nvidia/Nemotron-PII/resolve/"
            "b70ffaf5ff39e079776134c5bf4381f00a9fd1ed/data/test-00000-of-00001.parquet"
        ),
        sha256="1a4b0512ecb5370f0992d29d0f9c07351e6de13f0d7ea33bb18cecb984780247",
        license="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        attribution="Nemotron-PII by NVIDIA Corporation, https://huggingface.co/datasets/nvidia/Nemotron-PII",
        convert=nemotron.convert,
    ),
    "sotab": Dataset(
        url=sotab.URL,
        sha256=sotab.DIGEST,
        license="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        attribution="SOTAB V2 for SemTab 2023 by Web Data Commons, https://doi.org/10.5281/zenodo.8422037",
        convert=sotab.convert,
        download=sotab.download,
    ),
    "sotab-markup": Dataset(
        url=sotab.URL,
        sha256=sotab.DIGEST,
        license="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        attribution="SOTAB V2 for SemTab 2023 by Web Data Commons, https://doi.org/10.5281/zenodo.8422037",
        convert=sotab.convert_markup,
        download=sotab.download_markup,
    ),
    "sotab-languages": Dataset(
        url=sotab.URL,
        sha256=sotab.DIGEST,
        license="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        attribution="SOTAB V2 for SemTab 2023 by Web Data Commons, https://doi.org/10.5281/zenodo.8422037",
        convert=sotab.convert_languages,
        download=sotab.download_languages,
    ),
    "opendata-languages": Dataset(
        url="https://dane.gov.pl/ and https://data.overheid.nl/",
        sha256=opendata.digest(),
        license="CC0-1.0 or CC-BY-4.0 per resource, named in tests/eval/opendata-languages.tsv",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        attribution="Open government data of Poland (dane.gov.pl) and the Netherlands (data.overheid.nl, onderwijsdata.duo.nl), each resource credited at its url in tests/eval/opendata-languages.tsv",
        convert=opendata.convert,
        download=opendata.download,
    ),
    "uci": Dataset(
        url="https://archive.ics.uci.edu/",
        sha256=uci.digest(),
        license="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        attribution="UCI Machine Learning Repository datasets, each credited at https://archive.ics.uci.edu/dataset/<id>",
        convert=uci.convert,
        download=uci.download,
    ),
    "schemapile": Dataset(
        url="https://zenodo.org/api/records/12682521/files/schemapile-perm.json.gz/content",
        sha256="4c48ff18b5d4a87c785e32cdff1452c01da85b15216f4581a524e88bfdefecc6",
        license="CC-BY-4.0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        attribution="SchemaPile-Perm by Doering et al., https://doi.org/10.5281/zenodo.12682521",
        convert=schemapile.convert,
    ),
    "trl-gittables": Dataset(
        url=(
            "https://raw.githubusercontent.com/trl-lab/sensitive-data-detection/"
            "d217d88fa0697b986056e8da9e4a8cf427a5fddd/data/gittables_annotated.json"
        ),
        sha256="17272fcb5660411b1013abd60c722d9c76f7b3d500a0b76c9fe4143eb1d24a65",
        license="MIT",
        license_url="https://github.com/trl-lab/sensitive-data-detection/blob/d217d88fa0697b986056e8da9e4a8cf427a5fddd/LICENSE",
        attribution="Annotated GitTables by TRL Lab, https://github.com/trl-lab/sensitive-data-detection",
        convert=trl.convert,
    ),
    "tab": Dataset(
        url=(
            "https://raw.githubusercontent.com/NorskRegnesentral/text-anonymization-benchmark/"
            "558e09e26d6b36f5f78440074e6a233946d98bd9/echr_test.json"
        ),
        sha256="cd0f0f15f84a8739654c7cf30c6be8ce27b051ef73974d39d792a0cb8c846379",
        license="MIT",
        license_url="https://github.com/NorskRegnesentral/text-anonymization-benchmark/blob/558e09e26d6b36f5f78440074e6a233946d98bd9/LICENSE.txt",
        attribution="Text Anonymization Benchmark (TAB) by Pilan et al., https://github.com/NorskRegnesentral/text-anonymization-benchmark",
        convert=tab.convert,
    ),
    "piimb": Dataset(
        url=piimb.URL,
        sha256=piimb.DIGEST,
        license="CC-BY-NC-4.0",
        license_url="https://creativecommons.org/licenses/by-nc/4.0/",
        attribution=(
            "PIIMB (PII Masking Benchmark) by camillevanhoffelen, https://huggingface.co/datasets/piimb/pii-masking-benchmark, "
            "built from Ai4Privacy OpenPII 1M (CC-BY-4.0), NVIDIA Nemotron-PII (CC-BY-4.0), Gretel PII Masking EN v1 (Apache-2.0), "
            "Privy (MIT) and MAPA EUR-LEX PII (CC-BY-4.0); fetched to be measured on and never redistributed"
        ),
        convert=piimb.convert,
    ),
    "creddata": Dataset(
        url=f"https://github.com/Samsung/CredData/tree/{creddata.COMMIT}",
        sha256="28e7a58d9b92f809073e6c97de93c5799c3149b56e48e9e00bf1991fee7afeea",
        license="Apache-2.0 (labels); each file under its own repository's licence",
        license_url=f"https://github.com/Samsung/CredData/blob/{creddata.COMMIT}/LICENSE",
        attribution="CredData by Samsung, https://github.com/Samsung/CredData",
        convert=creddata.convert,
        download=creddata.download,
    ),
}


if __name__ == "__main__":
    for dataset_name, spec in DATASETS.items():
        fetch(dataset_name, spec)

    sys.exit(0)
