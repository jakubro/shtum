"""The speed page's generated regions and charts, drawn from the runs `scripts/speed.py` saved."""

from __future__ import annotations

import statistics
from typing import Any

from . import speed_charts
from .speed_runs import PAUSE, ROUNDS, by_configuration, by_workers, label, load
from .tables import figure, table


RUNS_CHART = "speed-runs.svg"
SCALING_CHART = "speed-scaling.svg"
FORMAT_FLOOR = 1.0


def measurement() -> str:
    """Return what settings the saved runs were timed under, when other than `just speed`'s own."""

    data = load()
    saved = data["conditions"]
    usable, logical = saved["usable_cpus"], saved["logical_cpus"]
    most = max(c["workers"] for c in data["configurations"] if c["workers"] is not None)
    departures = [
        *(
            [f"ran {saved['rounds']} rounds where the measurement runs {ROUNDS}"]
            if saved["rounds"] < ROUNDS
            else []
        ),
        *(
            [f"paused {saved['pause_seconds']:g} s before each run where it pauses {PAUSE:g} s"]
            if saved["pause_seconds"] < PAUSE
            else []
        ),
        *([f"had {usable} of the {logical} CPUs usable"] if usable < logical else []),
        *(
            [f"ran at nice {saved['nice']}, behind other work on the machine"]
            if saved["nice"] > 0
            else []
        ),
    ]

    if not departures:
        return ""

    listed = ", ".join(departures[:-1]) + (" and " if len(departures) > 1 else "") + departures[-1]
    lines = [
        (
            "**These figures come from a short probe run, not from the measurement `just speed` "
            f"makes.** The probe {listed}."
        ),
    ]

    if usable < most:
        lines.append(
            f"Workers beyond {usable} share those CPUs, so the times at more than {usable} workers "
            "show the CPUs running out, not how a scan scales.",
        )

    lines.append(
        "`just speed` with no arguments, on every CPU and at nice 0, measures again and redraws "
        "this page from its runs.",
    )

    return " ".join(lines)


def corpus() -> str:
    """Return the pinned repositories timed, with file counts and sizes, then their file formats."""

    corpora = load()["corpora"]
    rows = [
        (
            pinned["name"],
            pinned["kind"],
            pinned["tag"],
            f"`{pinned['commit'][:12]}`",
            str(pinned["files"]),
            f"{pinned['bytes'] / 1e6:.1f} MB",
            pinned["licence"],
        )
        for pinned in corpora
    ]

    return "\n\n".join(
        [
            table(["Repository", "Kind", "Tag", "Commit", "Files", "Size", "Licence"], rows),
            f"The file formats holding at least {FORMAT_FLOOR:g}% of a repository's bytes, by extension:",
            table(["Repository", "Format", "Files", "Size", "Share"], _formats(corpora)),
        ],
    )


def conditions() -> str:
    """Return the machine and the settings the runs were timed under."""

    saved = load()["conditions"]
    rows = [
        ("Date", saved["date"]),
        ("Processor", saved["processor"]),
        ("Logical CPUs", str(saved["logical_cpus"])),
        ("CPUs usable", str(saved["usable_cpus"])),
        ("Python", saved["python"]),
        ("shtum", saved["shtum"]),
        ("System", saved["system"]),
        ("Scheduling priority", f"nice {saved['nice']}"),
        ("Rounds", str(saved["rounds"])),
        ("Pause before each run", f"{saved['pause_seconds']:g} s"),
        ("`GOMAXPROCS`", str(saved["gomaxprocs"])),
    ]

    return table(["Condition", "Value"], rows)


def runs() -> str:
    """Return the chart of every run on every corpus, medians and run figures folded beneath."""

    data = load()
    body = "\n\n".join(
        [
            "The median and range of each configuration on each repository:",
            table(
                ["Repository", "Tool", "Setting", "Seconds", "Range", "CPU seconds", "Load"],
                _summaries(data),
            ),
            (
                "Every run, with the one-minute load average when it started and its place in the "
                "order the runs were timed:"
            ),
            table(
                [
                    "Repository",
                    "Configuration",
                    "Round",
                    "Run",
                    "Seconds",
                    "Against median",
                    "CPU seconds",
                    "Load",
                ],
                _every_run(data),
            ),
        ],
    )

    return figure(speed_charts.RUNS_TITLE, RUNS_CHART, "The figures the chart draws", body)


def runs_chart() -> str:
    """Return the SVG of every run."""

    return speed_charts.runs_figure(load())


