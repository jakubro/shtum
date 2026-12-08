"""A read-only file of known size, read from a position."""

from __future__ import annotations

import io


class PositionedFile(io.RawIOBase):
    """A read-only file of `size` bytes that a subclass reads, which can seek and tell."""

    def __init__(self, size: int) -> None:
        self._size = size
        self._position = 0

    def seekable(self) -> bool:
        """Report that the file supports seeking."""

        return True

    def readable(self) -> bool:
        """Report that the file supports reading."""

        return True

    def tell(self) -> int:
        """Return the current read position."""

        return self._position

    def seek(self, offset: int, whence: int = 0) -> int:
        """Move the read position and return it."""

        self._position = {0: offset, 1: self._position + offset, 2: self._size + offset}[whence]

        return self._position
