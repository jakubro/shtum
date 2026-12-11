"""The speed page's charts: every run beside its median, and how scan time falls with workers."""

from __future__ import annotations

import itertools
import math
import statistics
from collections.abc import Sequence
from typing import Any

from .chart import WIDTH, Axis, Dash, Marker, Series
from .figure import Figure, Key
from .plot import Plot
from .speed_runs import BASE, EXTRA, by_configuration, by_workers, label


RUNS_TITLE = "Every timed run of every configuration: wall time, CPU time and spread"
SCALING_TITLE = "Wall time, speedup and CPU time of a scan as workers are added"
RUN = Series("shtum run", 1, "circle", "solid")
OTHER = Series("scanner run", 2, "square", "solid")
MEDIAN = Series("median", 0, "diamond", "solid")
RUN_RADIUS = 3
MEDIAN_RADIUS = 5
LEGEND_LEFT = 44
RIGHT = 12
TOP = 44
FOOTER = 46
ROW = 28
ROW_LEFT = 168
ROW_GAP = 22
SPREAD = 0.3
PANEL_TOP = 64
PANEL_HEIGHT = 200
PANEL_LEFT = 44
PANEL_GAP = 46
TITLE_Y = 52
HEAD = 22
GROUP_GAP = 8
HEADING_LEFT = 8
STYLES: tuple[tuple[int, Marker, Dash], ...] = ((1, "circle", "solid"), (2, "square", "dashed"))
SHIFTS = (1 / 1.07, 1.07)


def runs_figure(data: dict[str, Any]) -> str:
    """Return every run as a dot on a log seconds axis, wall beside CPU time, each median marked."""

    corpora = data["corpora"]
    configurations = data["configurations"]
    runs = {corpus["name"]: by_configuration(data, corpus["name"]) for corpus in corpora}
    rounds = data["conditions"]["rounds"]
    rows = len(configurations)
    group = HEAD + ROW * rows
    height = TOP + group * len(corpora) + GROUP_GAP * (len(corpora) - 1) + FOOTER
    every = [
        (name, key, run)
        for name, found in runs.items()
        for key, each in found.items()
        for run in each
    ]
    wall = [run["seconds"] for _, _, run in every]
    cpu = [run["cpu_seconds"] for _, _, run in every]
    middles = {
        (name, key): statistics.median(run["seconds"] for run in each)
        for name, found in runs.items()
        for key, each in found.items()
    }
    spread = [100 * (run["seconds"] / middles[name, key] - 1) for name, key, run in every]
    panels = (
        ("seconds", "Wall seconds (log scale)", _log_axis(wall)),
        ("cpu_seconds", "CPU seconds (log scale)", _log_axis(cpu)),
        ("spread", "Wall time against the median (%)", _deviation_axis(spread)),
    )
    description = (
        f"Each of {len(data['runs'])} timed runs of {rows} configurations on {len(corpora)} corpora "
        f"as a dot, in three panels: wall seconds and CPU seconds on logarithmic axes, and each "
        f"run's wall time as a percentage above or below its configuration's median on its corpus, "
        f"from {min(spread):.1f}% to {max(spread):+.1f}%. The medians of the first two panels are "
        f"marked. Wall times run from {min(wall):.2f} s to {max(wall):.2f} s."
    )
    figure = Figure(RUNS_TITLE, description, height)
    figure.legend(
        [
            Key("shtum run", "dot", RUN),
            Key("scanner run", "dot", OTHER),
            Key("median", "dot", MEDIAN),
        ],
        ROW_LEFT,
    )
    centres = tuple(rows - index - 0.5 for index in range(rows))
    rows_axis = Axis("", 0, rows, centres)
    width = (WIDTH - ROW_LEFT - RIGHT - ROW_GAP * (len(panels) - 1)) / len(panels)

    for number, corpus in enumerate(corpora):
        name = corpus["name"]
        top = TOP + number * (group + GROUP_GAP)
        figure.text(HEADING_LEFT, top + HEAD - 12, _heading(corpus), "tick panel small")
        last = number == len(corpora) - 1

        for index, (field, axis_name, axis) in enumerate(panels):
            left = ROW_LEFT + index * (width + ROW_GAP)
            plot = figure.plot(
                Plot(
                    left,
                    top + HEAD,
                    width,
                    ROW * rows,
                    axis,
                    rows_axis,
                    x_labels=last,
                    y_labels=False,
                ),
            )

            if last:
                figure.text(left + width / 2, height - 10, axis_name, "axis-name", "middle")

            if field == "spread":
                plot.rule(x=0)

            for centre, configuration in zip(centres, configurations, strict=True):
                row = label(configuration)
                series = RUN if configuration["tool"] in (BASE, EXTRA) else OTHER

                if index == 0:
                    plot.row_label(centre, row)

                for run in runs[name][configuration["id"]]:
                    value = (
                        100 * (run["seconds"] / middles[name, configuration["id"]] - 1)
                        if field == "spread"
                        else run[field]
                    )
                    plot.dot(
                        series,
                        value,
                        centre + _offset(run["round"], rounds),
                        f"{name}, {row}, round {run['round']}: {run['seconds']:.2f} s, "
                        f"{run['cpu_seconds']:.1f} CPU s, load {run['load']:.1f}",
                        {
                            "panel": field,
                            "corpus": name,
                            "row": row,
                            "round": str(run["round"]),
                            "x": f"{value:.4f}",
                        },
                        radius=RUN_RADIUS,
                    )

                if field == "spread":
                    continue

                middle = statistics.median(run[field] for run in runs[name][configuration["id"]])
                plot.dot(
                    MEDIAN,
                    middle,
                    centre,
                    f"{name}, {row}, median of {rounds}: {middle:.2f} s",
                    {"panel": field, "corpus": name, "row": row, "x": f"{middle:.4f}"},
                    radius=MEDIAN_RADIUS,
                )

    return figure.svg()


