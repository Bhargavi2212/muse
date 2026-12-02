"""SQLite store: the 05-BACKEND-SCHEMA tables, their invariants (05 §3) and typed query helpers (Phase 2 U1).

WAL mode; created on first use, no migrations. One writer: async code sends every write through `Writer`
(one task, one connection, 07 §3); readers open their own read-only connection (`Store.open(readonly=True)`).
A new store imports the Phase 1 ledger lines (plan Q5), so `sum(ledger) == 0.1576 + sum(api_calls)` holds
from day one. `runs.commit_hash` is the one column added to 05 §1 (plan Q4).
"""

import asyncio
import json
import logging
import sqlite3
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any, TypeVar

from backlog import config
from backlog.errors import BacklogError, ConfigError, SealViolation
from backlog.flag_filters import split_filter_note
from backlog.intake import _norm_catalog as catalog_key  # 03 §4: one catalog rule
from backlog.models import (
    ApiCallRow,
    CodeFlag,
    ExplainResult,
    FieldRow,
    Flag,
    FlagSource,
    FlagStatus,
    RegisterRow,
    ResolveAction,
    RunStatus,
    SheetResult,
    StoredSheetStatus,
)
from backlog.normalise import explosion_proof, normalise_value
from backlog.queries import undo_problem
from backlog.score import FIELDS
from backlog.store_schema import (
    AUDIT_TABLE,
    EXPLAIN_COLUMNS,
    FILTER_CAUSES,
    FLAGS_TABLE,
    SCHEMA,
    _insert,
    _update,
    add_sheet_info_columns,
    backup_store,
    now,
)

T = TypeVar("T")
log = logging.getLogger(__name__)
Row = dict[str, Any]

TOOL_CALL_COLUMNS = ("turn", "tool", "note", "ms")
FIELD_COLUMNS = (
    "field",
    "value_raw",
    "value_norm",
    "unit",
    "page",
    "from_image",
    "judgement",
    "register_value",
    "page_check",
)
FLAG_COLUMNS = (
    "field",
    "type",
    "cause",
    "detail",
    "chosen_value",
    "chosen_page",
    "other_value",
    "other_page",
)
INFO_CAUSES = frozenset(  # code-made info: register (TRD §2.5) and the flag filters (Bhargavi, Nov 29)
    {"enclosure_naming", "register_partial", *FILTER_CAUSES.split()}
)
QUEUED_TYPES = frozenset({"contradiction", "register_mismatch", "check_fail"})  # 03 §2: the review queue
SEALED_SOURCE = "sealed"  # register.source of the 200 sealed keys (plan Q8)
APPROVED_PREFIX = "approved:"  # register.source of a value approved in "Check a new datasheet" (U11)
ACTION_STATUS: dict[ResolveAction, FlagStatus] = {
    "accept": "accepted",
    "other": "other",
    "edit": "edited",
    "not_in_doc": "not_in_doc",
}
FINAL_RUN_STATUSES = ("done", "failed", "paused_budget")
SQLITE_TIMEOUT_S = 30  # wait this long for the writer's lock before a read/write fails
IMPORTED_RUN = {
    "corpus": "dev",
    "prompt_version": "",
    "effort": "minimal",
    "status": "done",
}  # plan Q5: Phase 1 rows


def flag_status(type_: str, cause: str) -> FlagStatus:
    """05 §1: queued types start open; all else, and code-made naming/partial register flags, is info."""
    return "open" if type_ in QUEUED_TYPES and cause not in INFO_CAUSES else "info"


