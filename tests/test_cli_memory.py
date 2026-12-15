"""The memory `shtum scan` has to spare: the host's available memory, bounded by a cgroup limit."""

from __future__ import annotations

from pathlib import Path

import pytest

from shtum.cli._memory import available_memory


GIB = 2**30
HOST_KIB = 64 * 1024 * 1024


def tree(
    root: Path,
    *,
    available_kib: int | None = HOST_KIB,
    own: str = "/",
    cgroups: dict[str, tuple[str, int, int]] | None = None,
) -> Path:
    """A `proc` and `sys` tree; `cgroups` maps a cgroup to limit, usage, cache."""

    (root / "proc/self").mkdir(parents=True)
    (root / "proc/meminfo").write_text(
        "MemTotal:       99999999 kB\n"
        + ("" if available_kib is None else f"MemAvailable:   {available_kib} kB\n")
        + "Buffers:             100 kB\n",
        encoding="utf-8",
    )
    (root / "proc/self/cgroup").write_text(f"0::{own}\n", encoding="utf-8")

    for path, (limit, used, inactive_file) in (cgroups or {}).items():
        directory = root / "sys/fs/cgroup" / path
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "memory.max").write_text(f"{limit}\n", encoding="utf-8")
        (directory / "memory.current").write_text(f"{used}\n", encoding="utf-8")
        (directory / "memory.stat").write_text(
            f"anon {used}\ninactive_file {inactive_file}\nactive_file 7\n",
            encoding="utf-8",
        )

    return root


def test_without_proc_meminfo_there_is_no_figure(tmp_path: Path) -> None:
    assert available_memory(tmp_path) is None


def test_a_meminfo_without_an_available_line_gives_no_figure(tmp_path: Path) -> None:
    assert available_memory(tree(tmp_path, available_kib=None)) is None


@pytest.mark.parametrize(
    ("cgroups", "expected"),
    [
        ({}, 64 * GIB),
        ({"": ("max", 5 * GIB, 0)}, 64 * GIB),
        ({"": (str(8 * GIB), 3 * GIB, 0)}, 5 * GIB),
        ({"": (str(8 * GIB), 3 * GIB, GIB)}, 6 * GIB),
        ({"": (str(512 * GIB), 3 * GIB, 0)}, 64 * GIB),
        ({"": (str(2 * GIB), 3 * GIB, GIB // 2)}, 0),
    ],
    ids=["no cgroup", "unlimited", "limit binds", "cache reclaimable", "host binds", "over limit"],
)
def test_the_smaller_of_the_host_and_the_cgroup_headroom(
    tmp_path: Path,
    cgroups: dict[str, tuple[str, int, int]],
    expected: int,
) -> None:
    assert available_memory(tree(tmp_path, cgroups=cgroups)) == expected


def test_a_limit_on_a_cgroup_above_the_process_binds(tmp_path: Path) -> None:
    root = tree(
        tmp_path,
        own="/user.slice/session.scope",
        cgroups={
            "user.slice": (str(10 * GIB), 4 * GIB, 0),
            "user.slice/session.scope": ("max", GIB, 0),
        },
    )

    assert available_memory(root) == 6 * GIB
