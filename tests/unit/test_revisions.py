"""Revisions (Phase 4 U4): a run's accepted values as a register (source `run:<run_id>`), shown as
"Before (approved <date>) → After (new sheet, page N)"."""

from pathlib import Path

import pytest

from backlog import register
from backlog.errors import ConfigError
from backlog.queue_view import queue, source_label
from backlog.store import Store
from tests.unit.test_store import _final_with, _flag, _result, _run, _sheet, _store


def _set(store: Store, sheet_id: int, field: str, value: str) -> None:
    store.conn.execute(
        "UPDATE fields SET value_raw = ? WHERE sheet_id = ? AND field = ?", (value, sheet_id, field)
    )
    store.conn.commit()


def _old_run(store: Store) -> int:
    """r1: AAA1 with enclosure XPFC (an open contradiction on it) and frame 213T (no flag)."""
    _run(store)
    a = _sheet(store)
    store.write_result(a, _result(_final_with([_flag("contradiction")])))
    _set(store, a, "frame", "213T")
    return a


def test_only_accepted_values_load_with_the_run_source(tmp_path: Path) -> None:
    store = _store(tmp_path)
    a = _old_run(store)
    rows = register.load_run(store, "r1")
    assert [(r["catalog"], r["field"], r["value"], r["source"]) for r in rows] == [
        ("AAA1", "frame", "213T", "run:r1")
    ]  # enclosure is disputed (open contradiction); empty fields never load
    store.resolve_flags([f["id"] for f in store.queue("r1")], "other")  # the reviewer settles it: TEFC
    store.conn.execute(  # an open register_mismatch is about the register, not the reading: still accepted
        "INSERT INTO flags (sheet_id, field, type, cause, detail, chosen_value, chosen_page, other_value,"
        " other_page, source, status) VALUES (?, 'frame', 'register_mismatch', 'other', 'd', '213T', 2,"
        " '215T', 0, 'code', 'open')",
        (a,),
    )
    store.conn.commit()
    rows = register.load_run(store, "r1")
    assert sorted((r["field"], r["value"]) for r in rows) == [("enclosure", "TEFC"), ("frame", "213T")]
    with pytest.raises(ConfigError, match="no run nope"):
        register.load_run(store, "nope")


def test_a_mismatch_against_a_run_reads_before_and_after(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _old_run(store)
    store.conn.execute("UPDATE runs SET finished_at = '2026-11-29T21:00:00+00:00' WHERE id = 'r1'")
    store.add_register_rows(register.load_run(store, "r1"), sealed_lock=tmp_path / "sealed.lock")
    _run(store, "r2")  # the new sheet: frame 215T
    b = _sheet(store, run_id="r2", sha="b" * 64)
    store.write_result(b, _result(_final_with([])))
    store.conn.execute(
        "INSERT INTO flags (sheet_id, field, type, cause, detail, chosen_value, chosen_page, other_value,"
        " other_page, source, status) VALUES (?, 'frame', 'register_mismatch', 'other', ?, '215T', 3,"
        " '213T', 0, 'code', 'open')",
        (b, "register (run:r1) says '213T'; the sheet prints '215T'"),
    )
    store.conn.commit()
    items = [i for g in queue(store.conn, "r2").groups for c in g.causes for i in c.items]
    assert len(items) == 1 and items[0].revision is not None
    assert (items[0].revision.run_id, items[0].revision.approved_on) == ("r1", "2026-11-29")
    assert source_label(store.conn, "run:r1") == "approved in run r1 on 2026-11-29"
    assert source_label(store.conn, "plant CMMS") == "plant CMMS"  # other sources as stored
