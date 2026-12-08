"""The tools `tests/eval/compared.toml` pins: what is installed, and the pinned downloads."""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import urllib.request
from importlib import metadata
from pathlib import Path


PINS = Path(__file__).resolve().parents[2] / "tests" / "eval" / "compared.toml"


def install(target: Path) -> None:
    """Install the pinned packages into this environment and the pinned scanners into `target`."""

    pins = tomllib.loads(PINS.read_text(encoding="utf-8"))
    packages = {name: pin for name, pin in pins["python"].items() if isinstance(pin, str)}
    model = pins["python"]["en_core_web_lg"]
    target.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as work:
        wheel = fetched(model["url"], model["sha256"], Path(work))
        specs = [f"{name}=={version}" for name, version in packages.items()]
        subprocess.run(
            ["uv", "pip", "install", "--python", sys.executable, *specs, str(wheel)],
            check=True,
        )

        for name, binary in pins["binaries"].items():
            with tarfile.open(fetched(binary["url"], binary["sha256"], Path(work))) as archive:
                archive.extract(name, target, filter="data")

            (target / name).chmod(0o755)


def required_pins() -> dict[str, str]:
    """Return each pinned tool's version, refusing when an installed tool is at another one."""

    pins = tomllib.loads(PINS.read_text(encoding="utf-8"))
    wanted = {
        name: pin if isinstance(pin, str) else pin["version"]
        for name, pin in pins["python"].items()
    }
    found = {name: metadata.version(name) for name in wanted}

    for name, binary in pins["binaries"].items():
        wanted[name] = binary["version"]
        done = subprocess.run([name, "version"], capture_output=True, text=True, check=True)
        found[name] = done.stdout.strip().removeprefix("v")

    if moved := sorted(name for name in wanted if found[name] != wanted[name]):
        shown = ", ".join(f"{name} {found[name]} (pinned {wanted[name]})" for name in moved)
        message = f"installed tools differ from their pins: {shown}"

        raise SystemExit(message)

    return wanted


def fetched(url: str, sha256: str, directory: Path) -> Path:
    """Download `url` into `directory`, refusing a file that is not the pinned `sha256`."""

    target = directory / url.rsplit("/", 1)[-1]

    with urllib.request.urlopen(url, timeout=120) as response, target.open("wb") as handle:
        digest = hashlib.sha256()

        while chunk := response.read(1 << 20):
            digest.update(chunk)
            handle.write(chunk)

    if digest.hexdigest() != sha256:
        message = f"{url}: sha256 {digest.hexdigest()} is not the pinned {sha256}"

        raise SystemExit(message)

    return target
