"""The review queue as the screens show it (Phase 3 U2, plan D3, D4, D11): items grouped type → cause.

An item = the open queued flags with the same sheet, field, type and value pair (CCPX18346T's p2-vs-p6
and p2-vs-p8 enclosure flags are one card; Page B lists both pages). It carries the linked open
register_mismatch, the enclosure meanings from `normalise` (code, never free text) and, for a check_fail,
the check results the tool returned to Ember. Read-only (L2), split from queries.py for size.
"""

import re
import sqlite3
from typing import Any

from backlog.intake import _norm_catalog as catalog_key  # 03 §4: one catalog rule (= register.py)
from backlog.models import (
    CAUSE_LABELS,
    AppliedPattern,
    CheckOut,
    EnclosureMeaning,
    Explanation,
    QueueCause,
    QueueGroup,
    QueueItem,
    QueueOut,
    RegisterNote,
    Revision,
    StoredFlagCause,
    StoredFlagType,
)
from backlog.normalise import enclosure_family, explosion_proof
from backlog.queries import QUEUED_TYPES, marks, stored_json, undo_problem

TYPE_ORDER = {t: i for i, t in enumerate(QUEUED_TYPES)}


def queue(
    conn: sqlite3.Connection,
    run_id: str,
    *,
    type_: str | None = None,
    field: str | None = None,
    cause: str | None = None,
    vendor: str | None = None,
) -> QueueOut:
    """`GET /queue`: open queued flags as items grouped type → cause, with pattern counts (sheets with the
    cause / done sheets, both within the vendor filter when one is set)."""
    where = [f"s.run_id = ? AND f.status = 'open' AND f.type IN ({marks(len(QUEUED_TYPES))})"]
    args: list[Any] = [run_id, *QUEUED_TYPES]
    for column, value in (("f.type", type_), ("f.field", field), ("f.cause", cause), ("s.vendor", vendor)):
        if value:
            where.append(f"{column} = ?")
            args.append(value)
    rows = conn.execute(
        "SELECT f.*, s.catalog_file, s.description, s.pages, s.catalog_extracted FROM flags f"
        f" JOIN sheets s ON s.id = f.sheet_id WHERE {' AND '.join(where)}"
        " ORDER BY s.catalog_file, f.field, f.id",
        args,
    ).fetchall()
    grouped: dict[tuple[Any, ...], list[sqlite3.Row]] = {}
    for r in rows:
        key = (r["sheet_id"], r["field"], r["type"], r["chosen_value"], r["other_value"])
        grouped.setdefault(key, []).append(r)
    items = [_item(conn, flags) for flags in grouped.values()]
    vendor_sql, vendor_args = (" AND vendor = ?", [vendor]) if vendor else ("", [])
    in_run = conn.execute(
        f"SELECT COUNT(*) FROM sheets WHERE run_id = ? AND status = 'done'{vendor_sql}",
        (run_id, *vendor_args),
    ).fetchone()[0]
    by_type: dict[StoredFlagType, dict[StoredFlagCause, list[QueueItem]]] = {}
    for item in items:
        by_type.setdefault(item.type, {}).setdefault(item.cause, []).append(item)
    applied = applied_patterns(conn, run_id)
    for t, c in applied:  # a pattern applied to every card still shows its line ("applied to N · Undo")
        if (not type_ or t == type_) and (not cause or c == cause) and not field and not vendor:
            by_type.setdefault(t, {}).setdefault(c, [])
    groups = []
    for t in sorted(by_type, key=lambda x: TYPE_ORDER[x]):
        causes = [
            QueueCause(
                cause=c,
                label=CAUSE_LABELS[c],
                n_items=len(its),
                sheets_with_cause=len({i.sheet_id for i in its}),
                sheets_in_run=in_run,
                items=its,
                applied=applied.get((t, c)),
            )
            for c, its in sorted(by_type[t].items(), key=lambda kv: -len(kv[1]))
        ]
        groups.append(QueueGroup(type=t, n_items=sum(c.n_items for c in causes), causes=causes))
    return QueueOut(run_id=run_id, n_items=len(items), groups=groups)


