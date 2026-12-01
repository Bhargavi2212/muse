"""Read-only queries for the API and replay (Phase 3 U2, plan D17): feed rows, paging, sheet detail, run.

Kept out of store.py (07 §3 size); the review queue is in `queue_view.py`. Every function takes a sqlite3
connection and only reads. Shapes are the pydantic models in `models.py` (07 §8), so the API, the replay
export and the generated TS types agree.
"""

import base64
import binascii
import json
import sqlite3
from collections.abc import Iterable, Sequence
from typing import Any

from backlog.flag_filters import split_filter_note
from backlog.models import (
    CAUSE_LABELS,
    Cell,
    EmberOriginal,
    FeedRow,
    FieldOut,
    FlagCount,
    FlagOut,
    RegisterSourceOut,
    RunOut,
    SheetDetail,
    SheetOut,
    SheetsPage,
    ToolCallOut,
    TrailChip,
)
from backlog.store_schema import FILTER_CAUSES

QUEUED_TYPES = ("contradiction", "register_mismatch", "check_fail")  # 03 §2 (= store.QUEUED_TYPES)
# Live table columns (LiveRun mockup): HP, Volts, Amps, RPM, Eff %, Encl
FEED_FIELDS = {
    "hp": "rated_power_hp",
    "v": "voltage_v",
    "a": "full_load_current_a",
    "rpm": "rated_speed_rpm",
    "eff": "efficiency_full_load_pct",
    "encl": "enclosure",
}
PAGE_SIZE = 100
MAX_PAGE_SIZE = 500
FILTERED = frozenset(FILTER_CAUSES.split())


class CursorError(ValueError):
    """A `cursor` the API didn't issue (answered with 422)."""


def marks(n: int) -> str:
    """`?, ?, ?` for an IN list of n values."""
    return ", ".join("?" for _ in range(n))


def stored_json(text: str | None) -> Any:
    """A stored JSON column. tool_calls.result holds the tool's output text, which for the physics check is
    itself a JSON list (JSON inside JSON); a decoded string is decoded again only when it looks like one."""
    try:
        value = json.loads(text) if text else None
    except json.JSONDecodeError:
        return text  # stored as plain text: shown as is
    if isinstance(value, str) and value.lstrip()[:1] in ("[", "{"):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


# --- feed rows ----------------------------------------------------------------------------------------------
def feed_rows(conn: sqlite3.Connection, sheet_ids: Sequence[int]) -> list[FeedRow]:
    """FeedRows for these sheets, in the order given (four queries for any number of sheets)."""
    if not sheet_ids:
        return []
    ids = list(sheet_ids)
    sheets = {r["id"]: r for r in conn.execute(f"SELECT * FROM sheets WHERE id IN ({marks(len(ids))})", ids)}
    fields: dict[int, dict[str, sqlite3.Row]] = {}
    for r in conn.execute(f"SELECT * FROM fields WHERE sheet_id IN ({marks(len(ids))})", ids):
        fields.setdefault(r["sheet_id"], {})[r["field"]] = r
    notes: dict[int, list[str]] = {}
    sql = f"SELECT sheet_id, note FROM tool_calls WHERE sheet_id IN ({marks(len(ids))}) ORDER BY id"
    for r in conn.execute(sql, ids):
        notes.setdefault(r["sheet_id"], []).append(r["note"])
    flags: dict[int, list[sqlite3.Row]] = {}
    sql = f"SELECT * FROM flags WHERE sheet_id IN ({marks(len(ids))}) ORDER BY id"
    for r in conn.execute(sql, ids):
        flags.setdefault(r["sheet_id"], []).append(r)
    return [
        _feed_row(sheets[i], fields.get(i, {}), notes.get(i, []), flags.get(i, []))
        for i in ids
        if i in sheets
    ]


