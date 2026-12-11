"""Time `shtum scan` on pinned public repositories beside gitleaks and Betterleaks, and save every run.

`run` clones each repository `tests/eval/speed.toml` pins into the cache (`SHTUM_SPEED` when set,
else beside the evaluation datasets), fetches the scanners `tests/eval/compared.toml` pins, and
times every configuration on every repository once per round, `--rounds` rounds (5), starting each
run `--pause` seconds (60) after the one before. It refuses to save when the reports of the shtum
runs on one repository differ, and otherwise writes every run to
`scripts/docs_pages/speed_runs.json`, which `scripts/pages.py` draws into docs/SPEED.md. Each
finished run is also kept in the cache, so a run started again under the same conditions resumes.

Usage: python scripts/speed.py run [--rounds N] [--pause SECONDS]
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import resource
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import shtum


# Run by path, sys.path[0] is scripts/, so scripts.head_to_head needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.docs_pages.speed_runs import BASE, EXTRA, PAUSE, ROUNDS, RUNS
from scripts.head_to_head.pins import fetched


REPO_ROOT = Path(__file__).resolve().parents[1]
PINS = REPO_ROOT / "tests" / "eval" / "speed.toml"
COMPARED = REPO_ROOT / "tests" / "eval" / "compared.toml"
CACHE = Path(os.environ.get("SHTUM_SPEED", Path.home() / ".cache" / "shtum" / "speed"))
PARTIAL = CACHE / "runs.partial.json"
WORKER_COUNTS = (1, 2, 4, 8, 16, 32)
WORKERS = 8
SCANNERS = ("gitleaks", "betterleaks")
_NAMES = {"gitleaks": "gitleaks", "betterleaks": "Betterleaks"}
_MAIN = "from shtum.cli import main; sys.exit(main(sys.argv[1:]))"
_BASE_CODE = "import sys; sys.modules['tiktoken'] = None; " + _MAIN
_EXTRA_CODE = "import sys; " + _MAIN


def run(rounds: int, pause: float) -> None:
    """Time every configuration on each pinned repository `rounds` times, `pause` seconds apart."""

    pins = tomllib.loads(PINS.read_text(encoding="utf-8"))["corpus"]

    for extra, module in (("speed", "tiktoken"), ("parquet", "pyarrow")):
        if importlib.util.find_spec(module) is None:
            raise SystemExit(f"{module} is not installed; install shtum[{extra}] to time every row")

    folders = {pin["name"]: _corpus(pin) for pin in pins}
    binaries = _binaries()
    tracked = {name: _tracked(folder) for name, folder in folders.items()}
    commands = {name: _configurations(binaries, folder) for name, folder in folders.items()}
    configurations = commands[pins[0]["name"]]
    key = _resume_key(rounds, pause, pins, configurations)
    runs, reports = _resumed(key, list(folders))
    done = {(saved["round"], saved["configuration"], saved["corpus"]) for saved in runs}

    for number in range(1, rounds + 1):
        shift = (number - 1) % len(configurations)

        for position in [*range(shift, len(configurations)), *range(shift)]:
            for name, folder in folders.items():
                configuration, command = commands[name][position]

                if (number, configuration["id"], name) in done:
                    continue

                if runs:
                    time.sleep(pause)

                load = os.getloadavg()[0]
                wall, cpu, report = _timed(command, folder)
                runs.append(
                    {
                        "corpus": name,
                        "configuration": configuration["id"],
                        "round": number,
                        "seconds": wall,
                        "cpu_seconds": cpu,
                        "load": load,
                    },
                )

                if configuration["tool"] in (BASE, EXTRA):
                    reports[name].add(hashlib.sha256(report).hexdigest())

                _keep(key, runs, reports)
                print(f"{name}, {configuration['id']}, round {number}: {wall:.2f} s", flush=True)

    for name, found in reports.items():
        if len(found) != 1:
            raise SystemExit(
                f"the shtum runs on {name} reported different findings, so nothing is saved",
            )

    saved = {
        "conditions": _conditions(rounds, pause),
        "corpora": [
            {
                "name": pin["name"],
                "kind": pin["kind"],
                "tag": pin["tag"],
                "commit": pin["commit"],
                "licence": pin["licence"],
                "files": tracked[pin["name"]][0],
                "bytes": tracked[pin["name"]][1],
                "formats": tracked[pin["name"]][2],
            }
            for pin in pins
        ],
        "configurations": [configuration for configuration, _ in configurations],
        "runs": runs,
    }
    RUNS.write_text(json.dumps(saved, indent=2) + "\n", encoding="utf-8")
    PARTIAL.unlink(missing_ok=True)
    print(f"wrote {RUNS}")


def _resume_key(
    rounds: int,
    pause: float,
    pins: list[dict[str, str]],
    configurations: list[tuple[dict[str, Any], list[str]]],
) -> dict[str, Any]:
    conditions = {k: v for k, v in _conditions(rounds, pause).items() if k != "date"}

    return {
        "conditions": conditions,
        "corpora": [[pin["name"], pin["commit"]] for pin in pins],
        "configurations": [configuration["id"] for configuration, _ in configurations],
    }


def _resumed(
    key: dict[str, Any],
    names: list[str],
) -> tuple[list[dict[str, Any]], dict[str, set[str]]]:
    if PARTIAL.exists():
        kept = json.loads(PARTIAL.read_text(encoding="utf-8"))

        if kept["key"] == key:
            print(f"resuming {len(kept['runs'])} finished runs from {PARTIAL}", flush=True)

            return kept["runs"], {name: set(kept["reports"][name]) for name in names}

        print(f"starting over: {PARTIAL} was kept under other conditions", flush=True)

    return [], {name: set() for name in names}


def _keep(key: dict[str, Any], runs: list[dict[str, Any]], reports: dict[str, set[str]]) -> None:
    kept = {
        "key": key,
        "runs": runs,
        "reports": {name: sorted(found) for name, found in reports.items()},
    }
    staged = PARTIAL.with_suffix(".tmp")
    staged.write_text(json.dumps(kept), encoding="utf-8")
    staged.replace(PARTIAL)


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
        raise SystemExit(f"{folder} is at {head}, not the pinned {pins['commit']}")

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


def _tracked(folder: Path) -> tuple[int, int, list[dict[str, Any]]]:
    listed = subprocess.run(
        ["git", "-C", str(folder), "ls-files", "-z"],
        capture_output=True,
        check=True,
    ).stdout.split(b"\0")
    formats: dict[str, dict[str, Any]] = {}

    for name in filter(None, listed):
        path = os.fsdecode(name)
        found = formats.setdefault(
            Path(path).suffix.lower(),
            {"extension": Path(path).suffix.lower(), "files": 0, "bytes": 0},
        )
        found["files"] += 1
        found["bytes"] += (folder / path).stat().st_size

    ordered = sorted(formats.values(), key=lambda found: (-found["bytes"], found["extension"]))

    return (
        sum(found["files"] for found in ordered),
        sum(found["bytes"] for found in ordered),
        ordered,
    )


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
        raise SystemExit(
            f"{command[:3]} exited {done.returncode}: {done.stderr.decode(errors='replace')}",
        )

    cpu = after.ru_utime - before.ru_utime + after.ru_stime - before.ru_stime

    return wall, cpu, done.stdout


def _configurations(
    binaries: dict[str, Path],
    folder: Path,
) -> list[tuple[dict[str, Any], list[str]]]:
    scan = ["scan", ".", "--no-config", "--workers"]
    configurations: list[tuple[dict[str, Any], list[str]]] = [
        (
            {"id": f"shtum-{count}", "tool": BASE, "setting": _workers(count), "workers": count},
            [sys.executable, "-c", _BASE_CODE, *scan, str(count)],
        )
        for count in WORKER_COUNTS
    ]
    configurations.append(
        (
            {
                "id": f"shtum-extra-{WORKERS}",
                "tool": EXTRA,
                "setting": _workers(WORKERS),
                "workers": WORKERS,
            },
            [sys.executable, "-c", _EXTRA_CODE, *scan, str(WORKERS)],
        ),
    )
    compared = tomllib.loads(COMPARED.read_text(encoding="utf-8"))["binaries"]

    for name in SCANNERS:
        configurations.append(
            (
                {
                    "id": name,
                    "tool": f"{_NAMES[name]} {compared[name]['version']}",
                    "setting": f"{WORKERS} threads",
                    "workers": None,
                },
                _scanner(binaries[name], folder),
            ),
        )

    return configurations


def _workers(count: int) -> str:
    return f"{count} worker" + ("" if count == 1 else "s")


def _conditions(rounds: int, pause: float) -> dict[str, object]:
    return {
        "date": datetime.now(UTC).date().isoformat(),
        "processor": _processor(),
        "logical_cpus": os.cpu_count(),
        "usable_cpus": len(os.sched_getaffinity(0)),
        "python": platform.python_version(),
        "shtum": shtum.__version__,
        "system": f"{platform.system()} {platform.release()}",
        "nice": os.nice(0),
        "gomaxprocs": WORKERS,
        "rounds": rounds,
        "pause_seconds": pause,
    }


def _processor() -> str:
    for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
        if line.startswith("model name"):
            return line.partition(":")[2].strip()

    return platform.processor() or platform.machine()


def main(argv: list[str]) -> int:
    """Run the command `argv[0]` names; `run` is the only one."""

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["run"])
    parser.add_argument("--rounds", type=int, default=ROUNDS, help="runs of every configuration")
    parser.add_argument("--pause", type=float, default=PAUSE, help="seconds before each run")
    arguments = parser.parse_args(argv)

    if arguments.rounds < 1 or arguments.pause < 0:
        parser.error("--rounds is at least 1 and --pause at least 0")

    run(arguments.rounds, arguments.pause)

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
