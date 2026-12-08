"""Time `shtum scan` on a pinned public repository beside gitleaks and Betterleaks, into docs/SPEED.md.

`run` clones the repository `tests/eval/speed.toml` pins into the cache (`SHTUM_SPEED` when set,
else beside the evaluation datasets), fetches the scanners `tests/eval/compared.toml` pins, and
times each configuration `RUNS` times on this machine; it refuses to write when the reports of
the shtum rows differ.

Usage: python scripts/speed.py run
"""

from __future__ import annotations

import importlib.util
import os
import platform
import resource
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path

import shtum


# Run by path, sys.path[0] is scripts/, so scripts.head_to_head needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.head_to_head.pins import fetched


REPO_ROOT = Path(__file__).resolve().parents[1]
PINS = REPO_ROOT / "tests" / "eval" / "speed.toml"
COMPARED = REPO_ROOT / "tests" / "eval" / "compared.toml"
TARGET = REPO_ROOT / "docs" / "SPEED.md"
CACHE = Path(os.environ.get("SHTUM_SPEED", Path.home() / ".cache" / "shtum" / "speed"))
RUNS = 5
WORKERS = 8
SCANNERS = ("gitleaks", "betterleaks")
_NAMES = {"gitleaks": "gitleaks", "betterleaks": "Betterleaks"}
_MAIN = "from shtum.cli import main; sys.exit(main(sys.argv[1:]))"
_BASE = "import sys; sys.modules['tiktoken'] = None; " + _MAIN
_EXTRA = "import sys; " + _MAIN


def run() -> None:
    """Time every configuration on the pinned repository and write docs/SPEED.md."""

    pins = tomllib.loads(PINS.read_text(encoding="utf-8"))["corpus"]
    if importlib.util.find_spec("tiktoken") is None:
        message = "tiktoken is not installed; install shtum[speed] to time its row"

        raise SystemExit(message)

    folder = _corpus(pins)
    binaries = _binaries()
    files, size = _tracked(folder)
    scan = ["scan", ".", "--workers"]
    rows = [
        ("shtum, base install", "1 worker", [sys.executable, "-c", _BASE, *scan, "1"]),
        (
            "shtum, base install",
            f"{WORKERS} workers",
            [sys.executable, "-c", _BASE, *scan, str(WORKERS)],
        ),
        (
            "shtum, `speed` extra",
            f"{WORKERS} workers",
            [sys.executable, "-c", _EXTRA, *scan, str(WORKERS)],
        ),
        *((name, f"{WORKERS} threads", _scanner(binaries[name], folder)) for name in SCANNERS),
    ]
    measured = []

    for tool, setting, command in rows:
        load = os.getloadavg()[0]
        runs = [_timed(command, folder) for _ in range(RUNS)]
        measured.append((tool, setting, load, runs))
        print(f"{tool}, {setting}: {statistics.median(r[0] for r in runs):.2f} s", flush=True)

    reports = {r[2] for tool, _, _, runs in measured if tool.startswith("shtum") for r in runs}

    if len(reports) != 1:
        message = "the shtum rows reported different findings, so no table is written"

        raise SystemExit(message)

    TARGET.write_text(_section(pins, folder, files, size, measured), encoding="utf-8")
    print(f"wrote {TARGET}")