def _feed_row(
    s: sqlite3.Row, fields: dict[str, sqlite3.Row], notes: list[str], flags: list[sqlite3.Row]
) -> FeedRow:
    values = {}
    for col, name in FEED_FIELDS.items():
        f = fields.get(name)
        if f is not None:
            value = f["value_raw"].strip() if name == "enclosure" else f["value_norm"]  # the printed code
            values[col] = Cell(value=value, state=f["state"])
    queued = [f for f in flags if f["status"] == "open" and f["type"] in QUEUED_TYPES]
    return FeedRow(
        id=s["id"],
        catalog=s["catalog_file"],
        status=s["status"],
        motor_type=s["motor_type"],
        n_flags_queued=len(queued),
        n_tool_calls=len(notes),
        cost_usd=s["cost_usd"],
        seconds=s["seconds"],
        error=s["error"],
        values=values,
        trail=trail(notes, flags),
    )


def info_category(flag: sqlite3.Row | dict[str, Any]) -> str:
    """The trail group of an info flag (plan D7): filtered (a flag filter's cause), register info (a code
    register flag that isn't queued), else its type (judgement, image_read, expected_variation)."""
    if flag["cause"] in FILTERED:
        return "filtered"
    if flag["type"] == "register_mismatch":
        return "register info"
    return str(flag["type"])


def trail(notes: Iterable[str], flags: Sequence[sqlite3.Row | dict[str, Any]]) -> list[TrailChip]:
    """Plan D7 (Bhargavi): tool-call chips in call order, one chip per open queued flag, then the info
    flags grouped with a count. Resolved flags are not on the trail (Sheet detail shows them)."""
    chips = [TrailChip(kind="tool", label=n) for n in notes]
    for f in flags:
        if f["status"] == "open" and f["type"] in QUEUED_TYPES:
            chips.append(
                TrailChip(
                    kind="queued", label=f"{f['type']} · {f['field']}", type=f["type"], field=f["field"]
                )
            )
    counts: dict[str, int] = {}
    for f in flags:
        if f["status"] == "info":
            counts[info_category(f)] = counts.get(info_category(f), 0) + 1
    chips += [TrailChip(kind="info", label=c, type=c, count=n) for c, n in counts.items()]
    return chips


# --- paging -------------------------------------------------------------------------------------------------
def encode_cursor(stamp: str, sheet_id: int) -> str:
    """URL-safe cursor (stamps hold '+' and ':')."""
    return base64.urlsafe_b64encode(json.dumps([stamp, sheet_id]).encode()).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[str, int]:
    try:
        stamp, sheet_id = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        if not isinstance(stamp, str) or not isinstance(sheet_id, int):
            raise TypeError
    except (binascii.Error, ValueError, TypeError, UnicodeDecodeError) as e:
        raise CursorError(f"bad cursor {cursor!r}: use next_cursor from the previous page") from e
    return stamp, sheet_id


def sheets_page(
    conn: sqlite3.Connection, run_id: str, *, status: str | None, cursor: str | None, limit: int = PAGE_SIZE
) -> SheetsPage:
    """`GET /runs/{id}/sheets`: newest finished first (never-finished sheets last), keyset-paged."""
    limit = max(1, min(limit, MAX_PAGE_SIZE))
    where: list[str] = ["run_id = ?"]
    args: list[Any] = [run_id]
    if status:
        where.append("status = ?")
        args.append(status)
    if cursor:
        stamp, last = decode_cursor(cursor)
        where.append("(COALESCE(finished_at, ''), id) < (?, ?)")
        args += [stamp, last]
    sql = (
        f"SELECT id, COALESCE(finished_at, '') AS stamp FROM sheets WHERE {' AND '.join(where)}"
        " ORDER BY COALESCE(finished_at, '') DESC, id DESC LIMIT ?"
    )
    rows = conn.execute(sql, (*args, limit + 1)).fetchall()
    more = len(rows) > limit
    rows = rows[:limit]
    next_cursor = encode_cursor(rows[-1]["stamp"], rows[-1]["id"]) if more and rows else None
    return SheetsPage(rows=feed_rows(conn, [r["id"] for r in rows]), next_cursor=next_cursor)


