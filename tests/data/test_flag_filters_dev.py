"""The flag filters never downgrade the 9 expected dev flags (Bhargavi, Nov 29; marked `data`).

Runs the filters over Ember's saved answers of the three agent-v4 dev runs (prompt text and byte-identical dev
packets as agent-v4.1): each of the 9 expected contradictions (06 §1.1) stays queued in every run.
"""

import json
from pathlib import Path

import pytest

from backlog import config, flag_filters
from backlog.evals.report import EXPECTED
from backlog.store import flag_status

SETTINGS = config.load_settings()
RUNS = [
    SETTINGS.runs_dir / "eval-dev-c7ac409",
    SETTINGS.data_dir / "archive" / "eval-dev-002c128-run2",
    SETTINGS.data_dir / "archive" / "eval-dev-ad862d3-run1",
]
pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(not all(r.is_dir() for r in RUNS), reason="saved agent-v4 dev runs not found"),
]


@pytest.mark.parametrize("run", RUNS, ids=lambda p: Path(p).name)
def test_the_nine_expected_dev_flags_stay_queued(run: Path) -> None:
    for sheet, field, type_, cause in EXPECTED:
        final = json.loads((run / f"{sheet}.json").read_text(encoding="utf-8"))["final"]
        flags, _ = flag_filters.apply(final, final["motor_type"]["value"] or "AC")
        kept = [f for f in flags if (f["field"], f["type"], f["cause"]) == (field, type_, cause)]
        assert kept, (run.name, sheet, field)
        assert all(flag_status(f["type"], f["cause"]) == "open" for f in kept), (run.name, sheet, field)