def scaling_figure(data: dict[str, Any]) -> str:
    """Return the base install's wall time, speedup and CPU time by workers, a line per corpus."""

    corpora = data["corpora"]
    styles = [
        Series(corpus["kind"], slot, marker, dash)
        for corpus, (slot, marker, dash) in zip(corpora, STYLES, strict=True)
    ]
    counts = {corpus["name"]: by_workers(data, corpus["name"]) for corpus in corpora}
    usable = data["conditions"]["usable_cpus"]
    first = counts[corpora[0]["name"]]
    most = max(first)
    wall = {
        name: {n: [run["seconds"] for run in each] for n, each in found.items()}
        for name, found in counts.items()
    }
    cpu = {
        name: {n: [run["cpu_seconds"] for run in each] for n, each in found.items()}
        for name, found in counts.items()
    }
    middle_wall = {
        name: {n: statistics.median(each) for n, each in found.items()}
        for name, found in wall.items()
    }
    middle_cpu = {
        name: {n: statistics.median(each) for n, each in found.items()}
        for name, found in cpu.items()
    }
    speedups = {
        name: {n: [middle_wall[name][1] / seconds for seconds in each] for n, each in found.items()}
        for name, found in wall.items()
    }
    middle_speedup = {
        name: {n: middle_wall[name][1] / middle_wall[name][n] for n in found}
        for name, found in wall.items()
    }
    ideal_wall = {
        name: {n: middle_wall[name][1] / n for n in found} for name, found in wall.items()
    }
    x_axis = Axis("", min(first) / 1.3, most * 1.3, tuple(first), log=True)
    ideal_speedup = {n: float(n) for n in first}
    panels = (
        (
            "Wall seconds (log scale)",
            "wall",
            wall,
            _log_axis(
                [*_flat(wall), *(v for found in ideal_wall.values() for v in found.values())],
            ),
            ideal_wall,
            middle_wall,
        ),
        (
            "Speedup over one worker (log scale)",
            "speedup",
            speedups,
            _power_axis([*_flat(speedups), 1, most]),
            dict.fromkeys(counts, ideal_speedup),
            middle_speedup,
        ),
        (
            "CPU seconds",
            "cpu",
            cpu,
            _linear_axis(max(_flat(cpu))),
            {name: dict.fromkeys(first, middle_cpu[name][1]) for name in counts},
            middle_cpu,
        ),
    )
    reach = "; ".join(
        f"on {corpus['kind']} wall seconds fall from {middle_wall[corpus['name']][1]:.2f} s at one "
        f"worker to {middle_wall[corpus['name']][most]:.2f} s at {most}, a speedup of "
        f"{middle_speedup[corpus['name']][most]:.1f} against an ideal of {most}"
        for corpus in corpora
    )
    description = (
        f"A scan of each corpus at {', '.join(str(n) for n in first)} workers: {reach}. "
        "Each panel marks every run, their median and the ideal."
    )
    figure = Figure(SCALING_TITLE, description, PANEL_TOP + PANEL_HEIGHT + FOOTER)
    keys = [Key(series.name, "line", series) for series in styles]
    keys.append(Key("ideal", "guide"))

    if usable < most:
        keys.append(Key("CPUs usable", "rule"))

    figure.legend(keys, LEGEND_LEFT)
    width = (WIDTH - PANEL_LEFT - RIGHT - 2 * PANEL_GAP) / 3

    for index, (name, panel, values, y_axis, ideal, middles) in enumerate(panels):
        left = PANEL_LEFT + index * (width + PANEL_GAP)
        plot = figure.plot(Plot(left, PANEL_TOP, width, PANEL_HEIGHT, x_axis, y_axis))
        figure.text(left + width / 2, TITLE_Y, name, "tick panel small", "middle")

        if usable < most:
            plot.rule(x=usable)

        for corpus, series, shift in zip(corpora, styles, SHIFTS, strict=True):
            corpus_name = corpus["name"]
            plot.guide([(n, ideal[corpus_name][n]) for n in first])
            plot.line(series, [(n * shift, m) for n, m in middles[corpus_name].items()])

            for n, each in values[corpus_name].items():
                for run, value in zip(counts[corpus_name][n], each, strict=True):
                    plot.dot(
                        series,
                        n * shift,
                        value,
                        f"{corpus_name}, {n} workers, round {run['round']}: {_read(panel, value)}",
                        {
                            "panel": panel,
                            "corpus": corpus_name,
                            "role": "run",
                            "round": str(run["round"]),
                            "x": str(n),
                            "y": f"{value:.4f}",
                        },
                        radius=RUN_RADIUS,
                    )

            for n, middle in middles[corpus_name].items():
                plot.dot(
                    series,
                    n * shift,
                    middle,
                    f"{corpus_name}, {n} workers, median of {len(counts[corpus_name][n])}: "
                    f"{_read(panel, middle)}",
                    {
                        "panel": panel,
                        "corpus": corpus_name,
                        "role": "median",
                        "x": str(n),
                        "y": f"{middle:.4f}",
                    },
                    radius=MEDIAN_RADIUS,
                )

    figure.text(
        PANEL_LEFT + (WIDTH - PANEL_LEFT - RIGHT) / 2,
        PANEL_TOP + PANEL_HEIGHT + FOOTER - 10,
        "Workers (log scale)",
        "axis-name",
        "middle",
    )

    return figure.svg()


