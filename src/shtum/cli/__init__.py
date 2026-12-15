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

from ._allow import ALLOW_FILE, accepted, allow_entries, locate, rebase
from ._exit import CLEAN, FAILED, FOUND
from ._files import find_files, find_targets, why_unread
from ._masking import redacted, refused
from ._memory import available_memory
from ._paths import shown
from ._progress import progress
from ._report import report, write
from ._sarif import sarif
from ._scanning import outcomes
from ._setup import default_workers, footnotes, prepare
from ._trust_command import trust_command
from .. import __version__
from ..scanner import Scanner
from ..scanner._config import CONFIG_FILE


__all__ = ["main"]

click.rich_click.TEXT_MARKUP = "markdown"

_THRESHOLD = 0.5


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
            ctx.exit(FAILED)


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

    - **config**: a `.shtum.toml` choosing the detectors, languages, entities, threshold and allow
      file a scan uses; `shtum scan` finds the nearest one above the paths it scans, and reads it
      only once `shtum trust` has recorded it.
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
    - `shtum trust`: review what a `.shtum.toml` runs, then trust it so scans read it

    **Exit codes:**

    - `0`: nothing counts
    - `1`: an item at or above the threshold counts
    - `2`: a usage error, an unexpected error, a path named that does not exist, a file that
      cannot be read, a path named that gives no file to scan, or a config that is not trusted,
      cannot be read or is invalid

    Run `shtum scan --help` for the command's arguments, options and examples, and
    `shtum trust --help` for how a config is trusted.
    """

    ctx.meta["debug"] = debug
    ctx.meta["scanner"] = Scanner()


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
    default=None,
    show_default=f"{_THRESHOLD}, or the config's",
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
        f"line's first non-blank character. Globs match paths relative to the working folder. "
        f"Default: the config's `allow`, else `{ALLOW_FILE}` beside the config, or without one the "
        "nearest above the paths scanned, or in the working folder with `--no-config`, when "
        "present; its globs then match paths relative to its folder."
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
    default=None,
    show_default="the CPUs usable; with the config's ner, a quarter of them or what memory holds",
    metavar="N",
    help=(
        "Files read at once, in as many processes. 1 reads them in this process; the report is "
        "the same either way."
    ),
)
@click.option(
    "--config",
    "config_file",
    type=click.Path(path_type=Path),
    metavar="FILE",
    help="Read exactly this config, trusted or not, instead of discovering one.",
)
@click.option(
    "--no-config",
    is_flag=True,
    default=False,
    help=f"Ignore any `{CONFIG_FILE}`: the built-in detectors and the flags alone.",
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
    threshold: float | None,
    allow: Path | None,
    fmt: str,
    config_file: Path | None,
    no_config: bool,
    workers: int | None,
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

    The built-in detectors run in English unless a config adds more: the nearest `.shtum.toml`
    above the paths named - a folder from itself, a file from its folder, wherever the scan is
    started - read only while `shtum trust` has recorded its path and bytes, otherwise the scan
    refuses before reading any file. Paths reaching different configs, or some a config and some
    none, are refused the same way: pass `--config FILE`, `--no-config`, or run once per config.
    `--config FILE` reads exactly that file with no record needed, and `--no-config` reads none.
    An invalid config is refused with every problem in one pass, each naming the file and the key,
    those found by building its detectors included.

    The allow file's globs match paths relative to the config's folder, or without a config to
    the folder of the `.shtum-allow` found the same way, and paths reaching different ones are
    refused; a file `--allow` names matches relative to the working folder.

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
      binary. It wins over `1`, and each such path is named on stderr with why. Before any file
      is read: paths reaching different configs or allow files, a config found that is not
      trusted or changed since it was trusted, or a config that cannot be read, is invalid, or
      names a missing extra or model

    **Examples:**

    - `shtum scan .`: every file under the working folder
    - `shtum scan exports data.csv --threshold 0.8`: count only what scores 0.8 or more
    - `shtum scan src --format sarif > shtum.sarif`: the report as SARIF
    - `shtum scan . --allow ci/allow.txt --quiet`: a CI run with its own allow file
    - `shtum scan . --config .shtum.toml`: a CI run reading the repository's config, untrusted
    """

    if config_file is not None and no_config:
        raise click.UsageError("--config and --no-config cannot be used together", ctx)

    problems: list[str] = []
    notes: list[str] = []
    targets = find_targets(paths, problems)

    try:
        setup = prepare(config_file, no_config, targets)
        where = locate(allow, setup.config, no_config, targets)
    except (OSError, ValueError, ImportError) as error:
        write(sys.stderr, refused(ctx.meta["scanner"], error))
        ctx.exit(FAILED)

    config = setup.config

    if threshold is None:
        threshold = config.threshold if config and config.threshold is not None else _THRESHOLD

    try:
        allowed = allow_entries(where.file)
    except (OSError, ValueError) as error:
        write(sys.stderr, f"shtum: cannot read the allow file: {error}\n")
        ctx.exit(FAILED)

    workers = workers or default_workers(config, _usable_cpus(), available_memory())
    scanner, counter, added = setup.built
    ctx.meta["scanner"] = scanner
    asked = unanswered = 0
    items = []
    scanned = skipped = 0
    read: set[int] = set()
    failed: set[int] = set()
    files = find_files(targets, notes)

    try:
        with progress(len(files), quiet) as advance:
            for (file, origins), outcome in zip(
                files,
                outcomes(
                    scanner,
                    counter,
                    config,
                    [path for path, _ in files],
                    threshold,
                    workers,
                ),
                strict=True,
            ):
                if outcome.problem is not None:
                    problems.append(outcome.problem)
                    failed |= origins
                elif outcome.items is None:
                    skipped += 1
                else:
                    scanned += 1
                    read |= origins
                    rebased = rebase(file, where.base)
                    items += [accepted(item, allowed, rebased) for item in outcome.items]

                asked += outcome.asked
                unanswered += outcome.unanswered
                notes += [text for text in outcome.warnings if text not in notes]
                advance()
    except BrokenProcessPool:
        write(sys.stderr, "shtum: a worker process died; run again with --workers 1\n")
        ctx.exit(FAILED)

    problems += [
        redacted(scanner, f"{shown(entry.path)}: nothing scanned: {why_unread(entry)}")
        for index, entry in enumerate(targets)
        if index not in read | failed
    ]

    if fmt == "sarif":
        write(
            sys.stdout,
            sarif(
                items,
                sys.stdout.encoding or "utf-8",
                added,
                counter and counter.adjudicator,
            ),
        )
    else:
        notes_of_run = footnotes(setup, asked, unanswered)
        write(sys.stdout, report(items, scanned, skipped, threshold, notes_of_run))

    for note in notes:
        write(sys.stderr, f"shtum: warning: {note}\n")

    for problem in problems:
        write(sys.stderr, f"shtum: {problem}\n")

    if problems:
        ctx.exit(FAILED)

    ctx.exit(FOUND if any(item.counted for item in items) else CLEAN)


group.add_command(trust_command)


def main(argv: list[str] | None = None) -> int:
    """Run `shtum` with `argv` and return its exit code: 0 clean, 1 found, 2 failed."""

    try:
        group.main(args=sys.argv[1:] if argv is None else argv, prog_name="shtum")
    except SystemExit as exited:
        return int(exited.code or 0)
