"""Download a file to disk and hash it, and remove a downloaded path."""

from __future__ import annotations

import gzip
import hashlib
import shutil
import tempfile
import urllib.request
from pathlib import Path


def file_sha256(path: Path) -> str:
    """Return the sha256 hex digest of the file at `path`."""

    digest = hashlib.sha256()

    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)

    return digest.hexdigest()


def download_file(url: str, target: Path) -> str:
    """Download `url` to `target` and return the sha256 of what was written."""

    digest = hashlib.sha256()

    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as partial:
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                body = (
                    gzip.GzipFile(fileobj=response)
                    if response.headers.get("Content-Encoding") == "gzip"
                    else response
                )

                while chunk := body.read(1 << 20):
                    digest.update(chunk)
                    partial.write(chunk)
        except BaseException:
            Path(partial.name).unlink()
            raise

    shutil.move(partial.name, target)

    return digest.hexdigest()


def remove_path(source: Path) -> None:
    """Remove `source`, a file or a directory, if it exists."""

    if source.is_dir():
        shutil.rmtree(source)
    else:
        source.unlink(missing_ok=True)