def scaling() -> str:
    """Return the base install's chart by worker count on each corpus, figures folded beneath."""

    data = load()
    rows = _scaling_rows(data)
    header = [
        "Repository",
        "Workers",
        "Seconds",
        "Range",
        "Ideal seconds",
        "Speedup",
        "Ideal speedup",
        "CPU seconds",
    ]

    body = "\n\n".join(
        [
            "The median and range at each worker count on each repository:",
            table(header, rows),
            "Every run, its speedup the median one-worker time over the run's own time:",
            table(
                ["Repository", "Workers", "Round", "Seconds", "Speedup", "CPU seconds"],
                _scaling_runs(data),
            ),
        ],
    )

    return figure(speed_charts.SCALING_TITLE, SCALING_CHART, "The figures the chart draws", body)


def scaling_chart() -> str:
    """Return the SVG of wall time, speedup and CPU time against the worker count."""

    return speed_charts.scaling_figure(load())


def _formats(corpora: list[dict[str, Any]]) -> list[tuple[str, ...]]:
    rows = []

    for pinned in corpora:
        shown = [
            found
            for found in pinned["formats"]
            if 100 * found["bytes"] / pinned["bytes"] >= FORMAT_FLOOR
        ]
        rest = [found for found in pinned["formats"] if found not in shown]
        entries = [
            (f"`{found['extension']}`" if found["extension"] else "no extension", found)
            for found in shown
        ]

        if rest:
            entries.append(
                (
                    "other",
                    {
                        "files": sum(found["files"] for found in rest),
                        "bytes": sum(found["bytes"] for found in rest),
                    },
                ),
            )

        rows += [
            (
                pinned["name"],
                name,
                str(found["files"]),
                f"{found['bytes'] / 1e6:.1f} MB",
                f"{100 * found['bytes'] / pinned['bytes']:.1f}%",
            )
            for name, found in entries
        ]

    return rows


def _summaries(data: dict[str, Any]) -> list[tuple[str, ...]]:
    rows = []

    for corpus in data["corpora"]:
        each = by_configuration(data, corpus["name"])

        for configuration in data["configurations"]:
            found = each[configuration["id"]]
            walls = [run["seconds"] for run in found]
            loads = [run["load"] for run in found]
            rows.append(
                (
                    corpus["name"],
                    configuration["tool"],
                    configuration["setting"],
                    f"{statistics.median(walls):.2f}",
                    f"{min(walls):.2f}-{max(walls):.2f}",
                    f"{statistics.median(run['cpu_seconds'] for run in found):.1f}",
                    f"{min(loads):.1f}-{max(loads):.1f}",
                ),
            )

    return rows


def _every_run(data: dict[str, Any]) -> list[tuple[str, ...]]:
    order = {
        (run["corpus"], run["configuration"], run["round"]): place
        for place, run in enumerate(data["runs"], 1)
    }
    rows = []

    for corpus in data["corpora"]:
        each = by_configuration(data, corpus["name"])

        for configuration in data["configurations"]:
            found = each[configuration["id"]]
            middle = statistics.median(run["seconds"] for run in found)

            for run in found:
                rows.append(
                    (
                        corpus["name"],
                        label(configuration),
                        str(run["round"]),
                        str(order[(corpus["name"], run["configuration"], run["round"])]),
                        f"{run['seconds']:.2f}",
                        f"{100 * (run['seconds'] / middle - 1):+.1f}%",
                        f"{run['cpu_seconds']:.1f}",
                        f"{run['load']:.1f}",
                    ),
                )

    return rows


def _scaling_rows(data: dict[str, Any]) -> list[tuple[str, ...]]:
    rows = []

    for corpus in data["corpora"]:
        counts = by_workers(data, corpus["name"])
        single = statistics.median(run["seconds"] for run in counts[1])

        for workers, found in counts.items():
            walls = [run["seconds"] for run in found]
            middle = statistics.median(walls)
            rows.append(
                (
                    corpus["name"],
                    str(workers),
                    f"{middle:.2f}",
                    f"{min(walls):.2f}-{max(walls):.2f}",
                    f"{single / workers:.2f}",
                    f"{single / middle:.2f}",
                    str(workers),
                    f"{statistics.median(run['cpu_seconds'] for run in found):.1f}",
                ),
            )

    return rows


def _scaling_runs(data: dict[str, Any]) -> list[tuple[str, ...]]:
    rows = []

    for corpus in data["corpora"]:
        counts = by_workers(data, corpus["name"])
        single = statistics.median(run["seconds"] for run in counts[1])
        rows += [
            (
                corpus["name"],
                str(workers),
                str(run["round"]),
                f"{run['seconds']:.2f}",
                f"{single / run['seconds']:.2f}",
                f"{run['cpu_seconds']:.1f}",
            )
            for workers, found in counts.items()
            for run in found
        ]

    return rows
