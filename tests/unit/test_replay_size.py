"""The committed replay (Phase 4 U1 + U6b, 07 tree, TRD §6): every file < 10 MB, total < 150 MB, the files the
site needs are there for every run in index.json, renders for at most 75 listed sheets, and no cross-vendor
renders, lines or traces (02 §5). No gzip: GitHub Pages compresses in transfer (Bhargavi, Nov 30)."""

import json
from pathlib import Path

import pytest

REPLAY = Path(__file__).parents[2] / "web" / "public" / "replay"
FILE_LIMIT = 10 * 1024 * 1024
TOTAL_LIMIT = 150 * 1024 * 1024
RENDER_LIMIT = 75  # listed sheets with page renders, all runs together (02 §5)


@pytest.mark.skipif(not (REPLAY / "index.json").is_file(), reason="no replay exported in this checkout")
def test_committed_replay_fits_github_pages() -> None:
    files = [p for p in REPLAY.rglob("*") if p.is_file()]
    big = [(str(p.relative_to(REPLAY)), p.stat().st_size) for p in files if p.stat().st_size >= FILE_LIMIT]
    assert big == [], f"replay files of 10 MB or more: {big}"
    total = sum(p.stat().st_size for p in files)
    assert total < TOTAL_LIMIT, f"replay is {total / 1e6:.1f} MB (limit 150 MB)"

    index = json.loads((REPLAY / "index.json").read_text(encoding="utf-8"))
    ids = [r["id"] for r in index["runs"]]
    assert index["default"] in ids
    assert sorted(p.name for p in (REPLAY / "runs").iterdir()) == sorted(ids)  # no run outside the index
    rendered = 0
    for entry in index["runs"]:
        run_dir = REPLAY / "runs" / entry["id"]
        for name in ("run.json", "events.jsonl", "queue.json", "pages.txt", "start.json"):
            assert (run_dir / name).is_file(), f"{entry['id']}/{name}"
        assert sorted(int(p.stem) for p in (run_dir / "sheets").glob("*.json")) == entry["sheet_ids"]
        pages = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))["replay"]["pages"]
        rendered += len(pages)
        if entry["corpus"] == "xvendor":  # AutomationDirect's terms and WEG's notice: no reproduction
            assert pages == {}
            assert not any((run_dir / d).exists() for d in ("pages", "boxes", "lines", "traces"))
            no_url = [  # its cards show values, page numbers and the vendor URL instead
                p.stem
                for p in (run_dir / "sheets").glob("*.json")
                if not json.loads(p.read_text(encoding="utf-8"))["sheet"]["source_url"]
            ]
            assert no_url == [], f"cross-vendor sheets without a vendor URL: {no_url[:5]}"
    assert rendered <= RENDER_LIMIT, f"{rendered} sheets with renders (limit {RENDER_LIMIT})"
    all_ids = [i for r in index["runs"] for i in r["sheet_ids"]]
    assert len(all_ids) == len(set(all_ids))  # a sheet id names one run
