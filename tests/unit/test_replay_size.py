"""The committed replay (Phase 4 U1, 07 tree, TRD §6): every file < 10 MB, total < 150 MB, and the files the
site needs are there. No gzip: GitHub Pages compresses in transfer (Bhargavi, Nov 30)."""

from pathlib import Path

import pytest

REPLAY = Path(__file__).parents[2] / "web" / "public" / "replay"
FILE_LIMIT = 10 * 1024 * 1024
TOTAL_LIMIT = 150 * 1024 * 1024


@pytest.mark.skipif(not (REPLAY / "run.json").is_file(), reason="no replay exported in this checkout")
def test_committed_replay_fits_github_pages() -> None:
    files = [p for p in REPLAY.rglob("*") if p.is_file()]
    big = [(str(p.relative_to(REPLAY)), p.stat().st_size) for p in files if p.stat().st_size >= FILE_LIMIT]
    assert big == [], f"replay files of 10 MB or more: {big}"
    total = sum(p.stat().st_size for p in files)
    assert total < TOTAL_LIMIT, f"replay is {total / 1e6:.1f} MB (limit 150 MB)"
    for name in ("run.json", "events.jsonl", "queue.json", "pages.txt"):
        assert (REPLAY / name).is_file(), name
