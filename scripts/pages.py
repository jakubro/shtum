"""Write the generated regions and charts of the documentation pages, or check them against the shipped files.

A region is the text between `<!-- generated:NAME -->` and `<!-- /generated:NAME -->` in a page.
A chart is an SVG file beside its page, which the page's Markdown shows as an image.
`write` rebuilds every region and chart from the fitted files, the constants in the code, a live
run of the worked examples and the saved speed runs; `check` rebuilds them and fails when a page or a chart differs, and when
a chart file under `docs/` is shown by no page. The head-to-head and PIIMB sections of `ACCURACY.md`
are regions drawn from `docs/head-to-head.json` and `docs/piimb.json`.

Usage: python scripts/pages.py [write | check]
"""

from __future__ import annotations

import difflib
import re
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path


# Run by path, sys.path[0] is scripts/, so scripts.docs_pages needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.docs_pages import (
    architecture,
    entities,
    example,
    fitted,
    fixed,
    intervals,
    speed_page,
)
from scripts.head_to_head import piimb, section
from scripts.head_to_head.recorded import HEAD_TO_HEAD, PIIMB, load


REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS = REPO_ROOT / "docs"
PAGES: dict[str, dict[str, Callable[[], str]]] = {
    "ARCHITECTURE.md": {
        "modules": architecture.modules,
        "layers": architecture.layers,
        "libraries": architecture.libraries,
        "data-files": architecture.data_files,
        "scripts": architecture.scripts,
    },
    "how-it-works/numbers.md": {
        "fit-settings": fitted.fit_settings,
        "weights": fitted.weights,
        "weight-sets": fitted.weight_sets,
        "curves": fitted.curves,
        "knots": fitted.knots,
        "kinds": fitted.kinds,
        "fixed": fixed.fixed,
        "bounds": fixed.bounds,
        "collections": fixed.collections,
        "inline": fixed.inline,
        "data": fixed.data,
        "files": fixed.files,
        "sums": example.sums,
        "siblings": example.siblings,
        "interpolation": example.interpolation,
    },
    "how-it-works/accuracy.md": {"intervals": intervals.intervals},
    "reference/entities.md": {
        "entities": entities.entities,
        "provider-keys": entities.provider_keys,
    },
    "ACCURACY.md": {section.REGION: section.region, piimb.REGION: piimb.region},
    "SPEED.md": {
        "measurement": speed_page.measurement,
        "corpus": speed_page.corpus,
        "conditions": speed_page.conditions,
        "runs": speed_page.runs,
        "scaling": speed_page.scaling,
    },
}


def _comparison_chart(path: str) -> str:
    return {**section.charts(load(HEAD_TO_HEAD)), **piimb.charts(load(PIIMB))}[path]


CHARTS: dict[str, Callable[[], str]] = {
    intervals.CHART: intervals.chart,
    fitted.WEIGHTS_CHART: fitted.weights_figure,
    fitted.CURVES_CHART: fitted.curves_figure,
    example.SIBLINGS_CHART: example.siblings_figure,
    **{path: partial(example.sums_figure_of, index) for index, path in example.SUMS_CHARTS.items()},
    speed_page.RUNS_CHART: speed_page.runs_chart,
    speed_page.SCALING_CHART: speed_page.scaling_chart,
    **{path: partial(_comparison_chart, path) for path in (*section.CHARTS, *piimb.CHARTS)},
}
IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+\.svg)\)")
REGION_RE = re.compile(
    r"(?P<open><!-- generated:(?P<name>[a-z-]+) -->\n)(?P<body>.*?)(?P<close><!-- /generated:(?P=name) -->)",
    re.DOTALL,
)


def render(text: str, regions: dict[str, Callable[[], str]]) -> str:
    """Return `text` with each region rebuilt; a region without a builder, or the reverse, exits."""

    found = [match["name"] for match in REGION_RE.finditer(text)]

    if sorted(found) != sorted(regions):
        raise SystemExit(f"regions {sorted(found)} do not match builders {sorted(regions)}")

    return REGION_RE.sub(lambda m: m["open"] + regions[m["name"]]() + "\n" + m["close"], text)


def write() -> int:
    """Rewrite every page whose generated regions are out of date, and every chart."""

    for name, regions in PAGES.items():
        path = DOCS / name
        path.write_text(render(path.read_text(encoding="utf-8"), regions), encoding="utf-8")

    for name, build in CHARTS.items():
        (DOCS / name).write_text(build(), encoding="utf-8")

    return 0


def check() -> int:
    """Fail when a region or chart differs from the shipped files or a chart is shown by no page."""

    stale = 0

    for name, regions in PAGES.items():
        path = DOCS / name
        committed = path.read_text(encoding="utf-8")
        fresh = render(committed, regions)

        if fresh != committed:
            stale += 1
            differences = difflib.unified_diff(
                committed.splitlines(),
                fresh.splitlines(),
                "committed",
                "regenerated",
                n=0,
                lineterm="",
            )
            print("\n".join(list(differences)[:40]), file=sys.stderr)
            print(
                f"regenerating {path} changes it; run `just pages` and commit the result",
                file=sys.stderr,
            )

    for name, build in CHARTS.items():
        path = DOCS / name

        if not path.is_file() or path.read_text(encoding="utf-8") != build():
            stale += 1
            print(
                f"regenerating {path} changes it; run `just pages` and commit the result",
                file=sys.stderr,
            )

    for orphan in _orphans():
        stale += 1
        print(f"{orphan} is shown by no page; delete it or show it on one", file=sys.stderr)

    return 1 if stale else 0


def _orphans() -> list[Path]:
    shown = {
        (page.parent / target).resolve()
        for page in DOCS.rglob("*.md")
        for target in IMAGE_RE.findall(page.read_text(encoding="utf-8"))
    }

    return sorted(chart for chart in DOCS.rglob("*.svg") if chart.resolve() not in shown)


COMMANDS: dict[str, Callable[[], int]] = {"write": write, "check": check}


if __name__ == "__main__":
    args = sys.argv[1:] or ["write"]

    if len(args) != 1 or args[0] not in COMMANDS:
        sys.exit(__doc__)

    sys.exit(COMMANDS[args[0]]())
