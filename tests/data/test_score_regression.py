"""The strict scorer reproduces Phase 0's published agent2 numbers on the 26 dev sheets (marked `data`).

GATES round 6 / summary.md: agent2, minimal -> 369 correct of 381 = 96.9% (+2 doc≠DB, +4 extra-but-printed).
Also row by row against Phase 0's results.csv. Document text = Phase 0's plain extraction (intake.plain_text).
"""

import csv
import functools
import json

import pytest

from backlog import config, intake, score

SETTINGS = config.load_settings()
RUNS = SETTINGS.phase0_dir / "runs"
RESULTS = SETTINGS.phase0_dir / "results.csv"
pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(
        not (RUNS.is_dir() and RESULTS.is_file() and SETTINGS.dev_dir.is_dir()),
        reason="PHASE0_DIR runs/results or BACKLOG_DEV_DIR not found",
    ),
]


@functools.cache
def _rescore() -> list[tuple[str, str, str]]:
    rows = []
    for path in sorted(RUNS.glob("*__agent2__minimal.json")):
        run = json.loads(path.read_text(encoding="utf-8"))
        code = run["code"]
        key, unknown = score.load_key(SETTINGS.dev_dir / f"{code}.json")
        pred = {k: str(v) for k, v in json.loads(run["text"]).items()}
        doc = intake.plain_text(SETTINGS.dev_dir / f"{code}.pdf")
        result = score.score_sheet(pred, key, doc, unknown_key_labels=unknown)
        rows += [(code, r.field, r.result) for r in result.rows]
    return rows


def test_published_agent2_numbers() -> None:
    labels = [label for _, _, label in _rescore()]
    assert len(labels) == 381
    assert labels.count("ok") == 369
    assert labels.count("doc_vs_db") == 2
    assert labels.count("extra_in_doc") == 4


def test_every_row_matches_phase0_results_csv() -> None:
    with RESULTS.open(encoding="utf-8") as fh:
        phase0 = {
            (r["code"], r["field"]): r["result"]
            for r in csv.DictReader(fh)
            if r["variant"] == "agent2" and r["effort"] == "minimal"
        }
    ours = {(code, field): label for code, field, label in _rescore()}
    assert ours == phase0
