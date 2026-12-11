"""Which config a run reads, and whether it is trusted: discovery, fingerprint, trust record."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path
from typing import Literal

from ._paths import path_mode
from ..scanner._config import CONFIG_FILE


__all__ = ["Standing", "discover", "revoke", "standing", "state_directory", "trust"]

Standing = Literal["trusted", "changed", "untrusted"]


def discover() -> Path | None:
    """Return the nearest `.shtum.toml` in the working folder or above it, else None."""

    here = Path.cwd()

    for folder in (here, *here.parents):
        if stat.S_ISREG(path_mode(folder / CONFIG_FILE)):
            return folder / CONFIG_FILE

    return None


def standing(path: Path, data: bytes) -> Standing:
    """Return whether the config `data` read at `path` is the one trusted there."""

    record = _recorded(path)

    if record is None:
        return "untrusted"

    return "trusted" if record.get("sha256") == fingerprint(data) else "changed"


def fingerprint(data: bytes) -> str:
    """Return the SHA-256 of a config's bytes, as hex."""

    return hashlib.sha256(data).hexdigest()


def trust(path: Path, data: bytes) -> None:
    """Record that the config `data` read at `path` is trusted, replacing an earlier record."""

    file = _record_file(path)
    file.parent.mkdir(parents=True, exist_ok=True)
    pending = file.with_suffix(".pending")
    pending.write_text(
        json.dumps({"path": str(path.resolve()), "sha256": fingerprint(data)}),
        encoding="utf-8",
    )
    os.replace(pending, file)


def revoke(path: Path) -> bool:
    """Remove the trust record of `path`; return whether there was one."""

    try:
        _record_file(path).unlink()
    except FileNotFoundError:
        return False

    return True


def state_directory() -> Path:
    """Return shtum's state folder: `$XDG_STATE_HOME/shtum`, else `~/.local/state/shtum`."""

    state = os.environ.get("XDG_STATE_HOME")

    return (Path(state) if state else Path.home() / ".local" / "state") / "shtum"


def _record_file(path: Path) -> Path:
    key = hashlib.sha256(os.fsencode(path.resolve())).hexdigest()

    return state_directory() / "trusted" / f"{key}.json"


def _recorded(path: Path) -> dict[str, object] | None:
    try:
        record = json.loads(_record_file(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return None

    if not isinstance(record, dict) or record.get("path") != str(path.resolve()):
        return None

    return record
