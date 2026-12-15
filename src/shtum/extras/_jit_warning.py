"""Hides torch's `torch.jit.script` deprecation warning while an extra first imports gliner."""

from __future__ import annotations

import re
import threading
import warnings
from collections.abc import Generator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from typing import Any, cast


__all__ = ["without_jit_script_warning"]

# torch words it "is deprecated" below Python 3.14 and "is not supported in Python 3.14+" from it,
# and the closing backtick keeps `torch.jit.script_method`'s own warning out of the match
_MESSAGE = r"`torch\.jit\.script` is (?:deprecated|not supported in Python 3\.14\+)"
_LOCK = threading.Lock()


@dataclass
class _Holders:
    count: int = 0
    added: bool = False


_HOLDERS = _Holders()


@contextmanager
def without_jit_script_warning() -> Generator[None]:
    """Ignore torch's `torch.jit.script` FutureWarning inside the block; every other warning shows.

    gliner's import chain reaches transformers' DeBERTa module, whose module-level decorators raise
    it once per process, so only the first import inside the block decides whether it prints. The
    one filter is added and taken out again, so filters set inside the block, by the libraries
    imported or by other threads, stay; blocks open at once in several threads share it.
    """

    ours = ("ignore", re.compile(_MESSAGE, re.IGNORECASE), FutureWarning, None, 0)

    with _LOCK:
        if _HOLDERS.count == 0 and ours not in warnings.filters:
            warnings.filterwarnings("ignore", message=_MESSAGE, category=FutureWarning)
            _HOLDERS.added = True

        _HOLDERS.count += 1

    try:
        yield
    finally:
        with _LOCK:
            _HOLDERS.count -= 1

            if _HOLDERS.count == 0 and _HOLDERS.added:
                _HOLDERS.added = False

                # gone when the caller reset the filters, or held them in its own context
                with suppress(ValueError):
                    cast("list[tuple[Any, ...]]", warnings.filters).remove(ours)