# --- sheet detail -------------------------------------------------------------------------------------------
def sheet_detail(conn: sqlite3.Connection, sheet_id: int) -> SheetDetail | None:
    """`GET /sheets/{id}`: the sheet, its 15 fields, every flag and every tool call (05 §1)."""
    s = conn.execute("SELECT * FROM sheets WHERE id = ?", (sheet_id,)).fetchone()
    if s is None:
        return None
    fields = conn.execute("SELECT * FROM fields WHERE sheet_id = ? ORDER BY field", (sheet_id,))
    flags = conn.execute("SELECT * FROM flags WHERE sheet_id = ? ORDER BY id", (sheet_id,))
    calls = conn.execute("SELECT * FROM tool_calls WHERE sheet_id = ? ORDER BY id", (sheet_id,))
    return SheetDetail(
        sheet=sheet_out(s),
        fields=[_field_out(f) for f in fields],
        flags=[flag_out(f) for f in flags],
        tool_calls=[
            ToolCallOut(
                id=c["id"],
                turn=c["turn"],
                tool=c["tool"],
                args=stored_json(c["args"]) or {},
                result=stored_json(c["result"]),
                note=c["note"],
                ms=c["ms"],
            )
            for c in calls
        ],
    )


def _opt_bool(v: Any) -> bool | None:
    return None if v is None else bool(v)


def sheet_out(s: sqlite3.Row) -> SheetOut:
    """A sheets row as the API's SheetOut."""
    names = SheetOut.model_fields.keys() - {"has_text", "explosion_proof"}
    return SheetOut(
        **{n: s[n] for n in names},
        has_text=_opt_bool(s["has_text"]),
        explosion_proof=_opt_bool(s["explosion_proof"]),
    )


def _field_out(f: sqlite3.Row) -> FieldOut:
    names = FieldOut.model_fields.keys() - {"from_image", "judgement", "page_check"}
    return FieldOut(
        **{n: f[n] for n in names},
        from_image=bool(f["from_image"]),
        judgement=bool(f["judgement"]),
        page_check=_opt_bool(f["page_check"]),
    )


def flag_out(f: sqlite3.Row) -> FlagOut:
    """A flags row as the API's FlagOut, with its plain-language cause label."""
    names = FlagOut.model_fields.keys() - {"cause_label", "info_category", "ember_original"}
    split = split_filter_note(f["detail"]) if f["cause"] in FILTERED else None
    original = (
        None
        if split is None
        else EmberOriginal(
            type=split[0], cause=split[1], cause_label=CAUSE_LABELS.get(split[1], split[1]), detail=split[2]
        )
    )
    return FlagOut(
        **{n: f[n] for n in names},
        cause_label=CAUSE_LABELS[f["cause"]],
        info_category=info_category(f) if f["status"] == "info" else None,
        ember_original=original,
    )


# --- register -----------------------------------------------------------------------------------------------
def register_sources(conn: sqlite3.Connection) -> list[RegisterSourceOut]:
    """`GET /register`: each loaded register source with its row and catalog counts."""
    sql = "SELECT source, COUNT(*), COUNT(DISTINCT catalog) FROM register GROUP BY source ORDER BY source"
    return [RegisterSourceOut(source=r[0], rows=r[1], catalogs=r[2]) for r in conn.execute(sql)]


# --- run ----------------------------------------------------------------------------------------------------
def run_out(conn: sqlite3.Connection, run_id: str, summary: dict[str, Any]) -> RunOut | None:
    """`GET /runs/{id}`: the run row + store.run_summary + avg seconds and tool calls of done sheets."""
    run = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    if run is None:
        return None
    avg, calls = conn.execute(
        "SELECT COALESCE(AVG(seconds), 0), COALESCE(SUM(n_tool_calls), 0) FROM sheets"
        " WHERE run_id = ? AND status = 'done'",
        (run_id,),
    ).fetchone()
    names = ("id", "corpus", "prompt_version", "effort", "commit_hash", "status", "started_at", "finished_at",
             "n_found", "n_sheets")  # fmt: skip
    return RunOut(
        **{n: run[n] for n in names},
        by_status=summary["by_status"],
        spent_usd=summary["spent_usd"],
        per_sheet_usd=summary["per_sheet_usd"],
        cached_share=summary["cached_share"],
        avg_seconds=avg,
        n_tool_calls=calls,
        flags=[FlagCount(**f) for f in summary["flags"]],
        commits=stored_json(run["commits"]) or {},
    )


