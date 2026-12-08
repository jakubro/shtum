"""The `shtum` command: report the sensitive data in files, before they are shared or in CI."""

from __future__ import annotations

import math
import os
import sys
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from typing import Any

import rich_click as click
from click.exceptions import Exit

from ._allow import ALLOW_FILE, accepted, allow_entries
from ._files import find_files, find_targets, why_unread
from ._masking import redacted
from ._paths import shown
from ._progress import progress
from ._report import report, write
from ._sarif import sarif
from ._scanning import outcomes
from .. import __version__
from ..scanner import Scanner


__all__ = ["main"]

click.rich_click.TEXT_MARKUP = "markdown"

_THRESHOLD = 0.5
_FOUND, _CLEAN, _FAILED = 1, 0, 2


class _RootGroup(click.RichGroup):
    def invoke(self, ctx: click.Context) -> Any:
        try:
            return super().invoke(ctx)
        except (click.ClickException, click.Abort, Exit):
            raise
        except Exception as error:
            if ctx.meta["debug"]:
                raise

            text = str(error) or type(error).__name__

            if (scanner := ctx.meta.get("scanner")) is not None:
                try:
                    text = redacted(scanner, text)
                except Exception:  # noqa: BLE001 - a failed mask leaves only the type safe to print
                    text = type(error).__name__

            write(sys.stderr, f"shtum: error: {text}\n")
            ctx.exit(_FAILED)


class _Score(click.FloatRange):
    name = "score"

    def __init__(self) -> None:
        super().__init__(0, 1)

    def convert(self, value: Any, param: click.Parameter | None, ctx: click.Context | None) -> Any:
        score = super().convert(value, param, ctx)

        if math.isnan(score):
            self.fail(f"{value!r} is not a valid score.", param, ctx)

        return score


def _usable_cpus() -> int:
    return len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1


@click.group(
    name="shtum",
    cls=_RootGroup,
    context_settings={"help_option_names": ["-h", "--help"]},
)
@click.version_option(__version__, prog_name="shtum")
@click.option("--debug", is_flag=True, default=False, help="Print full tracebacks on error.")
@click.pass_context
def group(ctx: click.Context, debug: bool) -> None:
    """Find personal data and credentials in files.

    shtum reports where files hold sensitive data and how sure it is, and never prints a value:
    each item shows where it is, the entity it holds, its score and, for a value, a masked
    excerpt.

    **Terms:**

    - **entity**: the kind of data an item holds, as `email_address` or `github_pat`.
    - **score**: how sure shtum is, from 0 to 1.
    - **threshold**: the lowest score that counts, set by `--threshold`.
    - **status**: `counted` for an item at or above the threshold that fails the run,
      `accepted` for one the allow file accepts, `reported` for one whose value a standard
      reserves or a vendor publishes for testing.
    - **allow file**: `.shtum-allow`, or the file `--allow` names, listing the items to accept.

    **Typical workflow:**

    - `shtum scan .`: report what the working folder holds
    - add the items that are no leak to `.shtum-allow`, then scan again
    - `shtum scan . --format sarif > shtum.sarif`: write the report a CI can annotate with

    **Exit codes:**

    - `0`: nothing counts
    - `1`: an item at or above the threshold counts
    - `2`: a usage error, an unexpected error, a path named that does not exist, a file that
      cannot be read, or a path named that gives no file to scan

    Run `shtum scan --help` for the command's arguments, options and examples.
    """

    ctx.meta["debug"] = debug


