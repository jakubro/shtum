"""Write the generated regions of the documentation pages, or check them against the shipped files.

A region is the text between `<!-- generated:NAME -->` and `<!-- /generated:NAME -->` in a page:
the numbers page, the entities page and the accuracy-reading page each hold some. `write`
rebuilds every region from the fitted files, the constants in the code and a live run of the worked
examples; `check` rebuilds them and fails when a page differs.

Usage: python scripts/pages.py [write | check]
"""

from __future__ import annotations

import difflib
import re
import sys
from collections.abc import Callable
from pathlib import Path


# Run by path, sys.path[0] is scripts/, so scripts.docs_pages needs the root on the path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.docs_pages import entities, example, fitted, fixed, intervals


REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS = REPO_ROOT / "docs"
PAGES: dict[str, dict[str, Callable[[], str]]] = {
    "how-it-works/numbers.md": {
        "fit-settings": fitted.fit_settings,
        "weights": fitted.weights,
        "weight-sets": fitted.weight_sets,
        "curves": fitted.curves,
        "knots": fitted.knots,
        "kinds": fitted.kinds,
        "fixed": fixed.fixed,
        "bounds": fixed.bounds,
        "sums": example.sums,
        "siblings": example.siblings,
        "interpolation": example.interpolation,
    },
    "how-it-works/accuracy.md": {"intervals": intervals.intervals},
    "reference/entities.md": {
        "entities": entities.entities,
        "provider-keys": entities.provider_keys,
    },
}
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
    """Rewrite every page whose generated regions are out of date."""

    for name, regions in PAGES.items():
        path = DOCS / name
        path.write_text(render(path.read_text(encoding="utf-8"), regions), encoding="utf-8")

    return 0


def check() -> int:
    """Fail when a page's generated regions differ from what the shipped files give."""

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

    return 1 if stale else 0


COMMANDS: dict[str, Callable[[], int]] = {"write": write, "check": check}


if __name__ == "__main__":
    args = sys.argv[1:] or ["write"]

    if len(args) != 1 or args[0] not in COMMANDS:
        sys.exit(__doc__)

    sys.exit(COMMANDS[args[0]]())
