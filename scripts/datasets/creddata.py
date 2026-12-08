"""Fetch CredData's labelled lines of code and the files they come from."""

from __future__ import annotations

import binascii
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .files import download_file
from .records import Outputs


COMMIT = "86a918283f086baf9ca896a892519cd8462dfe0a"
_CREDDATA_REPOSITORIES = 8


def download(source: Path) -> str:
    """Fetch the pinned archive and each repository's labelled files into `source`.

    Returns the digest of the archive's members.
    """

    source.mkdir(parents=True, exist_ok=True)
    archive = source / "creddata.tar.gz"

    if not archive.is_file():
        download_file(
            f"https://codeload.github.com/Samsung/CredData/tar.gz/{COMMIT}",
            archive,
        )

    snapshot, meta = _creddata_meta(archive)
    rows: dict[str, list[dict[str, str]]] = defaultdict(list)

    for row in meta:
        rows[row["RepoName"]].append(row)

    jobs = [
        (
            repo_id,
            url,
            source / "files" / _creddata_repo(repo_id),
            {r["FileID"] for r in rows[_creddata_repo(repo_id)]},
        )
        for repo_id, url in sorted(snapshot.items())
    ]

    with ThreadPoolExecutor(_CREDDATA_REPOSITORIES) as pool:
        missing = [url for url in pool.map(lambda job: _creddata_files(*job), jobs) if url]

    (source / "missing.txt").write_text(
        "".join(f"{url}\n" for url in sorted(missing)),
        encoding="utf-8",
    )
    digest = hashlib.sha256()

    for name, data in sorted(_creddata_members(archive).items()):
        digest.update(f"{name}:{hashlib.sha256(data).hexdigest()}\n".encode())

    return digest.hexdigest()


def convert(source: Path) -> tuple[Outputs, dict[str, object]]:
    """Convert the labelled rows into code lines, each with truth, categories and marked value."""

    _, meta = _creddata_meta(source / "creddata.tar.gz")
    lines: list[dict[str, Any]] = []
    left_out = 0
    texts: dict[Path, list[str] | None] = {}

    for row in meta:
        path = source / "files" / row["RepoName"] / row["FileID"]

        if path not in texts:
            texts[path] = (
                path.read_bytes()
                .decode("utf-8", "replace")
                .replace("\r\n", "\n")
                .replace("\r", "\n")
                .split("\n")
                if path.is_file()
                else None
            )

        content = texts[path]
        first, last = int(row["LineStart"]), int(row["LineEnd"])

        if content is None or last > len(content):
            left_out += 1
            continue

        start, end = int(row["ValueStart"] or -1), int(row["ValueEnd"] or -1)
        single = first == last and 0 <= start < end
        lines.append(
            {
                "text": "\n".join(content[first - 1 : last]),
                "truth": row["GroundTruth"] == "T",
                "categories": row["Category"].split(":"),
                "start": start if single else None,
                "end": end if single else None,
            },
        )

    missing = (source / "missing.txt").read_text(encoding="utf-8").split()
    conversion = {
        "labels": "reviewed by people at the dataset's maintainers; T true, F and X false",
        "categories": "the CredSweeper rules a row names, split at `:`",
        "values": "as committed upstream; the dataset's own obfuscation step is not applied",
        "missing_repositories": missing,
        "left_out": f"{left_out} rows whose file could not be fetched",
    }

    return {"lines": lines}, conversion


def _creddata_meta(archive: Path) -> tuple[dict[str, str], list[dict[str, str]]]:
    members = _creddata_members(archive)
    snapshot = json.loads(members.pop("snapshot.json"))
    meta = [
        row
        for name, data in sorted(members.items())
        for row in csv.DictReader(io.StringIO(data.decode("utf-8")))
    ]

    return snapshot, meta


def _creddata_members(archive: Path) -> dict[str, bytes]:
    found = {}

    with tarfile.open(archive) as tar:
        for member in tar.getmembers():
            parts = member.name.split("/")

            if member.isfile() and (
                parts[1:] == ["snapshot.json"]
                or (len(parts) == 3 and parts[1] == "meta" and parts[2].endswith(".csv"))
            ):
                extracted = tar.extractfile(member)
                assert extracted is not None, member.name
                found["/".join(parts[1:])] = extracted.read()

    return found


def _creddata_repo(repo_id: str) -> str:
    return f"{binascii.crc32(binascii.unhexlify(repo_id)):08x}"


def _creddata_files(repo_id: str, url: str, target: Path, needed: set[str]) -> str | None:
    done = target / ".fetched"

    if done.is_file():
        return None

    with tempfile.TemporaryDirectory() as work:

        def git(*argv: str) -> bytes:
            return subprocess.run(
                ["git", "-C", work, "-c", "gc.auto=0", "-c", "maintenance.auto=false", *argv],
                check=True,
                capture_output=True,
                env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"},
            ).stdout

        try:
            git("init", "-q")
            git("fetch", "-q", "--depth", "1", "--filter=blob:none", url, repo_id[:40])
        except subprocess.CalledProcessError:
            return url

        paths = {}

        for entry in filter(None, git("ls-tree", "-r", "-z", "FETCH_HEAD").split(b"\0")):
            header, raw = entry.split(b"\t", 1)
            mode, kind, _ = header.split()
            name = os.fsdecode(raw)
            file_id = hashlib.sha256(raw).hexdigest()[:8]

            if (
                kind == b"blob"
                and mode != b"120000"
                and not name.endswith(".xml")
                and file_id in needed
            ):
                paths[file_id] = name

        if paths:
            git("checkout", "-q", "FETCH_HEAD", "--", *paths.values())

        target.mkdir(parents=True, exist_ok=True)

        for file_id, name in paths.items():
            shutil.copyfile(Path(work) / name, target / file_id)

    done.touch()

    return None
