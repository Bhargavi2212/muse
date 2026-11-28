"""tests/fixtures/dev_drafts.json must equal Ember's Phase 0 textv3 outputs (marked `data`; local only).

The physics false-alarm and planted-error tests are only as good as this fixture (GATES round 6).
"""

import json
from pathlib import Path

import pytest

from backlog import config

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "dev_drafts.json"
RUNS = config.load_settings().phase0_dir / "runs"
pytestmark = [pytest.mark.data, pytest.mark.skipif(not RUNS.is_dir(), reason=f"{RUNS} not found")]


def test_fixture_equals_phase0_textv3_runs() -> None:
    drafts = json.loads(FIXTURE.read_text(encoding="utf-8"))["drafts"]
    runs = {}
    for path in sorted(RUNS.glob("*__textv3__minimal.json")):
        run = json.loads(path.read_text(encoding="utf-8"))
        runs[run["code"]] = json.loads(run["text"])
    assert len(runs) == 26
    assert drafts == runs