def applied_patterns(
    conn: sqlite3.Connection, run_id: str
) -> dict[tuple[StoredFlagType, StoredFlagCause], AppliedPattern]:
    """Per (type, cause): the latest pattern action of the run that isn't undone. Its type and cause are its
    first flag's (each card's first flag carries the pattern's cause, and a bulk's lowest flag id is one).
    An audit table from before U3 (a read-only store not yet migrated) has no bulk_id: nothing applied."""
    columns = {r[1] for r in conn.execute("PRAGMA table_info(audit)")}
    if "bulk_id" not in columns:
        return {}
    rows = conn.execute(
        "SELECT a.bulk_id, MIN(a.flag_id) AS first, COUNT(DISTINCT a.flag_id) AS n_flags,"
        " SUM(a.action = 'undo') AS undone, MAX(a.id) AS last FROM audit a JOIN flags f ON f.id = a.flag_id"
        " JOIN sheets s ON s.id = f.sheet_id WHERE s.run_id = ? AND a.bulk_id IS NOT NULL GROUP BY a.bulk_id"
        " ORDER BY last",
        (run_id,),
    ).fetchall()
    out: dict[tuple[StoredFlagType, StoredFlagCause], AppliedPattern] = {}
    for r in rows:
        if r["undone"]:
            continue
        first = conn.execute("SELECT type, cause FROM flags WHERE id = ?", (r["first"],)).fetchone()
        n_items = conn.execute(
            "SELECT COUNT(*) FROM (SELECT DISTINCT f.sheet_id, f.field, f.type, f.chosen_value, f.other_value"
            " FROM audit a JOIN flags f ON f.id = a.flag_id WHERE a.bulk_id = ?)",
            (r["bulk_id"],),
        ).fetchone()[0]
        out[(first["type"], first["cause"])] = AppliedPattern(
            bulk_id=r["bulk_id"],
            n_items=n_items,
            n_flags=r["n_flags"],
            undoable=undo_problem(conn, r["bulk_id"]) is None,
        )
    return out


def _item(conn: sqlite3.Connection, flags: list[sqlite3.Row]) -> QueueItem:
    """One card. Flags in it may differ in cause (R2: one sheet); the card is filed under the first's."""
    first = flags[0]
    note = _register_note(conn, first) if first["type"] != "register_mismatch" else None
    codes = [first["chosen_value"], first["other_value"], note.value if note else ""]
    meanings = (
        [
            EnclosureMeaning(code=c, family=enclosure_family(c), explosion_proof=explosion_proof(c))
            for c in dict.fromkeys(v.strip() for v in codes if v.strip())
        ]
        if first["field"] == "enclosure"
        else []
    )
    return QueueItem(
        key="-".join(str(f["id"]) for f in flags),
        flag_ids=[f["id"] for f in flags],
        sheet_id=first["sheet_id"],
        catalog=first["catalog_file"],
        description=first["description"],
        pages=first["pages"],
        field=first["field"],
        type=first["type"],
        cause=first["cause"],
        cause_label=CAUSE_LABELS[first["cause"]],
        chosen_value=first["chosen_value"],
        chosen_pages=sorted({f["chosen_page"] for f in flags}),
        other_value=first["other_value"],
        other_pages=sorted({f["other_page"] for f in flags}),
        details=list(dict.fromkeys(f["detail"] for f in flags)),
        register_note=note,
        meanings=meanings,
        checks=recorded_checks(conn, first["sheet_id"]) if first["type"] == "check_fail" else [],
        revision=_revision(conn, first) if first["type"] == "register_mismatch" else None,
        explanation=_explanation(first),
    )


