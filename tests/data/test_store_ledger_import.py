"""A new store imports the real Phase 1 ledger (plan Q5; marked `data`), on a copy: the ledger is untouched.

05 §3: sum(ledger) == 0.1576 + sum(api_calls), and each imported run's spent_usd == its api_calls.
"""

import json
import shutil
from pathlib import Path

import pytest

from backlog import config
from backlog.store import Store

SETTINGS = config.load_settings()
LEDGER = SETTINGS.ledger_path
pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(not LEDGER.is_file(), reason="DATA_DIR/ledger.jsonl not found"),
]


def test_real_ledger_imports_with_the_invariant(tmp_path: Path) -> None:
    copy = tmp_path / "ledger.jsonl"
    shutil.copyfile(LEDGER, copy)
    lines = [json.loads(x) for x in copy.read_text(encoding="utf-8").splitlines() if x.strip()]
    calls = [r for r in lines if r.get("kind") == "api_call"]
    store = Store.open(tmp_path / "backlog.sqlite", ledger=copy)
    assert store.conn.execute("SELECT COUNT(*) FROM api_calls").fetchone()[0] == len(calls)
    total = sum(r["cost_usd"] for r in lines)
    assert total == pytest.approx(config.OPENING_BALANCE_USD + store.api_calls_total())
    run_ids = {r["run_id"] for r in calls if r.get("run_id")}
    assert {r["id"] for r in store._rows("SELECT id FROM runs")} == run_ids
    for run_id in run_ids:
        assert store.run(run_id)["spent_usd"] == pytest.approx(store.api_calls_total(run_id))  # type: ignore[index]
    assert LEDGER.read_bytes() == copy.read_bytes()  # the real ledger is unchanged
