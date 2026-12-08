"""Fetch the default NER model's pinned files: `python -m shtum.extras.ner`."""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from collections.abc import Sequence
from pathlib import Path

from ._model import COMMAND, FILES, MODEL, default_directory


_URL = "https://huggingface.co/{repository}/resolve/{revision}/{path}"
_CHUNK = 1 << 20


def _fetch(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)

    for spec in FILES:
        path, size, digest = str(spec["path"]), int(str(spec["size"])), str(spec["sha256"])
        target = directory / path

        if target.is_file() and target.stat().st_size == size and _sha256(target) == digest:
            continue

        partial = target.with_name(f".{target.name}.partial")
        url = _URL.format(repository=MODEL["repository"], revision=MODEL["revision"], path=path)

        with urllib.request.urlopen(url) as response, partial.open("wb") as handle:
            while chunk := response.read(_CHUNK):
                handle.write(chunk)

        if partial.stat().st_size != size or _sha256(partial) != digest:
            partial.unlink()
            message = f"{url} did not match its pinned size and SHA-256; nothing was kept"

            raise ValueError(message)

        partial.replace(target)

    return directory


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)

    return digest.hexdigest()


def _main(argv: Sequence[str]) -> None:
    parser = argparse.ArgumentParser(
        prog=COMMAND,
        description=f"Fetch the default NER model, {MODEL['repository']} ({MODEL['licence']}).",
    )
    parser.add_argument("--to", type=Path, help="directory to write it to (default: %(default)s)")
    parser.set_defaults(to=default_directory())
    arguments = parser.parse_args(argv)
    sys.stdout.write(f"{_fetch(arguments.to)}\n")


if __name__ == "__main__":
    _main(sys.argv[1:])
