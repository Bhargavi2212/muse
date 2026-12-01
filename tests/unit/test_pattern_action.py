"""Pattern action (Phase 4 U3): resolve every open item of a type + cause at once, and undo it exactly."""

import sqlite3
from pathlib import Path

import pytest

from backlog.errors import BacklogError
from backlog.queries import undo_problem
from backlog.queue_view import applied_patterns
from backlog.store import Store, derived_sheet_columns
from tests.unit.test_store import _final_with, _flag, _result, _run, _sheet, _store


def _two_sheets_one_pattern(store: Store) -> tuple[int, int]:
    _run(store)
    a = _sheet(store, sha="a" * 64, catalog="AAA1")
    b = _sheet(store, sha="b" * 64, catalog="BBB2")
    # AAA1: the enclosure pattern twice (one item, two flags) + another cause; BBB2: the pattern once
    pattern = [_flag("contradiction"), _flag("contradiction")]
    store.write_result(
        a, _result(_final_with([*pattern, _flag("contradiction", field="frame", cause="other")]))
    )
    store.write_result(b, _result(_final_with([_flag("contradiction")])))
    return a, b


def _state(store: Store) -> list[tuple[object, ...]]:
    return [
        tuple(r)
        for r in store.conn.execute(
            "SELECT f.id, f.status, f.value_before, f.value_after, f.resolved_at, x.value_raw, x.state"
            " FROM flags f JOIN fields x ON x.sheet_id = f.sheet_id AND x.field = f.field ORDER BY f.id"
        )
    ]