def store_version(conn: sqlite3.Connection, run_id: str) -> str:
    """Changes whenever the run's table exports would (plan D2): a resolve (audit), flags added or replaced
    (register-compare, re-derive: new ids), sheets finishing (a run in progress), the run row itself."""
    flags = conn.execute(
        "SELECT COUNT(f.id), COALESCE(MAX(f.id), 0), COALESCE(MAX(a.id), 0) FROM sheets s"
        " JOIN flags f ON f.sheet_id = s.id LEFT JOIN audit a ON a.flag_id = f.id WHERE s.run_id = ?",
        (run_id,),
    ).fetchone()
    sheets = conn.execute(
        "SELECT COUNT(*), COALESCE(MAX(finished_at), ''), SUM(status = 'done') FROM sheets WHERE run_id = ?",
        (run_id,),
    ).fetchone()
    fields = conn.execute(
        "SELECT COALESCE(SUM(LENGTH(f.value_raw) + LENGTH(f.value_norm) + LENGTH(f.state)"
        " + LENGTH(COALESCE(f.register_value, ''))), 0) FROM fields f"
        " JOIN sheets s ON s.id = f.sheet_id WHERE s.run_id = ?",
        (run_id,),
    ).fetchone()
    run = conn.execute("SELECT status, finished_at, commits FROM runs WHERE id = ?", (run_id,)).fetchone()
    return json.dumps([list(flags), list(sheets), fields[0], list(run) if run else None])


def trace_version(conn: sqlite3.Connection, run_id: str) -> str:
    """Changes only when the run makes API calls (the public trace's source)."""
    row = conn.execute("SELECT COUNT(*), COALESCE(MAX(id), 0) FROM api_calls WHERE run_id = ?", (run_id,))
    return json.dumps(list(row.fetchone()))


def undo_problem(conn: sqlite3.Connection, bulk_id: str) -> str | None:
    """Why a pattern action can't be undone, or None (Phase 4 U3, review). Refused if it doesn't exist, was
    undone already, or anything touched one of its sheet + fields since: a flag of it changed, a newer
    audit row on that sheet + field (another card reviewed), or the field's value isn't the bulk's."""
    rows = conn.execute("SELECT * FROM audit WHERE bulk_id = ? ORDER BY id", (bulk_id,)).fetchall()
    if not rows:
        return f"no pattern action {bulk_id}"
    if any(r["action"] == "undo" for r in rows):
        return f"{bulk_id} was undone already"
    last_audit = max(r["id"] for r in rows)
    after_of: dict[tuple[int, str], str] = {}  # (sheet, field) -> the bulk's last value
    for r in rows:
        f = conn.execute("SELECT * FROM flags WHERE id = ?", (r["flag_id"],)).fetchone()
        if f["status"] == "open" or f["value_after"] != r["after"]:
            return f"flag {f['id']} changed after {bulk_id}: not undone"
        after_of[(f["sheet_id"], f["field"])] = r["after"]
    for (sheet_id, field), after in after_of.items():
        later = conn.execute(
            "SELECT 1 FROM audit a JOIN flags f ON f.id = a.flag_id"
            " WHERE f.sheet_id = ? AND f.field = ? AND a.id > ? LIMIT 1",
            (sheet_id, field, last_audit),
        ).fetchone()
        value = conn.execute(
            "SELECT value_raw FROM fields WHERE sheet_id = ? AND field = ?", (sheet_id, field)
        ).fetchone()
        if later or (value is not None and value["value_raw"] != after):
            return f"{field} of sheet {sheet_id} changed after {bulk_id}: not undone"
    return None