def _corpus(pins: dict[str, str]) -> Path:
    folder = CACHE / f"{pins['name']}-{pins['tag']}"

    if not folder.exists():
        folder.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "git",
                "clone",
                "--quiet",
                "--depth",
                "1",
                "--branch",
                pins["tag"],
                pins["url"],
                str(folder),
            ],
            check=True,
        )

    head = subprocess.run(
        ["git", "-C", str(folder), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()

    if head != pins["commit"]:
        message = f"{folder} is at {head}, not the pinned {pins['commit']}"

        raise SystemExit(message)

    return folder


def _binaries() -> dict[str, Path]:
    pins = tomllib.loads(COMPARED.read_text(encoding="utf-8"))["binaries"]
    target = CACHE / "bin"
    target.mkdir(parents=True, exist_ok=True)
    found = {}

    for name in SCANNERS:
        binary = target / f"{name}-{pins[name]['version']}"

        if not binary.exists():
            with tempfile.TemporaryDirectory() as work:
                archive = fetched(pins[name]["url"], pins[name]["sha256"], Path(work))

                with tarfile.open(archive) as opened:
                    opened.extract(name, work, filter="data")

                shutil.move(Path(work) / name, binary)

            binary.chmod(0o755)

        found[name] = binary

    return found


def _tracked(folder: Path) -> tuple[int, int]:
    listed = subprocess.run(
        ["git", "-C", str(folder), "ls-files", "-z"],
        capture_output=True,
        check=True,
    ).stdout.split(b"\0")
    names = [name for name in listed if name]

    return len(names), sum((folder / os.fsdecode(name)).stat().st_size for name in names)


def _scanner(binary: Path, folder: Path) -> list[str]:
    report = Path(tempfile.gettempdir()) / f"shtum-speed-{binary.name}.json"

    return [
        str(binary),
        "dir",
        str(folder),
        "-f",
        "json",
        "-r",
        str(report),
        "--no-banner",
        "--exit-code",
        "0",
    ]


def _timed(command: list[str], folder: Path) -> tuple[float, float, bytes]:
    env = {**os.environ, "GOMAXPROCS": str(WORKERS)}
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    started = time.perf_counter()
    done = subprocess.run(command, cwd=folder, env=env, capture_output=True, check=False)
    wall = time.perf_counter() - started
    after = resource.getrusage(resource.RUSAGE_CHILDREN)

    if done.returncode not in (0, 1, 2):
        message = f"{command[:3]} exited {done.returncode}: {done.stderr.decode(errors='replace')}"

        raise SystemExit(message)

    cpu = after.ru_utime - before.ru_utime + after.ru_stime - before.ru_stime

    return wall, cpu, done.stdout


def _section(
    pins: dict[str, str],
    folder: Path,
    files: int,
    size: int,
    measured: list[tuple[str, str, float, list[tuple[float, float, bytes]]]],
) -> str:
    compared = tomllib.loads(COMPARED.read_text(encoding="utf-8"))["binaries"]
    versions = {
        "gitleaks": compared["gitleaks"]["version"],
        "betterleaks": compared["betterleaks"]["version"],
    }
    lines = [
        "# Measured speed",
        "",
        (
            "How long `shtum scan` takes to read a public repository, beside the two secret scanners "
            f"that read one fastest. Generated by `scripts/speed.py` on {datetime.now(UTC).date().isoformat()}."
        ),
        "",
        "## Corpus",
        "",
        "| Repository | Tag | Commit | Files | Size | Licence |",
        "|---|---|---|---|---|---|",
        (
            f"| {pins['name']} | {pins['tag']} | `{pins['commit'][:12]}` | {files} | "
            f"{size / 1e6:.1f} MB | {pins['licence']} |"
        ),
        "",
        "Every file git tracks, read from a clone of the tag.",
        "",
        "## Machine",
        "",
        (
            f"{_processor()}, {os.cpu_count()} logical CPUs, Python {platform.python_version()}, "
            f"shtum {shtum.__version__}, {platform.system()} {platform.release()}. "
            "The load average is the machine's one-minute figure when a row started."
        ),
        "",
        "## Times",
        "",
        "| Tool | Setting | Seconds | Range | CPU seconds | Load |",
        "|---|---|---|---|---|---|",
    ]

    for tool, setting, load, runs in measured:
        walls = [r[0] for r in runs]
        named = f"{_NAMES[tool]} {versions[tool]}" if tool in versions else tool
        lines.append(
            f"| {named} | {setting} | {statistics.median(walls):.2f} | "
            f"{min(walls):.2f}-{max(walls):.2f} | {statistics.median(r[1] for r in runs):.1f} | "
            f"{load:.1f} |",
        )

    lines += [
        "",
        (
            f"Seconds are the median of {RUNS} runs, from launch to exit, with the range beside them. "
            "CPU seconds are the user and system time of the command and the processes it started. "
            "Every shtum row printed the same report, byte for byte: the `speed` extra changes which "
            f"code counts the tokens, never what is found. gitleaks and Betterleaks ran on {WORKERS} "
            "threads beside shtum's 8 workers; the three tools report different things, so the times "
            "compare effort, not findings."
        ),
        "",
    ]

    return "\n".join(lines)


def _processor() -> str:
    for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
        if line.startswith("model name"):
            return line.partition(":")[2].strip()

    return platform.processor() or platform.machine()


def main(argv: list[str]) -> int:
    """Run the command `argv[0]` names; `run` is the only one."""

    if argv != ["run"]:
        print(__doc__)

        return 2

    run()

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
