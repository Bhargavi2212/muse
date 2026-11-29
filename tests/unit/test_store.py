"""Store (Phase 2 U1): the 05-BACKEND-SCHEMA tables and every invariant in 05 §3."""

import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from backlog import config
from backlog.errors import BacklogError, SealViolation
from backlog.models import ApiCallRow, CodeFlag, SheetResult, Usage
from backlog.score import FIELDS
from backlog.store import Store, Writer, flag_status
from tests.unit.test_schema import good_final

USAGE = Usage(input_tokens=1000, cached_tokens=400, output_tokens=200, reasoning_tokens=50)


def _store(tmp_path: Path, ledger: Path | None = None) -> Store:
    return Store.open(tmp_path / "backlog.sqlite", ledger=ledger)


def _run(store: Store, run_id: str = "r1") -> str:
    store.create_run(run_id, corpus="dev", prompt_version="agent-v4", effort="minimal", commit="abc1234")
    return run_id


def _sheet(store: Store, run_id: str = "r1", sha: str = "a" * 64, catalog: str = "AAA1") -> int:
    return store.upsert_sheet(run_id, sha256=sha, path=Path(f"{catalog}.pdf"), catalog_file=catalog)


def _final_with(flags: list[dict[str, Any]]) -> dict[str, Any]:
    final = good_final()
    final["flags"] = flags
    return final


def _flag(type_: str, field: str = "enclosure", cause: str = "perf_header_enclosure") -> dict[str, Any]:
    return {
        "type": type_, "cause": cause, "field": field, "detail": "d",
        "chosen_value": "XPFC", "chosen_page": 2, "other_value": "TEFC", "other_page": 5,
    }  # fmt: skip


def _result(final: dict[str, Any] | None, status: str = "done") -> SheetResult:
    return SheetResult(
        status=status,  # type: ignore[arg-type]
        final=final,  # type: ignore[arg-type]
        raw=json.dumps(final) if final else None,
        tool_calls=[{"turn": 0, "tool": "run_physics_check", "args": {"frame": "213T"}, "result": "[]",
                     "note": "check: all pass", "ms": 12}],
        usage=USAGE,
        cost_usd=0.001,
        seconds=4.2,
        turns=2,
        error=None if status == "done" else "boom",
    )  # fmt: skip


def _api_row(run_id: str | None, cost: float = 0.0005) -> ApiCallRow:
    return ApiCallRow(
        ts="2026-11-28T18:00:00.000+00:00", cost_usd=cost, usage={"input_tokens": 10}, purpose="agent",
        run_id=run_id, sheet_id=None, turn=0, http_status=200, assumed_billed=False, trace_ref="t#0",
    )  # fmt: skip


def _states(store: Store, sheet_id: int) -> dict[str, str]:
    rows = store.conn.execute("SELECT field, state FROM fields WHERE sheet_id = ?", (sheet_id,))
    return dict(rows.fetchall())


