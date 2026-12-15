"""No credential shtum detects is committed: fixtures assemble their secrets at test time."""

from __future__ import annotations

from pathlib import Path

from shtum import Finding, Scanner
from shtum.detectors import Credentials, Rules


REPO_ROOT = Path(__file__).resolve().parents[1]
CORPUS = REPO_ROOT / "src" / "shtum" / "detectors" / "rules" / "corpus"
LOCKFILES = {"uv.lock", "site/package-lock.json"}
NOT_SHIPPED = {
    ".git",
    ".venv",
    "__pycache__",
    ".ruff_cache",
    ".pytest_cache",
    "mutants",
    "mutmut-stats.json",
    "dist",
    "node_modules",
    ".astro",
}
GENERIC = "betterleaks:generic-password"
# The generic rule's readings of entity maps and calibration knots: the only findings allowed
NOT_SECRETS = {
    ("scripts/datasets/nemotron.py", GENERIC, "password"),
    ("src/shtum/classify/calibration.toml", GENERIC, None),
    ("tests/test_credentials.py", GENERIC, "<pw>)"),
    ("tests/frozen_calibration.toml", GENERIC, None),
    ("tests/test_names.py", GENERIC, "password"),
    ("tests/test_names.py", GENERIC, "password_hash"),
}
NOT_RANDOM = {"io/shtum/guide/ci/"}


def shipped_texts() -> dict[str, str]:
    """Every UTF-8 text file in the repository outside the vendored corpus, by relative path."""

    texts = {}

    for path in sorted(REPO_ROOT.rglob("*")):
        relative = path.relative_to(REPO_ROOT)

        if not path.is_file() or NOT_SHIPPED & set(relative.parts) or CORPUS in path.parents:
            continue

        try:
            texts[relative.as_posix()] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue

    return texts


def test_no_credential_shtum_detects_is_committed() -> None:
    texts = shipped_texts()
    detectors = (Credentials(), Rules())
    found = {
        path: kept
        for detector in detectors
        for path, findings in zip(texts, detector.detect(list(texts.values())), strict=True)
        if (kept := [f.detector for f in findings if not _not_secret(path, texts[path], f)])
    }

    assert "tests/test_credentials.py" in texts
    assert len(texts) > 30
    assert found == {}


def test_no_random_looking_text_is_committed() -> None:
    texts = {path: text for path, text in shipped_texts().items() if path not in LOCKFILES}
    found = {
        path: [
            text[f.start : f.end]
            for f in findings
            if f.entity == "secret"
            and f.score > 0.2
            and f.special_use is None
            and text[f.start : f.end] not in NOT_RANDOM
        ]
        for (path, text), findings in zip(
            texts.items(),
            Scanner().scan_values(list(texts.values())),
            strict=True,
        )
    }

    assert {path: spans for path, spans in found.items() if spans} == {}


def _not_secret(path: str, text: str, finding: Finding) -> bool:
    return bool(
        {
            (path, finding.detector, text[finding.start : finding.end]),
            (path, finding.detector, None),
        }
        & NOT_SECRETS,
    )
