"""Read a stored member of a zip archive in place, and copy a byte range of it from a URL."""

from __future__ import annotations

import shutil
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

from .positioned import PositionedFile
from .remote import ATTEMPTS


class Slice(PositionedFile):
    """A stored member of a zip archive read in place, as a file of its own."""

    def __init__(self, archive: zipfile.ZipFile, start: int, size: int) -> None:
        super().__init__(size)
        self._archive = archive
        self._start = start

    @property
    def start(self) -> int:
        """The offset of the member's data in the archive."""

        return self._start

    @property
    def size(self) -> int:
        """The size of the member's data in bytes."""

        return self._size

    def readinto(self, buffer: Any) -> int:
        """Read the next bytes of the member into `buffer` and return how many it holds."""

        count = min(len(buffer), self._size - self._position)

        if count <= 0:
            return 0

        handle = self._archive.fp
        assert handle is not None
        handle.seek(self._start + self._position)
        data = handle.read(count)
        buffer[: len(data)] = data
        self._position += len(data)

        return len(data)


def open_member(archive: zipfile.ZipFile, name: str) -> Slice:
    """Return the stored member `name` of `archive` as a file read in place."""

    info = archive.getinfo(name)

    if info.compress_type != zipfile.ZIP_STORED:
        message = f"{name} is compressed; only a stored member can be read in place"

        raise ValueError(message)

    handle = archive.fp
    assert handle is not None
    handle.seek(info.header_offset)
    header = handle.read(30)
    data = (
        info.header_offset
        + 30
        + int.from_bytes(header[26:28], "little")
        + int.from_bytes(header[28:30], "little")
    )

    return Slice(archive, data, info.compress_size)


def copy_range(url: str, part: Slice, target: Path) -> None:
    """Copy the bytes `part` covers from `url` into `target`, resuming after an interrupted read."""

    with target.open("wb") as handle:
        for attempt in range(ATTEMPTS):
            done = handle.tell()

            if done == part.size:
                return

            last = part.start + part.size - 1
            request = urllib.request.Request(
                url,
                headers={"Range": f"bytes={part.start + done}-{last}"},
            )

            try:
                with urllib.request.urlopen(request, timeout=120) as response:
                    shutil.copyfileobj(response, handle, 1 << 20)
            except (OSError, urllib.error.URLError):
                if attempt == ATTEMPTS - 1:
                    raise

                time.sleep(min(2**attempt, 60))

        if handle.tell() == part.size:
            return

    message = f"{url}: {target.name} stopped short after {ATTEMPTS} attempts"

    raise OSError(message)