def _flat(values: dict[str, dict[int, list[float]]]) -> list[float]:
    return [value for found in values.values() for each in found.values() for value in each]


def _heading(corpus: dict[str, Any]) -> str:
    return f"{corpus['name']} {corpus['tag']}, {corpus['kind']}"


def _read(panel: str, value: float) -> str:
    return {
        "wall": f"{value:.2f} s",
        "speedup": f"{value:.2f} times the one-worker median",
        "cpu": f"{value:.1f} CPU s",
    }[panel]


def _offset(number: int, rounds: int) -> float:
    return 0.0 if rounds == 1 else SPREAD * (2 * (number - 1) / (rounds - 1) - 1)


def _log_axis(values: Sequence[float]) -> Axis:
    low, high = min(values) / 1.05, max(values) * 1.05
    steps = [
        round(m * 10.0**k, 9)
        for k in range(math.floor(math.log10(low)) - 1, math.ceil(math.log10(high)) + 1)
        for m in (1, 3)
    ]
    first = max(step for step in steps if step <= low)
    last = min(step for step in steps if step >= high)

    return Axis(
        "",
        first,
        last,
        tuple(step for step in steps if first <= step <= last),
        log=True,
        places=max(0, -math.floor(math.log10(first))),
    )


def _power_axis(values: Sequence[float]) -> Axis:
    low = math.floor(math.log2(min(values) / 1.05))
    high = math.ceil(math.log2(max(values)) - 1e-9)

    return Axis(
        "",
        2.0**low,
        2.0**high,
        tuple(2.0**k for k in range(low, high + 1)),
        log=True,
        places=max(0, -low),
    )


def _linear_axis(high: float) -> Axis:
    magnitude = 10.0 ** math.floor(math.log10(high / 4))
    step = next(m * magnitude for m in (1, 2, 5, 10) if m * magnitude >= high / 4)
    last = math.ceil(high * 1.05 / step) * step

    return Axis(
        "",
        0,
        last,
        tuple(step * k for k in range(round(last / step) + 1)),
        places=max(0, -math.floor(math.log10(step))),
    )


def _deviation_axis(values: Sequence[float]) -> Axis:
    reach = max(abs(value) for value in values)
    step = next(
        size
        for power in itertools.count(-1)
        for size in (1 * 10.0**power, 2 * 10.0**power, 5 * 10.0**power)
        if size >= 0.5 and reach / size <= 3
    )
    last = max(1, math.ceil(reach / step)) * step

    return Axis(
        "",
        -last,
        last,
        tuple(step * k for k in range(-round(last / step), round(last / step) + 1)),
        places=0 if step >= 1 else 1,
    )