@group.command("scan")
@click.argument(
    "paths",
    nargs=-1,
    required=True,
    type=click.Path(path_type=Path),
    metavar="PATH...",
)
@click.option(
    "--threshold",
    type=_Score(),
    default=_THRESHOLD,
    show_default=True,
    metavar="SCORE",
    help=(
        "The lowest score that counts. A field's verdict scores 0.5 at least, so a lower "
        "threshold changes only what scores lower: a weaker leak in a field, a finding in a "
        "text file and one in a field name."
    ),
)
@click.option(
    "--allow",
    type=click.Path(path_type=Path),
    help=(
        f"A file of lines of `glob` or `glob:field` to accept; `#` starts a comment only as a "
        f"line's first non-blank character. Default: `{ALLOW_FILE}`, when present."
    ),
)
@click.option(
    "--format",
    "fmt",
    type=click.Choice(["text", "sarif"]),
    default="text",
    show_default=True,
    help="Output format. SARIF 2.1.0 is for a CI to annotate.",
)
@click.option(
    "--workers",
    type=click.IntRange(min=1),
    default=_usable_cpus,
    show_default="the CPUs usable",
    metavar="N",
    help=(
        "Files read at once, in as many processes. 1 reads them in this process; the report is "
        "the same either way."
    ),
)
@click.option(
    "-q",
    "--quiet",
    is_flag=True,
    default=False,
    help="Silence the progress on stderr. Warnings and problems are still printed.",
)
@click.pass_context
def scan_command(
    ctx: click.Context,
    paths: tuple[Path, ...],
    threshold: float,
    allow: Path | None,
    fmt: str,
    workers: int,
    quiet: bool,
) -> None:
    """Report the sensitive data in files.

    Reads each file named and every file under each folder named, recursively. A CSV, TSV,
    Parquet, JSON, JSON Lines, YAML, TOML, `.env`, INI, `.properties`, SQL dump, XLSX or XML
    file gives one verdict per field, each entity some of a field's values hold beyond its
    verdict, and a field name that holds a finding; a notebook or any other text file gives
    each finding with its line and column; archive members are read alike. A binary file is
    skipped. A folder named is read even when git ignores it. A value a standard reserves or a
    vendor publishes for testing is reported, never counted.

    Nothing is printed until every file is scanned. Then the report goes to stdout and each
    warning and problem to stderr, masked so that an error never prints a value. On a terminal
    the report is a table and a progress bar shows on stderr; piped, the report is plain text,
    one item per line, and stderr holds warnings and problems alone.

    **Arguments:**

    - `PATH`: a file or a directory, at least one

    **Exit codes:**

    - `0`: nothing counts
    - `1`: an item at or above the threshold counts, neither accepted nor reported
    - `2`: a path named does not exist, a file cannot be read, or a path named gives no file
      to scan - a folder holding none, one that cannot be looked into, or files that are all
      binary. It wins over `1`, and each such path is named on stderr with why

    **Examples:**

    - `shtum scan .`: every file under the working folder
    - `shtum scan exports data.csv --threshold 0.8`: count only what scores 0.8 or more
    - `shtum scan src --format sarif > shtum.sarif`: the report as SARIF
    - `shtum scan . --allow ci/allow.txt --quiet`: a CI run with its own allow file
    """

    problems: list[str] = []
    notes: list[str] = []

    try:
        allowed = allow_entries(allow)
    except (OSError, ValueError) as error:
        write(sys.stderr, f"shtum: cannot read the allow file: {error}\n")
        ctx.exit(_FAILED)

    scanner = Scanner()
    ctx.meta["scanner"] = scanner
    items = []
    scanned = skipped = 0
    targets = find_targets(paths, problems)
    read: set[int] = set()
    failed: set[int] = set()
    files = find_files(targets, notes)

    try:
        with progress(len(files), quiet) as advance:
            for (_, origins), (found, problem) in zip(
                files,
                outcomes(scanner, [path for path, _ in files], threshold, workers),
                strict=True,
            ):
                if problem is not None:
                    problems.append(problem)
                    failed |= origins
                elif found is None:
                    skipped += 1
                else:
                    scanned += 1
                    read |= origins
                    items += [accepted(item, allowed) for item in found]

                advance()
    except BrokenProcessPool:
        write(sys.stderr, "shtum: a worker process died; run again with --workers 1\n")
        ctx.exit(_FAILED)

    problems += [
        redacted(scanner, f"{shown(entry.path)}: nothing scanned: {why_unread(entry)}")
        for index, entry in enumerate(targets)
        if index not in read | failed
    ]

    if fmt == "sarif":
        write(sys.stdout, sarif(items, sys.stdout.encoding or "utf-8"))
    else:
        write(sys.stdout, report(items, scanned, skipped, threshold))

    for note in notes:
        write(sys.stderr, f"shtum: warning: {note}\n")

    for problem in problems:
        write(sys.stderr, f"shtum: {problem}\n")

    if problems:
        ctx.exit(_FAILED)

    ctx.exit(_FOUND if any(item.counted for item in items) else _CLEAN)


def main(argv: list[str] | None = None) -> int:
    """Run `shtum` with `argv` and return its exit code: 0 clean, 1 found, 2 failed."""

    try:
        group.main(args=sys.argv[1:] if argv is None else argv, prog_name="shtum")
    except SystemExit as exited:
        return int(exited.code or 0)
