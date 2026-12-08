"""Read a remote file in ranges, as a seekable file."""

from __future__ import annotations

import time
import urllib.error
import urllib.request
from typing import Any

from .positioned import PositionedFile


ATTEMPTS = 30


class RangeFile(PositionedFile):
    """A remote file read in HTTP byte ranges, retrying a refused or failed range."""

    def __init__(self, url: str) -> None:
        request = urllib.request.Request(url, method="HEAD")

        with urllib.request.urlopen(request, timeout=60) as response:
            super().__init__(int(response.headers["Content-Length"]))

        self._url = url

    def readinto(self, buffer: Any) -> int:
        """Read the next range into `buffer` and return how many bytes it holds."""

        if self._position >= self._size:
            return 0

        end = min(self._size, self._position + len(buffer)) - 1
        headers = {"Range": f"bytes={self._position}-{end}"}

        for attempt in range(ATTEMPTS):
            try:
                with urllib.request.urlopen(
                    urllib.request.Request(self._url, headers=headers),
                    timeout=120,
                ) as response:
                    data = response.read()
                break
            except urllib.error.HTTPError as error:
                if error.code not in {429, 500, 502, 503, 504} or attempt == ATTEMPTS - 1:
                    raise

                wait = error.headers.get("Retry-After") if error.code == 429 else None
                time.sleep(int(wait) + 1 if wait and wait.isdigit() else min(2**attempt, 60))

        buffer[: len(data)] = data
        self._position += len(data)

        return len(data)