class Store:
    """One connection to the store. Writes from async code go through `Writer`; this class is synchronous."""

    def __init__(self, conn: sqlite3.Connection, path: Path) -> None:
        self.conn = conn
        self.path = path

    @classmethod
    def open(cls, path: Path, *, readonly: bool = False, ledger: Path | None = None) -> "Store":
        """Open (on first use: create) the store; a writable store without api_calls imports `ledger` (Q5).

        The import runs in one transaction whenever api_calls is empty, so a failed or skipped import is
        retried on the next open and never runs twice. Product code opens the store with `open_store`.
        """
        if readonly:
            # the API runs a request's dependency and handler on different worker threads; the
            # connection is still used by one request at a time (review U2)
            conn = sqlite3.connect(
                f"{path.resolve().as_uri()}?mode=ro",
                uri=True,
                timeout=SQLITE_TIMEOUT_S,
                check_same_thread=False,
            )
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(path, timeout=SQLITE_TIMEOUT_S)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        store = cls(conn, path)
        if not readonly:
            conn.execute("PRAGMA journal_mode = WAL")
            _check_columns(conn, path)  # before the schema script: an old table would break its indexes
            _migrate_flag_causes(conn, path)
            _migrate_audit_undo(conn, path)
            _migrate_flag_explain(conn, path)
            add_sheet_info_columns(conn, path)
            conn.executescript(SCHEMA)
            if ledger is not None and ledger.is_file() and not store.api_calls_count():
                store.import_ledger(ledger)
        return store

    def close(self) -> None:
        """Close this connection (the writer's, or a reader's)."""
        self.conn.close()

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """One transaction: committed on success, rolled back on any error."""
        with self.conn:
            yield self.conn

    def rows(self, sql: str, *args: Any) -> list[Row]:
        """Rows of a read query as dicts (read-only use by commands and evals)."""
        return [dict(r) for r in self.conn.execute(sql, args)]

    # --- runs and sheets ------------------------------------------------------------------------------------
    def create_run(
        self,
        run_id: str,
        *,
        corpus: str,
        prompt_version: str,
        effort: str,
        commit: str,
        n_found: int = 0,
        n_sheets: int = 0,
        est_usd: float = 0.0,
    ) -> None:
        """A new run row (status running); an existing run id is left as it is (resume)."""
        row = {
            "id": run_id,
            "started_at": now(),
            "corpus": corpus,
            "prompt_version": prompt_version,
            "effort": effort,
            "commit_hash": commit,
            "status": "running",
            "n_found": n_found,
            "n_sheets": n_sheets,
            "est_usd": est_usd,
        }
        with self.tx() as c:
            _insert(c, "runs", row, ignore=True)

    def set_run_status(self, run_id: str, status: RunStatus) -> None:
        """05 runs.status; done/failed/paused_budget also set finished_at (03 §1)."""
        finished = now() if status in FINAL_RUN_STATUSES else None
        with self.tx() as c:
            _update(c, "runs", {"status": status, "finished_at": finished}, "id = ?", run_id)

    def run(self, run_id: str) -> Row | None:
        """The 05 runs row, or None."""
        rows = self.rows("SELECT * FROM runs WHERE id = ?", run_id)
        return rows[0] if rows else None

    def upsert_sheet(
        self,
        run_id: str,
        *,
        sha256: str,
        path: Path,
        catalog_file: str,
        vendor: str = "",
        pages: int | None = None,
        has_text: bool | None = None,
        status: StoredSheetStatus = "queued",
    ) -> int:
        """The sheet's id in this run; a sheet already stored (same run + sha256) keeps its row and status."""
        row = {
            "run_id": run_id,
            "sha256": sha256,
            "path": str(path),
            "vendor": vendor,
            "catalog_file": catalog_file,
            "pages": pages,
            "has_text": has_text,
            "status": status,
        }
        with self.tx() as c:
            _insert(c, "sheets", row, ignore=True)
            found = c.execute("SELECT id FROM sheets WHERE run_id = ? AND sha256 = ?", (run_id, sha256))
            return int(found.fetchone()["id"])

    def set_sheet_status(self, sheet_id: int, status: StoredSheetStatus, error: str | None = None) -> None:
        """05 sheets.status (queued → running → retrying → done | error, 03 §1), with its error text."""
        with self.tx() as c:
            _update(c, "sheets", {"status": status, "error": error}, "id = ?", sheet_id)

    def sheets(self, run_id: str, *, status: StoredSheetStatus | None = None) -> list[Row]:
        """The run's 05 sheets rows in id order, optionally one status."""
        if status is None:
            return self.rows("SELECT * FROM sheets WHERE run_id = ? ORDER BY id", run_id)
        return self.rows("SELECT * FROM sheets WHERE run_id = ? AND status = ? ORDER BY id", run_id, status)

    def write_result(
        self,
        sheet_id: int,
        result: SheetResult,
        *,
        fields: list[FieldRow] | None = None,
        code_flags: Sequence[CodeFlag] = (),
        sheet_extra: Mapping[str, Any] | None = None,
        ember_flags: Sequence[Mapping[str, Any]] | None = None,
    ) -> None:
        """Store one finished sheet in one transaction: totals, 15 fields, flags, tool calls (05 §1, §3).

        Re-writing a sheet (a redo after an error) replaces its fields, tool calls and unresolved flags.
        `fields` defaults to Ember's values as printed (normalise supplies them from U5); states are derived
        here. `sheet_extra` sets derived sheet columns (motor_type, motor_type_source, catalog_extracted,
        explosion_proof).
        """
        u = result.usage
        final = result.final if result.status == "done" else None
        totals = {
            "status": result.status,
            "turns": result.turns,
            "n_tool_calls": len(result.tool_calls),
            "input_tokens": u["input_tokens"],
            "cached_tokens": u["cached_tokens"],
            "output_tokens": u["output_tokens"],
            "reasoning_tokens": u["reasoning_tokens"],
            "cost_usd": result.cost_usd,
            "seconds": result.seconds,
            "error": result.error,
            "finished_at": now(),
            "final_json": json.dumps(final) if final else None,  # Ember's answer: re-derivation, sealed eval
            **(sheet_extra or {}),
        }
        rows = (fields if fields is not None else _raw_fields(final["fields"])) if final else []
        if final and sorted(r["field"] for r in rows) != sorted(FIELDS):
            raise BacklogError(f"sheet {sheet_id}: a done sheet needs exactly the 15 fields (05 §3)")
        with self.tx() as c:
            resolved = c.execute(
                "SELECT COUNT(*) FROM flags WHERE sheet_id = ? AND status NOT IN ('open', 'info')",
                (sheet_id,),
            ).fetchone()[0]
            if resolved:  # only unreviewed sheets are redone (03 §1); a redo would overwrite reviewed values
                raise BacklogError(f"sheet {sheet_id} has {resolved} resolved flags; it can't be re-written")
            c.execute("DELETE FROM fields WHERE sheet_id = ?", (sheet_id,))
            c.execute("DELETE FROM tool_calls WHERE sheet_id = ?", (sheet_id,))
            c.execute("DELETE FROM flags WHERE sheet_id = ? AND status IN ('open', 'info')", (sheet_id,))
            _update(c, "sheets", totals, "id = ?", sheet_id)
            for call in result.tool_calls:
                row = _pick(call, TOOL_CALL_COLUMNS)  # named columns only (never keys from data)
                _insert(
                    c,
                    "tool_calls",
                    {
                        **row,
                        "sheet_id": sheet_id,
                        "args": json.dumps(call["args"]),
                        "result": json.dumps(call["result"]),
                    },
                )
            for r in rows:
                _insert(c, "fields", {**_pick(r, FIELD_COLUMNS), "sheet_id": sheet_id, "state": "blank"})
            # Ember's flags as filtered (flag_filters, Nov 29), else as Ember returned them
            for flag in (ember_flags if ember_flags is not None else final["flags"]) if final else []:
                _insert_flag(c, sheet_id, flag, "ember")  # type: ignore[arg-type]
            for code_flag in code_flags if final else ():
                _insert_flag(c, sheet_id, code_flag, "code")
            _refresh_states(c, sheet_id)

    def rederive(
        self,
        sheet_id: int,
        fields: Sequence[FieldRow],
        code_flags: Sequence[CodeFlag],
        sheet_extra: Mapping[str, Any],
        ember_flags: Sequence[Mapping[str, Any]] | None = None,
    ) -> None:
        """Replace a done sheet's code-derived data (fields, code flags, derived columns) from new code ($0).

        Ember's flags, tool calls and totals stay. A field with a resolved flag keeps its reviewed row, and
        no new code flag is made for it (Bhargavi, Nov 28: re-derivation after a resume at a new commit).
        """
        with self.tx() as c:
            reviewed = {
                r[0]
                for r in c.execute(
                    "SELECT field FROM flags WHERE sheet_id = ? AND status NOT IN ('open', 'info')",
                    (sheet_id,),
                )
            }
            c.execute(
                "DELETE FROM flags WHERE sheet_id = ? AND source = 'code' AND status IN ('open', 'info')",
                (sheet_id,),
            )
            for r in fields:
                if r["field"] in reviewed:
                    continue
                c.execute("DELETE FROM fields WHERE sheet_id = ? AND field = ?", (sheet_id, r["field"]))
                _insert(c, "fields", {**_pick(r, FIELD_COLUMNS), "sheet_id": sheet_id, "state": "blank"})
            if ember_flags is not None:  # the flag filters re-run too: Ember flags are updated in place
                _refilter_ember_flags(c, sheet_id, ember_flags)
            for f in code_flags:
                if f["field"] not in reviewed:
                    _insert_flag(c, sheet_id, f, "code")
            if sheet_extra:
                _update(c, "sheets", dict(sheet_extra), "id = ?", sheet_id)
            _refresh_states(c, sheet_id)

    def record_commits(self, run_id: str, *, rederived: str | None = None) -> dict[str, Any]:
        """runs.commits: which commit made the Ember calls for how many sheets; which re-derived them all."""
        run = self.run(run_id) or {}
        record: dict[str, Any] = json.loads(run.get("commits") or "{}")
        ember = {
            r[0]: r[1]
            for r in self.conn.execute(
                "SELECT ember_commit, COUNT(*) FROM sheets WHERE run_id = ? AND ember_commit IS NOT NULL"
                " GROUP BY 1",
                (run_id,),
            )
        }
        record["ember"] = ember
        if rederived is not None:
            record["rederived"] = {"commit": rederived, "at": now()}
        with self.tx() as c:
            _update(c, "runs", {"commits": json.dumps(record, sort_keys=True)}, "id = ?", run_id)
        return record

    def replace_code_flags(
        self,
        sheet_id: int,
        flags: Sequence[CodeFlag],
        *,
        types: Sequence[str] | None = None,
        detail_has: str | None = None,
        detail_lacks: str | None = None,
    ) -> None:
        """Replace this sheet's unresolved code-made flags (only of `types`, if given); resolved ones stay.

        TRD §2.6 register-compare replaces the register flags and leaves e.g. normalise's motor-type flag.
        `detail_has` / `detail_lacks` limit it to flags whose detail does / doesn't contain that text (one
        register's flags, or every register's but the `run:` ones; Phase 4 U4).
        """
        sql = "DELETE FROM flags WHERE sheet_id = ? AND source = 'code' AND status IN ('open', 'info')"
        args: list[Any] = [sheet_id]
        if types is not None:
            sql += f" AND type IN ({', '.join('?' for _ in types)})"
            args += list(types)
        if detail_has is not None:
            sql += " AND instr(detail, ?) > 0"
            args.append(detail_has)
        if detail_lacks is not None:
            sql += " AND instr(detail, ?) = 0"
            args.append(detail_lacks)
        with self.tx() as c:
            c.execute(sql, args)
            for f in flags:
                _insert_flag(c, sheet_id, f, "code")
            _refresh_states(c, sheet_id)

    def set_register_values(self, sheet_id: int, values: Mapping[str, str | None]) -> None:
        """05 fields.register_value for this sheet's fields (plan Q17); a field not in `values` gets NULL."""
        with self.tx() as c:
            c.execute("UPDATE fields SET register_value = NULL WHERE sheet_id = ?", (sheet_id,))
            for name, value in values.items():
                _update(c, "fields", {"register_value": value}, "sheet_id = ? AND field = ?", sheet_id, name)

    def set_sheet_info(
        self, sheet_id: int, *, description: str | None, text_source: str, source_url: str | None
    ) -> None:
        """05 sheets.description / text_source / source_url (Phase 3 backfill, $0); nothing else changes."""
        values = {"description": description, "text_source": text_source, "source_url": source_url}
        with self.tx() as c:
            _update(c, "sheets", values, "id = ?", sheet_id)

    def set_source_url(self, sheet_id: int, source_url: str) -> None:
        """05 sheets.source_url only (a cross-vendor sheet's PDF URL from eval/xvendor/manifest.csv, Phase 4
        U6b, $0); nothing else changes."""
        with self.tx() as c:
            _update(c, "sheets", {"source_url": source_url}, "id = ?", sheet_id)

    def field_rows(self, sheet_id: int) -> list[FieldRow]:
        """The stored 15 field rows of a sheet (register-compare re-runs on these, TRD §2.6)."""
        rows = self.rows("SELECT * FROM fields WHERE sheet_id = ? ORDER BY field", sheet_id)
        return [
            FieldRow(
                field=r["field"],
                value_raw=r["value_raw"],
                value_norm=r["value_norm"],
                unit=r["unit"],
                page=r["page"],
                from_image=bool(r["from_image"]),
                judgement=bool(r["judgement"]),
                register_value=r["register_value"],
                page_check=None if r["page_check"] is None else bool(r["page_check"]),
            )
            for r in rows
        ]

    # --- review ---------------------------------------------------------------------------------------------
    def queue(self, run_id: str, *, type_: str | None = None, field: str | None = None) -> list[Row]:
        """Open queued flags of a run (03 §2) with the sheet's catalog, oldest first."""
        sql = (
            "SELECT flags.*, sheets.catalog_file FROM flags JOIN sheets ON sheets.id = flags.sheet_id"
            " WHERE sheets.run_id = ? AND flags.status = 'open'"
        )
        args: list[Any] = [run_id]
        for column, value in (("flags.type", type_), ("flags.field", field)):
            if value:
                sql += f" AND {column} = ?"
                args.append(value)
        return self.rows(sql + " ORDER BY flags.id", *args)

    def resolve_flag(self, flag_id: int, action: ResolveAction, value: str | None = None) -> None:
        """Resolve an open queued flag: field value set, flag status set, exactly one audit row (03 §2).

        accept → Ember's chosen value; other → the other value; edit → `value`; not_in_doc → "".
        Skip is not a call: it changes nothing and writes no audit row.
        """
        self.resolve_flags([flag_id], action, value)

    def resolve_flags(self, flag_ids: Sequence[int], action: ResolveAction, value: str | None = None) -> None:
        """Resolve a queue item (Phase 3 plan D3: flags of one sheet + field with the same value pair) in one
        transaction: each flag gets its status and exactly one audit row, all with the field's value from
        before the item was resolved. Refused as a whole if any flag isn't open or they differ in sheet,
        field or values."""
        if action == "edit" and value is None:
            raise BacklogError("edit needs a value")
        with self.tx() as c:
            _write_lock(c)
            flags = [c.execute("SELECT * FROM flags WHERE id = ?", (i,)).fetchone() for i in flag_ids]
            if not flags or any(f is None or f["status"] != "open" for f in flags):
                raise BacklogError(f"flags {list(flag_ids)} are not all open queued flags")
            _resolve_item(c, flags, action, value, now(), None)

    def resolve_pattern(
        self, run_id: str, type_: str, cause: str, action: ResolveAction
    ) -> tuple[str, int, int]:
        """Phase 4 U3: every OPEN queue item of the run with this type and cause, resolved with `action` in
        one transaction (resolved items untouched); one audit row per flag, all with one new bulk_id.
        Returns (bulk_id, items, flags)."""
        if action == "edit":
            raise BacklogError("a pattern can't be edited to one value; use accept, other or not_in_doc")
        with self.tx() as c:
            _write_lock(c)
            rows = c.execute(
                "SELECT flags.* FROM flags JOIN sheets ON sheets.id = flags.sheet_id WHERE sheets.run_id = ?"
                f" AND flags.status = 'open' AND flags.type IN ({','.join('?' * len(QUEUED_TYPES))})"
                " ORDER BY flags.id",
                (run_id, *QUEUED_TYPES),
            ).fetchall()
            cards: dict[tuple[Any, ...], list[sqlite3.Row]] = {}
            for f in rows:
                cards.setdefault(
                    (f["sheet_id"], f["field"], f["type"], f["chosen_value"], f["other_value"]), []
                )
                cards[(f["sheet_id"], f["field"], f["type"], f["chosen_value"], f["other_value"])].append(f)
            # a card belongs to its first flag's cause, as the queue files it (queue_view): never split a card
            items = {k: fs for k, fs in cards.items() if fs[0]["type"] == type_ and fs[0]["cause"] == cause}
            rows = [f for fs in items.values() for f in fs]
            if not rows:
                raise BacklogError(f"no open queue items for {type_} / {cause} in run {run_id}")
            bulk_id = f"bulk-{uuid.uuid4().hex[:12]}"
            ts = now()
            for flags in items.values():
                _resolve_item(c, flags, action, None, ts, bulk_id)
        return bulk_id, len(items), len(rows)

    def undo_bulk(self, bulk_id: str) -> int:
        """Undo a pattern action: each of its flags goes back to open with the field's value from before, and
        gets one `undo` audit row (before/after filled, same bulk_id). Refused as a whole if it was undone
        already, or if anything touched one of its sheet + fields since (review U3): a flag of it changed, a
        later audit row on that sheet + field, or the field's value isn't the bulk's (queries.undo_problem).
        Returns the number of flags reopened."""
        with self.tx() as c:
            _write_lock(c)
            problem = undo_problem(c, bulk_id)
            if problem:
                raise BacklogError(problem)
            rows = c.execute("SELECT * FROM audit WHERE bulk_id = ? ORDER BY id", (bulk_id,)).fetchall()
            fields: dict[tuple[int, str], str | None] = {}  # (sheet, field) -> its value before the bulk
            for r in rows:
                f = c.execute("SELECT sheet_id, field FROM flags WHERE id = ?", (r["flag_id"],)).fetchone()
                fields.setdefault((f["sheet_id"], f["field"]), r["before"])
            ts = now()
            for r in rows:
                reopened = {"status": "open", "resolved_at": None, "value_before": None, "value_after": None}
                _update(c, "flags", reopened, "id = ?", r["flag_id"])
                undo = {"action": "undo", "before": r["after"], "after": r["before"], "bulk_id": bulk_id}
                _insert(c, "audit", {"ts": ts, "flag_id": r["flag_id"], **undo})
            for (sheet_id, field), before in fields.items():
                if before is not None:
                    _set_field_value(c, sheet_id, field, before)
                _refresh_states(c, sheet_id)
        return len(rows)

    def set_explanation(self, flag_id: int, result: ExplainResult) -> None:
        """Store one F12 explanation on its register_mismatch flag (TRD §2.7, Phase 4 U9)."""
        values = {"explain_reason": result["reason"], "explain_text": result["text"],
                  "explain_page": result["page"], "explain_verified": int(result["verified"]),
                  "explain_version": result["version"]}  # fmt: skip
        with self.tx() as c:
            _update(c, "flags", values, "id = ? AND type = 'register_mismatch'", flag_id)

    # --- money ----------------------------------------------------------------------------------------------
    def add_api_call(self, row: ApiCallRow, *, sheet_id: int | None = None) -> None:
        """One api_calls row with the same cost as its ledger line (05 §3), added to the run's spent_usd."""
        with self.tx() as c:
            _insert_api_call(c, row, sheet_id)

    def import_ledger(self, ledger: Path) -> int:
        """Phase 1 spend into the store (plan Q5): every api_call ledger line, a done run row per run id.

        Phase 1 used the catalog as sheet id, which is not a store sheet: imported rows keep sheet_id NULL
        (the catalog stays in the ledger line).
        """
        if self.api_calls_count():
            raise BacklogError("the ledger is imported only into a store with no api_calls (plan Q5)")
        lines = ledger.read_text(encoding="utf-8").splitlines()
        calls = [r for r in (json.loads(x) for x in lines if x.strip()) if r.get("kind") == "api_call"]
        with self.tx() as c:
            for run_id in sorted({r["run_id"] for r in calls if r.get("run_id")}):
                ts = sorted(r["ts"] for r in calls if r.get("run_id") == run_id)
                commit = run_id.rsplit("-", 1)[-1]  # Phase 1 run ids are eval-dev-<commit>
                run = {
                    "id": run_id,
                    "started_at": ts[0],
                    "finished_at": ts[-1],
                    "commit_hash": commit,
                    **IMPORTED_RUN,
                }
                _insert(c, "runs", run, ignore=True)
            for r in calls:
                _insert_api_call(c, r, None)
        return len(calls)

    def api_calls_count(self) -> int:
        """Number of api_calls rows (0 = a store the ledger hasn't been imported into)."""
        return int(self.conn.execute("SELECT COUNT(*) FROM api_calls").fetchone()[0])

    def api_calls_total(self, run_id: str | None = None) -> float:
        """Sum of api_calls.cost_usd, all or one run (05 §3 invariants)."""
        if run_id is None:
            return float(self.conn.execute("SELECT COALESCE(SUM(cost_usd), 0) FROM api_calls").fetchone()[0])
        sql = "SELECT COALESCE(SUM(cost_usd), 0) FROM api_calls WHERE run_id = ?"
        return float(self.conn.execute(sql, (run_id,)).fetchone()[0])

    # --- register -------------------------------------------------------------------------------------------
    def add_register_rows(self, rows: Sequence[RegisterRow], *, sealed_lock: Path) -> int:
        """Load register rows; sealed rows only once eval/sealed.lock exists (05 §3, CLAUDE.md §2.5)."""
        if any(r["source"] == SEALED_SOURCE for r in rows) and not sealed_lock.exists():
            raise SealViolation(f"sealed register rows refused: {sealed_lock} does not exist")
        with self.tx() as c:
            for r in rows:
                c.execute(
                    "INSERT OR REPLACE INTO register (catalog, field, value, source) VALUES (?, ?, ?, ?)",
                    (r["catalog"], r["field"], r["value"], r["source"]),
                )
        return len(rows)

    def register_rows(self, catalog: str, *, with_runs: bool = False) -> list[RegisterRow]:
        """Register rows for one (normalised) catalog, every source (03 §4). A run's accepted values (source
        `run:<id>`, Phase 4 U4) only with `with_runs`: they are compared only when named (revisions), never
        by a run, rederive or a plain register-compare."""
        runs = "" if with_runs else " AND source NOT LIKE 'run:%'"
        sql = f"SELECT catalog, field, value, source, rowid FROM register WHERE catalog = ?{runs}"
        sql += " ORDER BY field, source"
        found = list(self.conn.execute(sql, (catalog,)))
        rows = [RegisterRow(catalog=r[0], field=r[1], value=r[2], source=r[3]) for r in found]
        if with_runs:  # a named compare (revisions) sees every row as stored
            return rows
        # Phase 4 U11 (Bhargavi, Dec 1): a value a person approved (source `approved:<date> (<run>)`, from
        # "Check a new datasheet") overrides the older values of your records for that motor and field; the
        # latest approval (the last row written) wins. The older rows stay in the table, the change in audit.
        latest: dict[str, tuple[int, int]] = {}  # field -> (rowid, index in rows)
        for i, (r, raw) in enumerate(zip(rows, found, strict=True)):
            if r["source"].startswith(APPROVED_PREFIX) and raw[4] > latest.get(r["field"], (-1, -1))[0]:
                latest[r["field"]] = (raw[4], i)
        if not latest:
            return rows
        return [r for i, r in enumerate(rows) if r["field"] not in latest or latest[r["field"]][1] == i]

    # --- summary --------------------------------------------------------------------------------------------
    def run_summary(self, run_id: str) -> Row:
        """Counts by status, spend, $/sheet, cached share, flags by type → cause → status (03 §1 run done)."""
        c = self.conn
        sql = "SELECT status, COUNT(*) FROM sheets WHERE run_id = ? GROUP BY status"
        by_status = {r[0]: r[1] for r in c.execute(sql, (run_id,))}
        tok = c.execute(
            "SELECT COALESCE(SUM(input_tokens), 0), COALESCE(SUM(cached_tokens), 0),"
            " COALESCE(SUM(cost_usd), 0)"
            " FROM sheets WHERE run_id = ? AND status = 'done'",
            (run_id,),
        ).fetchone()
        flags = c.execute(
            "SELECT f.type, f.cause, f.status, COUNT(*) FROM flags f JOIN sheets s ON s.id = f.sheet_id"
            " WHERE s.run_id = ? GROUP BY 1, 2, 3 ORDER BY 1, 2, 3",
            (run_id,),
        )
        done = by_status.get("done", 0)
        return {
            "run_id": run_id,
            "by_status": by_status,
            "spent_usd": self.api_calls_total(run_id),
            "per_sheet_usd": tok[2] / done if done else 0.0,
            "cached_share": tok[1] / tok[0] if tok[0] else 0.0,
            "flags": [{"type": f[0], "cause": f[1], "status": f[2], "n": f[3]} for f in flags],
        }