def test_pattern_resolves_every_open_item_with_one_audit_row_per_flag(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _two_sheets_one_pattern(store)
    bulk_id, items, flags = store.resolve_pattern("r1", "contradiction", "perf_header_enclosure", "accept")
    assert (items, flags) == (2, 3)
    audit = store.conn.execute("SELECT action, bulk_id FROM audit ORDER BY id").fetchall()
    assert [tuple(a) for a in audit] == [("accept", bulk_id)] * 3  # one per flag, one bulk_id
    open_left = store.queue("r1")
    assert [(f["field"], f["cause"]) for f in open_left] == [("frame", "other")]  # other causes untouched
    with pytest.raises(BacklogError, match="no open queue items"):
        store.resolve_pattern("r1", "contradiction", "perf_header_enclosure", "accept")
    with pytest.raises(BacklogError, match="can't be edited"):
        store.resolve_pattern("r1", "contradiction", "other", "edit")


def test_resolved_items_are_left_alone(tmp_path: Path) -> None:
    store = _store(tmp_path)
    a, _b = _two_sheets_one_pattern(store)
    first = [f["id"] for f in store.queue("r1") if f["sheet_id"] == a and f["field"] == "enclosure"]
    store.resolve_flags(first, "other")  # reviewed by hand before the pattern action
    bulk_id, items, flags = store.resolve_pattern("r1", "contradiction", "perf_header_enclosure", "accept")
    assert (items, flags) == (1, 1)
    statuses = dict(store.conn.execute("SELECT id, status FROM flags").fetchall())
    assert all(statuses[i] == "other" for i in first)
    store.undo_bulk(bulk_id)
    assert all(
        dict(store.conn.execute("SELECT id, status FROM flags").fetchall())[i] == "other" for i in first
    )


def test_undo_restores_exactly_and_logs_one_undo_row_per_flag(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _two_sheets_one_pattern(store)
    before = _state(store)
    bulk_id, _items, _flags = store.resolve_pattern("r1", "contradiction", "perf_header_enclosure", "other")
    assert _state(store) != before
    assert store.undo_bulk(bulk_id) == 3
    assert _state(store) == before  # statuses, values, field values and states as they were
    undo = store.conn.execute(
        "SELECT action, before, after, bulk_id FROM audit WHERE action = 'undo'"
    ).fetchall()
    assert [tuple(u) for u in undo] == [("undo", "TEFC", "XPFC", bulk_id)] * 3
    with pytest.raises(BacklogError, match="undone already"):
        store.undo_bulk(bulk_id)
    again, _i, _f = store.resolve_pattern("r1", "contradiction", "perf_header_enclosure", "accept")
    assert again != bulk_id  # a second apply after the undo works, with its own bulk_id
    with pytest.raises(BacklogError, match="no pattern action"):
        store.undo_bulk("bulk-nope")


def test_undo_refuses_when_a_flag_changed_since(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _two_sheets_one_pattern(store)
    bulk_id, _i, _f = store.resolve_pattern("r1", "contradiction", "perf_header_enclosure", "accept")
    store.conn.execute("UPDATE flags SET value_after = 'TENV' WHERE id = (SELECT MIN(id) FROM flags)")
    store.conn.commit()
    with pytest.raises(BacklogError, match="changed after"):
        store.undo_bulk(bulk_id)


def test_an_old_audit_table_is_migrated_with_a_backup(tmp_path: Path) -> None:
    path = tmp_path / "backlog.sqlite"
    store = _store(tmp_path)
    _two_sheets_one_pattern(store)
    flag_id = store.queue("r1")[0]["id"]
    store.resolve_flags([flag_id], "accept")
    store.close()
    old = sqlite3.connect(path)  # the audit table as Phase 3 made it
    old.executescript(
        "PRAGMA foreign_keys = OFF; DROP TABLE audit;"
        " CREATE TABLE audit (id INTEGER PRIMARY KEY, ts TEXT NOT NULL,"
        " flag_id INTEGER NOT NULL REFERENCES flags(id), action TEXT NOT NULL CHECK (action IN"
        " ('accept','other','edit','not_in_doc')), before TEXT, after TEXT);"
        f" INSERT INTO audit VALUES (7, '2026-11-29', {flag_id}, 'accept', 'XPFC', 'XPFC');"
    )
    old.commit()
    old.close()
    store = Store.open(path)
    rows = store.conn.execute("SELECT id, action, bulk_id FROM audit").fetchall()
    assert [tuple(r) for r in rows] == [(7, "accept", None)]  # ids and rows kept
    assert "undo" in store.conn.execute("SELECT sql FROM sqlite_master WHERE name = 'audit'").fetchone()[0]
    assert list((tmp_path / "archive").glob("backlog-before-audit-undo-*.sqlite"))


def test_undo_refuses_when_another_card_changed_the_field_since(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    a = _sheet(store)
    other_card = {**_flag("contradiction", cause="other"), "chosen_value": "TENV", "other_value": "ODP"}
    store.write_result(a, _result(_final_with([_flag("contradiction"), other_card])))
    bulk_id, _i, _f = store.resolve_pattern("r1", "contradiction", "perf_header_enclosure", "accept")
    # an untouched card of another cause on the same field doesn't block the undo (review U3)
    assert undo_problem(store.conn, bulk_id) is None
    assert applied_patterns(store.conn, "r1")[("contradiction", "perf_header_enclosure")].undoable
    later = [f["id"] for f in store.queue("r1") if f["chosen_value"] == "TENV"]
    store.resolve_flags(later, "accept")  # a reviewer changes the same field after the pattern action
    assert not applied_patterns(store.conn, "r1")[("contradiction", "perf_header_enclosure")].undoable
    with pytest.raises(BacklogError, match="changed after"):
        store.undo_bulk(bulk_id)
    value = store.conn.execute(
        "SELECT value_raw FROM fields WHERE sheet_id = ? AND field = 'enclosure'", (a,)
    )
    assert value.fetchone()[0] == "TENV"  # the later review stands
    assert store.conn.execute("SELECT COUNT(*) FROM audit WHERE action = 'undo'").fetchone()[0] == 0


def test_undo_restores_the_derived_sheet_columns(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _two_sheets_one_pattern(store)
    for sheet_id, value in store.conn.execute(
        "SELECT sheet_id, value_raw FROM fields WHERE field = 'enclosure'"
    ):
        cols = derived_sheet_columns("enclosure", value)  # as the runner stores them (runner.py)
        store.conn.execute(
            "UPDATE sheets SET explosion_proof = ? WHERE id = ?", (cols["explosion_proof"], sheet_id)
        )
    store.conn.commit()
    explosion_proof = "SELECT id, explosion_proof FROM sheets ORDER BY id"
    before = [tuple(r) for r in store.conn.execute(explosion_proof)]
    bulk_id, _i, _f = store.resolve_pattern("r1", "contradiction", "perf_header_enclosure", "other")  # TEFC
    assert [tuple(r) for r in store.conn.execute(explosion_proof)] != before
    store.undo_bulk(bulk_id)
    assert [tuple(r) for r in store.conn.execute(explosion_proof)] == before


def test_an_unmigrated_read_only_store_shows_no_applied_patterns() -> None:
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE audit (id INTEGER PRIMARY KEY, ts TEXT, flag_id INTEGER, action TEXT, before TEXT,"
        " after TEXT)"
    )
    assert applied_patterns(conn, "r1") == {}


def test_undo_works_with_an_untouched_sibling_card_on_the_same_field(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    a = _sheet(store)
    sibling = {**_flag("contradiction", cause="other"), "chosen_value": "TENV", "other_value": "ODP"}
    store.write_result(a, _result(_final_with([_flag("contradiction"), sibling])))
    bulk_id, _i, _f = store.resolve_pattern("r1", "contradiction", "perf_header_enclosure", "other")
    assert store.undo_bulk(bulk_id) == 1
    assert len(store.queue("r1")) == 2  # both cards open again