def test_wal_and_tables(tmp_path: Path) -> None:
    store = _store(tmp_path)
    assert store.conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    tables = {r[0] for r in store.conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert tables == {"runs", "sheets", "fields", "flags", "tool_calls", "api_calls", "register", "audit"}
    runs_columns = {r[1] for r in store.conn.execute("PRAGMA table_info(runs)")}
    assert "commit_hash" in runs_columns  # plan Q4


def test_enums_are_enforced(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    with pytest.raises(sqlite3.IntegrityError):
        store.set_run_status("r1", "finished")  # type: ignore[arg-type]
    with pytest.raises(sqlite3.IntegrityError):
        store.set_sheet_status(_sheet(store), "half-done")  # type: ignore[arg-type]


def test_done_sheet_has_15_fields_tool_calls_and_totals(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    store.write_result(sid, _result(good_final()))
    assert sorted(_states(store, sid)) == sorted(FIELDS)
    sheet = store.sheets("r1")[0]
    assert (sheet["status"], sheet["turns"], sheet["n_tool_calls"], sheet["cached_tokens"]) == (
        "done",
        2,
        1,
        400,
    )
    note = store.conn.execute("SELECT note FROM tool_calls WHERE sheet_id = ?", (sid,)).fetchone()[0]
    assert note == "check: all pass"


def test_done_sheet_without_all_15_fields_is_refused(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    short = [row for row in _raw(good_final()) if row["field"] != "frame"]
    with pytest.raises(BacklogError, match="15 fields"):
        store.write_result(sid, _result(good_final()), fields=short)
    assert _states(store, sid) == {}


def test_failed_rewrite_rolls_back_to_the_earlier_rows(tmp_path: Path) -> None:
    """An insert failing after the DELETEs (bad flag enum) leaves the earlier result in place."""
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    store.write_result(sid, _result(_final_with([_flag("contradiction")])))
    before = store.conn.execute("SELECT COUNT(*) FROM flags").fetchone()[0], _states(store, sid)
    with pytest.raises(sqlite3.IntegrityError):
        store.write_result(sid, _result(_final_with([_flag("not-a-type")])))
    assert (store.conn.execute("SELECT COUNT(*) FROM flags").fetchone()[0], _states(store, sid)) == before
    assert store.conn.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0] == 1


def test_reviewed_sheet_is_never_rewritten(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    store.write_result(sid, _result(_final_with([_flag("contradiction")])))
    store.resolve_flag(store.queue("r1")[0]["id"], "other")
    with pytest.raises(BacklogError, match="resolved flags"):
        store.write_result(sid, _result(_final_with([])))
    value = store.conn.execute(
        "SELECT value_raw FROM fields WHERE sheet_id = ? AND field = 'enclosure'", (sid,)
    )
    assert value.fetchone()[0] == "TEFC"


def _raw(final: dict[str, Any]) -> list[Any]:
    from backlog.store import _raw_fields

    return _raw_fields(final["fields"])


def test_error_sheet_stores_no_fields(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    store.write_result(sid, _result(None, status="error"))
    assert _states(store, sid) == {} and store.sheets("r1")[0]["error"] == "boom"


def test_rewrite_after_error_replaces_earlier_rows(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    store.write_result(sid, _result(None, status="error"))
    store.write_result(sid, _result(_final_with([_flag("contradiction")])))
    store.write_result(sid, _result(_final_with([_flag("contradiction")])))
    assert store.conn.execute("SELECT COUNT(*) FROM flags").fetchone()[0] == 1
    assert store.conn.execute("SELECT COUNT(*) FROM tool_calls").fetchone()[0] == 1


@pytest.mark.parametrize(
    ("type_", "cause", "status"),
    [
        ("contradiction", "perf_header_enclosure", "open"),
        ("register_mismatch", "other", "open"),
        ("check_fail", "other", "open"),
        ("judgement", "sync_speed", "info"),
        ("image_read", "other", "info"),
        ("expected_variation", "other", "info"),
        ("register_mismatch", "enclosure_naming", "info"),  # code-made naming difference never queues
        ("register_mismatch", "register_partial", "info"),  # TRD §2.5 rule 1b
    ],
)
def test_flag_status_rule(type_: str, cause: str, status: str) -> None:
    assert flag_status(type_, cause) == status


def test_flagged_iff_open_queued_flag(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    final = _final_with(
        [_flag("contradiction"), _flag("expected_variation", field="rated_speed_rpm", cause="other")]
    )
    final["fields"]["rated_speed_rpm"] = {"value": "1775", "page": 3}  # good_final leaves it blank
    store.write_result(sid, _result(final))
    states = _states(store, sid)
    assert states["enclosure"] == "flagged"
    assert states["rated_speed_rpm"] == "accepted"  # info flag: not flagged
    assert states["power_factor_pct"] == "blank"
    flag_id = store.queue("r1")[0]["id"]
    store.resolve_flag(flag_id, "accept")
    assert _states(store, sid)["enclosure"] == "accepted"
    assert store.queue("r1") == []


@pytest.mark.parametrize(
    ("action", "value", "after", "status"),
    [
        ("accept", None, "XPFC", "accepted"),
        ("other", None, "TEFC", "other"),
        ("edit", "TENV", "TENV", "edited"),
        ("not_in_doc", None, "", "not_in_doc"),
    ],
)
def test_resolve_writes_exactly_one_audit_row(
    tmp_path: Path, action: str, value: str | None, after: str, status: str
) -> None:
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    store.write_result(sid, _result(_final_with([_flag("contradiction")])))
    flag_id = store.queue("r1")[0]["id"]
    store.resolve_flag(flag_id, action, value)  # type: ignore[arg-type]
    audit = store.conn.execute("SELECT flag_id, action, after FROM audit").fetchall()
    assert [tuple(a) for a in audit] == [(flag_id, action, after)]
    flag = store.conn.execute("SELECT status, value_after FROM flags WHERE id = ?", (flag_id,)).fetchone()
    assert tuple(flag) == (status, after)
    value_now = store.conn.execute(
        "SELECT value_raw FROM fields WHERE sheet_id = ? AND field = 'enclosure'", (sid,)
    ).fetchone()[0]
    assert value_now == after
    with pytest.raises(BacklogError):
        store.resolve_flag(flag_id, "accept")  # already resolved: no second audit row
    assert store.conn.execute("SELECT COUNT(*) FROM audit").fetchone()[0] == 1


def test_skip_writes_no_audit_row(tmp_path: Path) -> None:
    """Skip is UI-only (03 §2): reading the queue twice changes nothing."""
    store = _store(tmp_path)
    _run(store)
    store.write_result(_sheet(store), _result(_final_with([_flag("contradiction")])))
    first = store.queue("r1")
    assert store.queue("r1") == first
    assert store.conn.execute("SELECT COUNT(*) FROM audit").fetchone()[0] == 0


def test_info_flags_cannot_be_resolved(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    store.write_result(_sheet(store), _result(_final_with([_flag("image_read", cause="other")])))
    flag_id = store.conn.execute("SELECT id FROM flags").fetchone()[0]
    with pytest.raises(BacklogError):
        store.resolve_flag(flag_id, "accept")


def test_replace_code_flags_keeps_resolved_ones(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    store.write_result(sid, _result(_final_with([])))  # no Ember flags: the queue holds only the code flag
    mismatch = CodeFlag(**_flag("register_mismatch", cause="other"))  # type: ignore[typeddict-item]
    store.replace_code_flags(sid, [mismatch])
    store.resolve_flag(store.queue("r1")[0]["id"], "other")
    store.replace_code_flags(sid, [mismatch])  # re-compare: the resolved flag stays, a new open one is added
    statuses = sorted(r[0] for r in store.conn.execute("SELECT status FROM flags WHERE source = 'code'"))
    assert statuses == ["open", "other"]


def test_run_spent_equals_its_api_calls(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    _run(store, "r2")
    for row in (_api_row("r1", 0.0005), _api_row("r1", 0.0007), _api_row("r2", 0.001)):
        store.add_api_call(row)
    for run_id in ("r1", "r2"):
        assert store.run(run_id)["spent_usd"] == pytest.approx(store.api_calls_total(run_id))  # type: ignore[index]
    assert store.api_calls_total("r1") == pytest.approx(0.0012)


def test_api_call_for_an_unknown_run_is_refused(tmp_path: Path) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        _store(tmp_path).add_api_call(_api_row("never-created"))


def _ledger(path: Path, rows: list[dict[str, Any]]) -> Path:
    lines = [{"kind": "opening_balance", "cost_usd": config.OPENING_BALANCE_USD}]
    lines += [{"kind": "api_call", **r} for r in rows]
    path.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    return path


def test_new_store_imports_the_ledger(tmp_path: Path) -> None:
    """Plan Q5: sum(ledger) == 0.1576 + sum(api_calls) from the first open; one run row per Phase 1 run."""
    rows = [dict(_api_row("eval-dev-aaaee97", 0.001), sheet_id="AFM3529") for _ in range(3)]
    rows += [dict(_api_row("eval-dev-a09ce02", 0.0011), sheet_id="AFM3529")]
    ledger = _ledger(tmp_path / "ledger.jsonl", rows)
    store = _store(tmp_path, ledger)
    total = sum(json.loads(x)["cost_usd"] for x in ledger.read_text(encoding="utf-8").splitlines())
    assert total == pytest.approx(config.OPENING_BALANCE_USD + store.api_calls_total())
    runs = store.conn.execute(
        "SELECT id, corpus, status, commit_hash, spent_usd FROM runs ORDER BY id"
    ).fetchall()
    assert [tuple(r) for r in runs] == [
        ("eval-dev-a09ce02", "dev", "done", "a09ce02", pytest.approx(0.0011)),
        ("eval-dev-aaaee97", "dev", "done", "aaaee97", pytest.approx(0.003)),
    ]
    assert store.conn.execute("SELECT COUNT(*) FROM api_calls WHERE sheet_id IS NOT NULL").fetchone()[0] == 0
    store.close()
    again = _store(tmp_path, ledger)  # an existing store never imports twice
    assert again.api_calls_total() == pytest.approx(0.0041)
    with pytest.raises(BacklogError, match="no api_calls"):
        again.import_ledger(ledger)  # called directly: refused, never doubled
    assert again.api_calls_total() == pytest.approx(0.0041)


def test_failed_or_skipped_import_is_retried_on_the_next_open(tmp_path: Path) -> None:
    good = _api_row("eval-dev-aaaee97", 0.001)
    ledger = _ledger(
        tmp_path / "ledger.jsonl", [dict(good), {k: v for k, v in good.items() if k != "trace_ref"}]
    )
    with pytest.raises(KeyError):
        _store(tmp_path, ledger)  # a broken line: the whole import rolls back
    assert Store.open(tmp_path / "backlog.sqlite").api_calls_count() == 0  # opened without a ledger: skipped
    _ledger(ledger, [dict(good), dict(good)])  # line fixed
    assert _store(tmp_path, ledger).api_calls_total() == pytest.approx(0.002)


def test_sealed_register_rows_need_the_lock(tmp_path: Path) -> None:
    store = _store(tmp_path)
    lock = tmp_path / "sealed.lock"
    sealed = [{"catalog": "AAA1", "field": "frame", "value": "213T", "source": "sealed"}]
    with pytest.raises(SealViolation):
        store.add_register_rows(sealed, sealed_lock=lock)  # type: ignore[arg-type]
    assert store.conn.execute("SELECT COUNT(*) FROM register").fetchone()[0] == 0
    dev = [
        {
            "catalog": "AAA1",
            "field": "frame",
            "value": "213T",
            "source": "Baldor product database (saved Nov 26)",
        }
    ]
    assert store.add_register_rows(dev, sealed_lock=lock) == 1  # type: ignore[arg-type]
    lock.write_text("{}", encoding="utf-8")
    assert store.add_register_rows(sealed, sealed_lock=lock) == 1  # type: ignore[arg-type]
    assert len(store.register_rows("AAA1")) == 2


def test_run_summary(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    store.write_result(_sheet(store), _result(_final_with([_flag("contradiction")])))
    store.write_result(_sheet(store, sha="b" * 64, catalog="BBB2"), _result(None, status="error"))
    store.add_api_call(_api_row("r1", 0.002))
    s = store.run_summary("r1")
    assert s["by_status"] == {"done": 1, "error": 1}
    assert s["spent_usd"] == pytest.approx(0.002) and s["cached_share"] == pytest.approx(0.4)
    assert s["flags"] == [
        {"type": "contradiction", "cause": "perf_header_enclosure", "status": "open", "n": 1}
    ]


def test_readonly_connection_reads_while_the_writer_is_open(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    reader = Store.open(tmp_path / "backlog.sqlite", readonly=True)
    assert reader.run("r1")["status"] == "running"  # type: ignore[index]
    with pytest.raises(sqlite3.OperationalError):
        reader.set_run_status("r1", "done")


async def test_writer_task_runs_writes_in_order(tmp_path: Path) -> None:
    store = _store(tmp_path)
    _run(store)
    async with Writer(store) as writer:
        sids = [
            await writer.call(Store.upsert_sheet, "r1", sha256=c * 64, path=Path(f"{c}.pdf"), catalog_file=c)
            for c in "abc"
        ]
        await writer.call(Store.set_sheet_status, sids[1], "running")
    assert sids == sorted(sids) and [s["status"] for s in store.sheets("r1")] == [
        "queued",
        "running",
        "queued",
    ]


async def test_cancelled_caller_does_not_stop_the_writer(tmp_path: Path) -> None:
    """Review U1 #1: a job whose caller was cancelled while queued (Ctrl+C) is skipped; the writer lives."""
    import asyncio

    store = _store(tmp_path)
    _run(store)
    async with Writer(store) as writer:
        cancelled: asyncio.Future[None] = asyncio.get_running_loop().create_future()
        cancelled.cancel()
        await writer._queue.put(
            (Store.set_run_status, ("r1", "paused"), {}, cancelled)
        )  # as a cancelled call
        await writer.call(Store.set_run_status, "r1", "done")  # still served afterwards
        assert writer._task is not None and not writer._task.done()
    assert store.run("r1")["status"] == "done"  # type: ignore[index]  # the cancelled job never ran


async def test_writer_hands_errors_back_to_the_caller(tmp_path: Path) -> None:
    async with Writer(_store(tmp_path)) as writer:
        with pytest.raises(sqlite3.IntegrityError):
            await writer.call(Store.add_api_call, _api_row("never-created"))


def test_resolve_re_derives_value_norm(tmp_path: Path) -> None:
    """Plan U5 (U1 review): accepting XPFC stores the family TEFC as value_norm; editing re-normalises too."""
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    final = _final_with([_flag("contradiction"), _flag("contradiction", field="voltage_v", cause="other")])
    store.write_result(sid, _result(final))
    by_field = {f["field"]: f["id"] for f in store.queue("r1")}
    store.resolve_flag(by_field["enclosure"], "accept")
    store.resolve_flag(by_field["voltage_v"], "edit", "230.0 V / 460.0 V")
    rows = dict(
        store.conn.execute("SELECT field, value_norm FROM fields WHERE sheet_id = ?", (sid,)).fetchall()
    )
    assert rows["enclosure"] == "TEFC" and rows["voltage_v"] == "230/460"


def test_resolve_keeps_derived_sheet_columns_in_step(tmp_path: Path) -> None:
    """Review U5: picking TEFC over XPFC clears explosion_proof; a catalog fix re-keys register matching."""
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    final = _final_with(
        [_flag("contradiction"), _flag("contradiction", field="catalog_number", cause="other")]
    )
    store.write_result(
        sid, _result(final), sheet_extra={"explosion_proof": True, "catalog_extracted": "XPFC"}
    )
    by_field = {f["field"]: f["id"] for f in store.queue("r1")}
    store.resolve_flag(by_field["enclosure"], "other")  # TEFC
    store.resolve_flag(by_field["catalog_number"], "edit", "aaa 1")
    sheet = store.sheets("r1")[0]
    assert (sheet["explosion_proof"], sheet["catalog_extracted"]) == (0, "AAA1")


def _table_digest(conn: Any, table: str) -> tuple[int, str]:
    import hashlib

    rows = conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
    return len(rows), hashlib.sha256(repr([tuple(r) for r in rows]).encode()).hexdigest()


def test_flag_cause_migration_keeps_every_other_table_identical(tmp_path: Path) -> None:
    """Bhargavi, Nov 29: rebuilding flags for the filter causes leaves every other table identical
    (row counts + checksum), keeps every flag row (ids too: audit refers to them), backs up the store."""
    from backlog import store_schema

    new = ", ".join(repr(c) for c in store_schema.FILTER_CAUSES.split())
    old_schema = store_schema.SCHEMA.replace(", " + new, "")
    assert "wrong_branch" not in old_schema and "'register_partial', 'other'" in old_schema
    path = tmp_path / "data" / "backlog.sqlite"
    path.parent.mkdir()
    raw = sqlite3.connect(path)
    raw.executescript(old_schema)
    raw.row_factory = sqlite3.Row
    raw.execute("PRAGMA foreign_keys = ON")
    old = Store(raw, path)  # an old store, filled through the normal API
    _run(old)
    sid = _sheet(old)
    old.write_result(sid, _result(_final_with([_flag("contradiction")])))
    old.add_api_call(_api_row("r1", 0.001))
    old.resolve_flag(old.queue("r1")[0]["id"], "other")  # an audit row that points at a flag id
    dev_row = {"catalog": "AAA1", "field": "frame", "value": "213T", "source": "dev"}
    old.add_register_rows([dev_row], sealed_lock=tmp_path / "none.lock")  # type: ignore[list-item]
    tables = ["runs", "sheets", "fields", "tool_calls", "api_calls", "register", "audit"]
    before = {t: _table_digest(raw, t) for t in tables}
    flags_before = [tuple(r) for r in raw.execute("SELECT * FROM flags ORDER BY id")]
    raw.execute("CREATE TABLE flags_new (x INTEGER)")  # review: a failed earlier attempt's leftover
    raw.commit()
    raw.close()

    migrated = Store.open(path)
    assert {t: _table_digest(migrated.conn, t) for t in tables} == before
    assert [tuple(r) for r in migrated.conn.execute("SELECT * FROM flags ORDER BY id")] == flags_before
    flags_sql = migrated.conn.execute("SELECT sql FROM sqlite_master WHERE name = 'flags'").fetchone()[0]
    assert "wrong_branch" in flags_sql
    assert migrated.conn.execute("PRAGMA foreign_key_check").fetchall() == []
    [backup] = (path.parent / "archive").glob("backlog-before-flag-causes-*.sqlite")
    with sqlite3.connect(backup) as b:  # made first: it holds the old flags table and every old row
        old_sql = b.execute("SELECT sql FROM sqlite_master WHERE name = 'flags'").fetchone()[0]
        assert "wrong_branch" not in old_sql
        assert [tuple(r) for r in b.execute("SELECT * FROM flags ORDER BY id")] == flags_before
    b.close()
    assert migrated.conn.execute("SELECT name FROM sqlite_master WHERE name = 'flags_new'").fetchone() is None
    rounding = CodeFlag(**{**_flag("contradiction"), "cause": "rounding"})  # type: ignore[typeddict-item]
    migrated.replace_code_flags(sid, [rounding])  # a new cause is accepted now
    migrated.close()
    again = Store.open(path)  # migrates once only
    assert again.conn.execute("SELECT COUNT(*) FROM flags").fetchone()[0] == len(flags_before) + 1
    assert len(list((path.parent / "archive").glob("*.sqlite"))) == 1


def test_rederive_matches_each_ember_flag_to_its_own_twin(tmp_path: Path) -> None:
    """Review: two Ember flags with the same values but different causes keep their own cause and detail on
    re-derive, even when the first is resolved; nothing is deleted."""
    store = _store(tmp_path)
    _run(store)
    sid = _sheet(store)
    a = {**_flag("contradiction", cause="printed_zero"), "detail": "X"}
    b = {**_flag("contradiction", cause="nameplate_vs_spec"), "detail": "Y"}
    store.write_result(sid, _result(_final_with([a, b])))
    first = store.conn.execute("SELECT id FROM flags WHERE detail = 'X'").fetchone()[0]
    store.resolve_flag(first, "other")
    filtered_b = {
        **b,
        "cause": "formatting",
        "detail": "[filter formatting; Ember: contradiction/nameplate_vs_spec] Y",
    }
    store.rederive(sid, [], [], {}, ember_flags=[a, filtered_b])
    rows = store.conn.execute(
        "SELECT id, cause, status, detail FROM flags WHERE source = 'ember' ORDER BY id"
    )
    got = [tuple(r) for r in rows]
    assert got[0] == (first, "printed_zero", "other", "X")  # resolved: as reviewed
    assert got[1][1:] == ("formatting", "info", filtered_b["detail"])  # its own twin, not A's
    assert len(got) == 2


def test_sheet_info_columns_are_added_once_and_nothing_else_changes(tmp_path: Path) -> None:
    """Phase 3 U1: a store from before Phase 3 gains sheets.description/text_source/source_url (NULL);
    every table keeps its rows and checksum, and the store is backed up first."""
    from backlog import store_schema

    added = ",\n  " + ", ".join(f"{n} {s}" for n, s in store_schema.SHEET_INFO_COLUMNS.items())
    old_schema = store_schema.SCHEMA.replace(added, "")
    assert "source_url" not in old_schema
    path = tmp_path / "data" / "backlog.sqlite"
    path.parent.mkdir()
    raw = sqlite3.connect(path)
    raw.executescript(old_schema)
    raw.row_factory = sqlite3.Row
    old = Store(raw, path)
    _run(old)
    sid = _sheet(old)
    old.write_result(sid, _result(_final_with([_flag("contradiction")])))
    tables = ["runs", "sheets", "fields", "flags", "tool_calls", "api_calls", "register", "audit"]
    before = {t: _table_digest(raw, t) for t in tables}
    raw.close()

    migrated = Store.open(path)
    cols = {r[1] for r in migrated.conn.execute("PRAGMA table_info(sheets)")}
    assert set(store_schema.SHEET_INFO_COLUMNS) <= cols
    after = {t: _table_digest(migrated.conn, t) for t in tables if t != "sheets"}
    assert after == {t: v for t, v in before.items() if t != "sheets"}
    old_cols = [c for c in cols if c not in store_schema.SHEET_INFO_COLUMNS]
    sheet_now = migrated.conn.execute(f"SELECT {', '.join(sorted(old_cols))} FROM sheets").fetchall()
    with sqlite3.connect(path) as check:  # same rows in the old columns
        assert [tuple(r) for r in sheet_now] == check.execute(
            f"SELECT {', '.join(sorted(old_cols))} FROM sheets"
        ).fetchall()
    [backup] = (path.parent / "archive").glob("backlog-before-sheet-info-*.sqlite")
    with sqlite3.connect(backup) as b:
        assert "source_url" not in {r[1] for r in b.execute("PRAGMA table_info(sheets)")}
    b.close()
    migrated.set_sheet_info(sid, description="3HP", text_source="rebuilt", source_url="https://x/y")
    row = migrated.sheets("r1")[0]
    assert (row["description"], row["text_source"], row["source_url"]) == ("3HP", "rebuilt", "https://x/y")
    with pytest.raises(sqlite3.IntegrityError):
        migrated.set_sheet_info(sid, description=None, text_source="ocr", source_url=None)
    migrated.close()
    Store.open(path).close()
    assert len(list((path.parent / "archive").glob("backlog-before-sheet-info-*.sqlite"))) == 1  # once