_Job = tuple[Callable[..., Any], tuple[Any, ...], dict[str, Any], "asyncio.Future[Any]"]


class Writer:
    """The one writer task (07 §3): `await writer.call(Store.method, *args, **kwargs)`, run in order."""

    def __init__(self, store: Store) -> None:
        self.store = store
        self._queue: asyncio.Queue[_Job | None] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> "Writer":
        self._task = asyncio.create_task(self._drain(), name="store-writer")
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self._queue.put(None)
        if self._task is not None:
            await self._task

    async def call(self, fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        future: asyncio.Future[T] = asyncio.get_running_loop().create_future()
        await self._queue.put((fn, args, kwargs, future))
        return await future

    async def _drain(self) -> None:
        while (job := await self._queue.get()) is not None:
            fn, args, kwargs, future = job
            # A caller cancelled while its job was queued (Ctrl+C, a cancelled task): skip it, keep serving.
            if future.cancelled():
                continue
            try:
                result = fn(self.store, *args, **kwargs)
            except Exception as exc:  # handed to the awaiting caller, which logs or re-raises it
                if not future.done():
                    future.set_exception(exc)
            else:
                if not future.done():
                    future.set_result(result)


def _pick(row: Mapping[str, Any], columns: Sequence[str]) -> dict[str, Any]:
    """Only the named columns of a row: SQL column names always come from code, never from data keys."""
    return {k: row[k] for k in columns}


def describe_commits(run: dict[str, Any]) -> str:
    """runs.commits for people: which commit made the Ember calls for how many sheets; the re-derivation."""
    record = json.loads(run.get("commits") or "{}")
    ember = ", ".join(f"{c} ({n} sheets)" for c, n in sorted(record.get("ember", {}).items())) or "none yet"
    again = record.get("rederived")
    tail = f"; all done sheets re-derived by {again['commit']} at {again['at']}" if again else ""
    return f"Ember calls by {ember}{tail}"


def open_store(settings: config.Settings) -> Store:
    """The product's store (05 §2: DATA_DIR/backlog.sqlite), with the ledger import of plan Q5."""
    return Store.open(settings.store_path, ledger=settings.ledger_path)


def _raw_fields(values: Mapping[str, Any]) -> list[FieldRow]:
    """Ember's values as stored before normalise (U5): value_norm = value_raw, no unit, nothing derived."""
    rows = []
    for name in FIELDS:
        value, page = str(values[name]["value"]), int(values[name]["page"])
        rows.append(
            FieldRow(
                field=name,
                value_raw=value,
                value_norm=value,
                unit="",
                page=page,
                from_image=False,
                judgement=False,
                register_value=None,
                page_check=None,
            )
        )
    return rows


def _insert_flag(c: sqlite3.Connection, sheet_id: int, f: Flag | CodeFlag, source: FlagSource) -> None:
    row = _pick(f, FLAG_COLUMNS)  # named columns only
    _insert(
        c,
        "flags",
        {**row, "sheet_id": sheet_id, "source": source, "status": flag_status(f["type"], f["cause"])},
    )


REQUIRED_COLUMNS = {"sheets": {"final_json", "ember_commit"}, "runs": {"commits", "commit_hash"}}


def _migrate_flag_causes(conn: sqlite3.Connection, path: Path) -> None:
    """A flags table made before the filter causes (Nov 29) is rebuilt with the new CHECK, once.

    SQLite can't alter a CHECK constraint, so the table is copied: a backup of the whole store goes to
    DATA_DIR/archive/ first, then flags_new (same columns, new CHECK) takes every row in one transaction,
    keeping ids (audit rows refer to them). Every other table is untouched.
    """
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'flags'").fetchone()
    if row is None or "wrong_branch" in row[0]:
        return
    backup = backup_store(conn, path, "flag-causes")
    conn.execute("PRAGMA foreign_keys = OFF")  # the copy keeps ids; audit's references stay valid
    try:
        with conn:
            conn.execute(
                "DROP TABLE IF EXISTS flags_new"
            )  # a failed earlier try's leftover (DDL autocommits)
            conn.execute(FLAGS_TABLE.replace("CREATE TABLE IF NOT EXISTS flags", "CREATE TABLE flags_new"))
            cols = ", ".join(r[1] for r in conn.execute("PRAGMA table_info(flags)"))  # an older flags table
            conn.execute(f"INSERT INTO flags_new ({cols}) SELECT {cols} FROM flags")
            conn.execute("DROP TABLE flags")
            conn.execute("ALTER TABLE flags_new RENAME TO flags")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
    log.info("flags table migrated for the filter causes; backup %s", backup, extra={"event": "migration"})


def _write_lock(c: sqlite3.Connection) -> None:
    """Take the write lock before reading what will be changed (review U3): two writers can't both see a
    flag open and both resolve it. Waits up to the connection timeout for another writer."""
    if not c.in_transaction:
        c.execute("BEGIN IMMEDIATE")


def _resolve_item(
    c: sqlite3.Connection,
    flags: Sequence[sqlite3.Row],
    action: ResolveAction,
    value: str | None,
    ts: str,
    bulk_id: str | None,
) -> None:
    """One queue item (flags of one sheet + field + type + value pair), each flag one audit row."""
    shape = {(f["sheet_id"], f["field"], f["type"], f["chosen_value"], f["other_value"]) for f in flags}
    if len(shape) != 1:
        raise BacklogError(f"flags {[f['id'] for f in flags]} are not one queue item")
    first = flags[0]
    after = str({"accept": first["chosen_value"], "other": first["other_value"], "edit": value,
                 "not_in_doc": ""}[action])  # fmt: skip
    key = (first["sheet_id"], first["field"])
    field = c.execute("SELECT value_raw FROM fields WHERE sheet_id = ? AND field = ?", key).fetchone()
    before = field["value_raw"] if field else None
    for f in flags:
        resolved = {"status": ACTION_STATUS[action], "resolved_at": ts, "value_before": before,
                    "value_after": after}  # fmt: skip
        _update(c, "flags", resolved, "id = ?", f["id"])
        _insert(c, "audit", {"ts": ts, "flag_id": f["id"], "action": action, "before": before, "after": after,
                             "bulk_id": bulk_id})  # fmt: skip
    if field is not None:
        _set_field_value(c, first["sheet_id"], first["field"], after)
    _refresh_states(c, first["sheet_id"])


def _set_field_value(c: sqlite3.Connection, sheet_id: int, field: str, value: str) -> None:
    """A field's printed value, its normalised value (plan U5) and the sheet columns derived from it."""
    norm, _unit = normalise_value(field, value)
    _update(
        c, "fields", {"value_raw": value, "value_norm": norm}, "sheet_id = ? AND field = ?", sheet_id, field
    )
    derived = derived_sheet_columns(field, value)
    if derived:
        _update(c, "sheets", derived, "id = ?", sheet_id)


def _migrate_audit_undo(conn: sqlite3.Connection, path: Path) -> None:
    """An audit table made before Phase 4 U3 gets the `undo` action and `bulk_id` (05), once.

    As _migrate_flag_causes: a backup of the whole store first, then audit_new (new CHECK + bulk_id NULL)
    takes every row with its id, in one transaction; every other table is untouched.
    """
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'audit'").fetchone()
    if row is None or "bulk_id" in row[0]:
        return
    backup = backup_store(conn, path, "audit-undo")
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        with conn:
            conn.execute("DROP TABLE IF EXISTS audit_new")
            conn.execute(AUDIT_TABLE.replace("CREATE TABLE IF NOT EXISTS audit", "CREATE TABLE audit_new"))
            conn.execute(
                "INSERT INTO audit_new (id, ts, flag_id, action, before, after)"
                " SELECT id, ts, flag_id, action, before, after FROM audit"
            )
            conn.execute("DROP TABLE audit")
            conn.execute("ALTER TABLE audit_new RENAME TO audit")
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
    log.info("audit table migrated for undo + bulk_id; backup %s", backup, extra={"event": "migration"})


def _migrate_flag_explain(conn: sqlite3.Connection, path: Path) -> None:
    """A flags table made before Phase 4 U9 gets the five explain_* columns (05), once: a backup of the whole
    store first, then ALTER TABLE ADD COLUMN for each one missing (rows, ids and every other column kept)."""
    have = {r[1] for r in conn.execute("PRAGMA table_info(flags)")}
    if not have or set(EXPLAIN_COLUMNS) <= have:  # each ALTER commits alone: a half-done one is finished
        return
    backup = backup_store(conn, path, "flag-explain")
    with conn:
        for name, kind in EXPLAIN_COLUMNS.items():
            if name not in have:
                conn.execute(f"ALTER TABLE flags ADD COLUMN {name} {kind}")
    log.info("flags table gets the explain columns; backup %s", backup, extra={"event": "migration"})


def _check_columns(conn: sqlite3.Connection, path: Path) -> None:
    """A store made by an older schema is refused clearly (no migrations framework, 05 / plan U1)."""
    for table, needed in REQUIRED_COLUMNS.items():
        have = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        missing = needed - have if have else set()  # a table not made yet is made by the schema script
        if missing:
            raise ConfigError(
                f"{path} was made by an older version (no {table}.{', '.join(sorted(missing))}); "
                "move it to archive/ and run again"
            )


def derived_sheet_columns(field: str, value: str) -> dict[str, Any]:
    """Sheet columns derived from a field (05 sheets; TRD §2.5): kept in step when a flag is resolved."""
    if field == "enclosure":
        return {"explosion_proof": explosion_proof(value)}
    if field == "catalog_number":
        return {"catalog_extracted": catalog_key(value) or None}
    return {}


def _refilter_ember_flags(
    c: sqlite3.Connection, sheet_id: int, ember_flags: Sequence[Mapping[str, Any]]
) -> None:
    """Re-derive: each stored, unresolved Ember flag takes the cause/status/detail its filtered twin now has.

    Matched on Ember's own values (field, type, values, pages), so ids stay (audit and screens keep them)
    and no flag is ever deleted; a resolved flag is left exactly as reviewed.
    Ember's answer is the same, so every stored flag has its twin; one that doesn't keeps what it had.
    """
    twins: dict[tuple[Any, ...], list[Mapping[str, Any]]] = {}
    for f in ember_flags:
        twins.setdefault(_flag_key(_unfiltered(dict(f))), []).append(f)
    rows = c.execute("SELECT * FROM flags WHERE sheet_id = ? AND source = 'ember' ORDER BY id", (sheet_id,))
    for row in rows.fetchall():  # every Ember flag takes its twin, so a resolved one can't lend it out
        stored = dict(row)
        # the stored detail may carry an earlier filter's prefix; Ember's type/cause are in it then
        candidates = twins.get(_flag_key(_unfiltered(stored))) or []
        if not candidates:
            continue
        twin = candidates.pop(0)
        if stored["status"] not in ("open", "info"):
            continue  # resolved: left exactly as reviewed
        values = {
            "cause": twin["cause"],
            "detail": twin["detail"],
            "status": flag_status(twin["type"], twin["cause"]),
        }
        _update(c, "flags", values, "id = ?", stored["id"])


def _flag_key(f: Mapping[str, Any]) -> tuple[Any, ...]:
    """Ember's flag as returned (all of it: two flags may differ only in cause or detail)."""
    return (
        f["field"], f["type"], f["cause"], f["detail"],
        f["chosen_value"], f["chosen_page"], f["other_value"], f["other_page"],
    )  # fmt: skip


def _unfiltered(stored: dict[str, Any]) -> dict[str, Any]:
    """A stored Ember flag as Ember returned it (a filter changes cause and detail, never the values)."""
    split = split_filter_note(str(stored["detail"]))
    if split is None:
        return stored
    ember_type, ember_cause, detail = split
    return {**stored, "type": ember_type, "cause": ember_cause, "detail": detail}


def _refresh_states(c: sqlite3.Connection, sheet_id: int) -> None:
    """05 §1: flagged ⇔ an open queued flag on the field; else blank if the value is ""; else accepted."""
    c.execute(
        "UPDATE fields SET state = CASE WHEN EXISTS (SELECT 1 FROM flags f WHERE f.sheet_id = fields.sheet_id"
        " AND f.field = fields.field AND f.status = 'open') THEN 'flagged' WHEN value_raw = '' THEN 'blank'"
        " ELSE 'accepted' END WHERE sheet_id = ?",
        (sheet_id,),
    )


def _insert_api_call(c: sqlite3.Connection, row: Mapping[str, Any], sheet_id: int | None) -> None:
    columns = ("run_id", "purpose", "turn", "ts", "cost_usd", "assumed_billed", "trace_ref")
    _insert(
        c,
        "api_calls",
        {
            **{k: row[k] for k in columns},
            "sheet_id": sheet_id,
            "http_status": str(row["http_status"]),
            "usage": json.dumps(row["usage"]),
        },
    )
    if row["run_id"] is not None:
        c.execute("UPDATE runs SET spent_usd = spent_usd + ? WHERE id = ?", (row["cost_usd"], row["run_id"]))
