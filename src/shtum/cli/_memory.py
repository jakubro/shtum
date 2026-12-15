"""The memory a run can still use: what the host has available, bounded by any cgroup v2 limit."""

from __future__ import annotations

import re
from pathlib import Path


__all__ = ["available_memory"]

_KIB = 1024
_AVAILABLE_RE = re.compile(r"^MemAvailable:\s+(\d+) kB$", re.MULTILINE)
_OWN_CGROUP_RE = re.compile(r"^0::(/.*)$", re.MULTILINE)
_CGROUP_FILES = ("memory.max", "memory.current", "memory.stat")


def available_memory(root: Path = Path("/")) -> int | None:
    """Return the bytes a run can still use, or None where the system does not say.

    On Linux, the smaller of `MemAvailable` in `/proc/meminfo` and, for the process's cgroup v2 and
    each cgroup above it that sets `memory.max`, that limit less `memory.current` plus the
    `inactive_file` it can reclaim. `root` holds the `proc` and `sys` trees.
    """

    if (meminfo := _read(root / "proc/meminfo")) is None or not (
        found := _AVAILABLE_RE.search(meminfo)
    ):
        return None

    return min([int(found[1]) * _KIB, *_cgroup_headrooms(root)])


def _cgroup_headrooms(root: Path) -> list[int]:
    membership = _read(root / "proc/self/cgroup")
    mount = root / "sys/fs/cgroup"

    if membership is None or not (own := _OWN_CGROUP_RE.search(membership)):
        return []

    leaf = mount / own[1].lstrip("/")
    headrooms = (
        _headroom(directory)
        for directory in (leaf, *leaf.parents)
        if directory.is_relative_to(mount)
    )

    return [headroom for headroom in headrooms if headroom is not None]


def _headroom(directory: Path) -> int | None:
    limit, current, stat = (_read(directory / name) for name in _CGROUP_FILES)

    if limit is None or current is None or stat is None or limit.strip() == "max":
        return None

    inactive = int(dict(line.split() for line in stat.splitlines())["inactive_file"])

    return max(0, int(limit) - int(current) + inactive)


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None
