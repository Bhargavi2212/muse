"""Phase 1 spec U2: research/phase0 is a faithful copy of the Phase 0 scripts.

The only allowed edit is the disclosure block in run_phase0.py `download()` (GATES Nov 28 §10), fenced by
DISCLOSURE_START / DISCLOSURE_END. Line endings are normalised (git stores LF; Phase 0 files are CRLF).
"""

import os
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
RESEARCH = REPO / "research" / "phase0"
PHASE0 = Path(os.environ.get("PHASE0_DIR") or REPO.parent / "phase0")
DISCLOSURE_START = "# --- DISCLOSURE (added Nov 28, GATES Nov 28 §10) ---"
DISCLOSURE_END = "# --- END DISCLOSURE ---"

COPIES = {
    "run_phase0.py": "run_phase0.py",
    "agent_phase0.py": "agent_phase0.py",
    "planted_errors.py": "planted_errors.py",
    "cc_collect.py": "cc_collect.py",
    "summary.md": "summary.md",
    "lenient_nov26/run_phase0.backup_before_strict.py": "runs/run_phase0.backup_before_strict.py",
    "lenient_nov26/summary_lenient_nov26.md": "runs/summary_lenient_nov26.md",
}

pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(not PHASE0.is_dir(), reason=f"PHASE0_DIR not found at {PHASE0}"),
]


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")


def _without_disclosure(lines: list[str]) -> list[str]:
    start = next(i for i, ln in enumerate(lines) if ln.strip() == DISCLOSURE_START)
    end = next(i for i, ln in enumerate(lines) if ln.strip() == DISCLOSURE_END)
    return lines[:start] + lines[end + 1 :]


@pytest.mark.parametrize(("copy", "original"), COPIES.items())
def test_copy_matches_phase0(copy: str, original: str) -> None:
    got, want = _lines(RESEARCH / copy), _lines(PHASE0 / original)
    if copy == "run_phase0.py":
        got = _without_disclosure(got)
    assert got == want


def test_disclosure_sits_at_the_top_of_download() -> None:
    lines = _lines(RESEARCH / "run_phase0.py")
    i = next(i for i, ln in enumerate(lines) if ln.startswith("def download("))
    assert lines[i + 1].strip() == DISCLOSURE_START
    block = "\n".join(lines[i + 1 : i + 8])
    assert "blocked" in block and "by hand" in block


def test_no_data_was_copied() -> None:
    copied = {
        p.relative_to(RESEARCH).as_posix()
        for p in RESEARCH.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    assert copied == set(COPIES)