def _explanation(flag: sqlite3.Row) -> Explanation | None:
    """F12's stored explanation (register_mismatch flags only; None until explain-mismatches has run)."""
    # a read-only store not yet migrated has no explain columns (`in` on a Row tests values: keys() it is)
    has_columns = "explain_text" in flag.keys()  # noqa: SIM118
    if flag["type"] != "register_mismatch" or not has_columns or not flag["explain_text"]:
        return None
    return Explanation(
        reason=flag["explain_reason"],
        text=flag["explain_text"],
        page=flag["explain_page"] or 0,
        verified=bool(flag["explain_verified"]),
    )


def _register_note(conn: sqlite3.Connection, flag: sqlite3.Row) -> RegisterNote | None:
    """The open register_mismatch on the same sheet + field, and the register source holding that value."""
    reg = conn.execute(
        "SELECT id, other_value FROM flags WHERE sheet_id = ? AND field = ?"
        " AND type = 'register_mismatch' AND status = 'open' ORDER BY id LIMIT 1",
        (flag["sheet_id"], flag["field"]),
    ).fetchone()
    if reg is None:
        return None
    catalog = catalog_key(flag["catalog_extracted"] or flag["catalog_file"])
    sources = conn.execute(
        "SELECT DISTINCT source FROM register WHERE catalog = ? AND field = ? AND value = ? ORDER BY source",
        (catalog, flag["field"], reg["other_value"]),
    ).fetchall()
    shown = " · ".join(source_label(conn, r[0]) for r in sources) or "register"
    return RegisterNote(flag_id=reg["id"], value=reg["other_value"], source=shown)


RUN_SOURCE_PREFIX = "run:"  # = register.RUN_SOURCE_PREFIX (05: one stored form)
REVISION_DETAIL = re.compile(r"register \(run:([^)]+)\) says")


def _approved_on(conn: sqlite3.Connection, run_id: str) -> str | None:
    row = conn.execute("SELECT finished_at, started_at FROM runs WHERE id = ?", (run_id,)).fetchone()
    when = row and (row["finished_at"] or row["started_at"])
    return str(when)[:10] if when else None


def source_label(conn: sqlite3.Connection, source: str) -> str:
    """A register source as shown (05): `run:<id>` → "approved in run <id> on <date>"; others as stored."""
    if not source.startswith(RUN_SOURCE_PREFIX):
        return source
    run_id = source.removeprefix(RUN_SOURCE_PREFIX)
    on = _approved_on(conn, run_id)
    return f"approved in run {run_id}" + (f" on {on}" if on else "")


def _revision(conn: sqlite3.Connection, flag: sqlite3.Row) -> Revision | None:
    """The run whose accepted value this register_mismatch compares against, if it came from one (U4): the
    exact register is in the flag's detail, "register (run:<id>) says …" (register._compare_source)."""
    found = REVISION_DETAIL.search(flag["detail"] or "")
    if found is None:
        return None
    run_id = found.group(1)
    return Revision(run_id=run_id, approved_on=_approved_on(conn, run_id))


def recorded_checks(conn: sqlite3.Connection, sheet_id: int) -> list[CheckOut]:
    """Every check the sheet's LAST run_physics_check call returned to Ember (GATES Nov 29, CD1803R): the
    final draft's check, which Ember's flags describe. Earlier calls are on Sheet detail's timeline."""
    row = conn.execute(
        "SELECT result FROM tool_calls WHERE sheet_id = ? AND tool = 'run_physics_check'"
        " ORDER BY id DESC LIMIT 1",
        (sheet_id,),
    ).fetchone()
    result = stored_json(row["result"]) if row else None
    checks = result.get("checks", result) if isinstance(result, dict) else result
    if not isinstance(checks, list):
        return []
    return [
        CheckOut(
            check=str(c.get("check", "")), result=str(c.get("result", "")), detail=str(c.get("detail", ""))
        )
        for c in checks
        if isinstance(c, dict)
    ]
