"""The `shtum trust` command: record a config as trusted, or remove its record."""

from __future__ import annotations

import sys
from pathlib import Path

import rich_click as click

from ._exit import FAILED
from ._masking import redacted
from ._paths import nearby
from ._report import write
from ._search import nearest
from ._trust import fingerprint, revoke, trust
from ..scanner import Scanner
from ..scanner._config import CONFIG_FILE, Config, parse


__all__ = ["trust_command"]

_UNCHECKED = (
    "not checked until `shtum scan` builds the scanner, since checking them runs code: that each "
    "module:Class imports, that each constructor takes its keys, that each extra and model is "
    "installed, and that each entity a detector reports is declared"
)


@click.command("trust")
@click.argument("file", required=False, type=click.Path(path_type=Path), metavar="[FILE]")
@click.option(
    "--revoke",
    "revoking",
    is_flag=True,
    default=False,
    help="Remove the trust record of the config, so a run that finds it refuses again.",
)
@click.pass_context
def trust_command(ctx: click.Context, file: Path | None, revoking: bool) -> None:
    """Trust a config, so `shtum scan` reads it where it finds it.

    A `.shtum.toml` that `shtum scan` finds above the files it scans names detectors by import path,
    and importing one runs its code. `shtum scan` reads a config it finds only while its path and
    the SHA-256 of its bytes are the ones recorded here, and otherwise refuses.
    `shtum trust` checks the config, records both under `$XDG_STATE_HOME/shtum`
    (`~/.local/state/shtum` when that is unset) and prints what the config runs. Nothing is recorded
    for an invalid config. Trust checks what the file states - keys, types, language codes, pack
    files and entity parents - and runs none of its code: whether each `module:Class` imports, each
    constructor takes its keys, each extra and model is installed and each reported entity is
    declared is checked when `shtum scan` builds the scanner, every problem listed in one pass.
    Trust covers the file's bytes alone, not the pack files, the allow file, the model or the code
    it names; trust again after editing it.

    **Arguments:**

    - `FILE`: a `.shtum.toml` to trust; default: the nearest one in the working folder or above it

    **Exit codes:**

    - `0`: the config is trusted, or its trust is removed
    - `2`: no config was found, `FILE` is not named `.shtum.toml`, or the config cannot be read or
      is invalid

    **Examples:**

    - `shtum trust`: review what the nearest `.shtum.toml` runs, and trust it
    - `shtum trust ../service/.shtum.toml`: trust the config of another folder
    - `shtum trust --revoke`: remove the nearest config's trust
    """

    path = file if file is not None else nearest(CONFIG_FILE, Path.cwd())

    try:
        if path is None:
            raise FileNotFoundError(f"no {CONFIG_FILE} in the working folder or above it")

        if revoking:
            write(sys.stdout, _revoked(path))

            return

        if path.name != CONFIG_FILE:
            raise ValueError(
                f"{nearby(path)}: only a file named {CONFIG_FILE} is ever found by `shtum scan`, "
                "so a record for it would never be read; pass it to `shtum scan --config` instead",
            )

        data = path.read_bytes()
        config = parse(data, Path(nearby(path)))
    except (OSError, ValueError) as error:
        scanner = ctx.meta.get("scanner") or Scanner()

        for line in [*str(error).splitlines(), _UNCHECKED]:
            write(sys.stderr, f"shtum: {redacted(scanner, line)}\n")

        ctx.exit(FAILED)

    trust(path, data)
    write(sys.stdout, _described(config, fingerprint(data)))


def _revoked(path: Path) -> str:
    shown = nearby(path)

    return f"revoked {shown}\n" if revoke(path) else f"{shown} was not trusted\n"


def _described(config: Config, digest: str) -> str:
    detectors = ", ".join(["built-in", *(spec.use for spec in config.detectors)])
    lines = [f"trusted {nearby(config.source)} (sha256 {digest})", f"  detectors: {detectors}"]

    if (adjudicator := config.adjudicator) is not None:
        url = adjudicator.options.get("url")
        lines.append(f"  adjudicator: {adjudicator.use}" + (f" at {url}" if url else ""))

    chosen = [
        *([f"threshold {config.threshold}"] if config.threshold is not None else []),
        *([f"allow {nearby(config.allow)}"] if config.allow is not None else []),
        f"language {' '.join(nearby(p) if isinstance(p, Path) else p for p in config.language)}",
        *(
            [
                f"{len(config.entities)} entit{'y' if len(config.entities) == 1 else 'ies'} of its own",
            ]
            if config.entities
            else []
        ),
    ]
    lines.append(f"  {', '.join(chosen)}")

    if config.detectors or config.adjudicator is not None:
        lines.append(f"  {_UNCHECKED}")

    return "\n".join(lines) + "\n"
