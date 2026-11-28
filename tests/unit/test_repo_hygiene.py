"""CLAUDE.md §2.4 / Phase 1 spec U1: what must never be committed is ignored; the fixtures are not."""

import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _ignored(path: str) -> bool:
    result = subprocess.run(["git", "check-ignore", "-q", path], cwd=REPO, check=False)
    return result.returncode == 0


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        "data/x.sqlite",
        "a.pdf",
        "phase0-copy/x.pdf",
        "ledger.jsonl",
        "docs/mockups/pages/x.png",
        "runs/x.json",
        "traces/r/s.jsonl",
        ".venv/x",
        "backlog.sqlite-wal",
    ],
)
def test_never_committed_paths_are_ignored(path: str) -> None:
    assert _ignored(path), f"{path} must be git-ignored"


@pytest.mark.parametrize(
    "path",
    ["tests/fixtures/dev_drafts.json", "tests/data/test_x.py", "eval/SEALS.md", ".env.example"],
)
def test_committed_paths_are_not_ignored(path: str) -> None:
    assert not _ignored(path), f"{path} must not be git-ignored"
