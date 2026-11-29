"""SQL for the store (Phase 2 U1): the 05-BACKEND-SCHEMA §1 tables and two small statement builders.

Split from store.py to keep it under the 07 §3 size limit. `runs.commit_hash` is added to 05 §1 (plan Q4).
"""

import sqlite3
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any


def _enum(column: str, values: str) -> str:
    return f"{column} TEXT NOT NULL CHECK ({column} IN ({', '.join(repr(v) for v in values.split())}))"


# Flag filters (Bhargavi, Nov 29): not_applicable rounding formatting partial unit_kw wrong_branch.
FILTER_CAUSES = "not_applicable rounding formatting partial unit_kw wrong_branch"
CAUSES = (
    "perf_header_enclosure printed_zero nameplate_vs_spec sync_speed enclosure_naming register_partial other "
    + FILTER_CAUSES
)
FLAGS_TABLE = f"""CREATE TABLE IF NOT EXISTS flags (id INTEGER PRIMARY KEY,
  sheet_id INTEGER NOT NULL REFERENCES sheets(id), field TEXT NOT NULL,
  {_enum("type", "contradiction register_mismatch check_fail judgement image_read expected_variation")},
  {_enum("cause", CAUSES)},
  detail TEXT NOT NULL, chosen_value TEXT NOT NULL, chosen_page INTEGER NOT NULL, other_value TEXT NOT NULL,
  other_page INTEGER NOT NULL, {_enum("source", "ember code")},
  {_enum("status", "open accepted other edited not_in_doc info")},
  resolved_at TEXT, value_before TEXT, value_after TEXT);"""
SCHEMA = f"""
CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT,
  corpus TEXT NOT NULL, prompt_version TEXT NOT NULL, effort TEXT NOT NULL, commit_hash TEXT NOT NULL,
  {_enum("status", "running paused paused_budget done failed")},
  n_found INTEGER NOT NULL DEFAULT 0, n_sheets INTEGER NOT NULL DEFAULT 0,
  est_usd REAL NOT NULL DEFAULT 0, spent_usd REAL NOT NULL DEFAULT 0,
  commits TEXT NOT NULL DEFAULT '{{}}');
CREATE TABLE IF NOT EXISTS sheets (id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
  sha256 TEXT NOT NULL, path TEXT NOT NULL, vendor TEXT NOT NULL DEFAULT '', catalog_file TEXT NOT NULL,
  catalog_extracted TEXT, pages INTEGER, has_text INTEGER, explosion_proof INTEGER,
  motor_type TEXT CHECK (motor_type IN ('AC', 'DC', 'unknown')),
  motor_type_source TEXT CHECK (motor_type_source IN ('ember', 'manifest')),
  {_enum("status", "queued running retrying done error unsupported duplicate")},
  turns INTEGER, n_tool_calls INTEGER, input_tokens INTEGER, cached_tokens INTEGER, output_tokens INTEGER,
  reasoning_tokens INTEGER, cost_usd REAL, seconds REAL, error TEXT, finished_at TEXT,
  final_json TEXT, ember_commit TEXT,
  UNIQUE(run_id, sha256));
CREATE TABLE IF NOT EXISTS fields (sheet_id INTEGER NOT NULL REFERENCES sheets(id), field TEXT NOT NULL,
  value_raw TEXT NOT NULL, value_norm TEXT NOT NULL, unit TEXT NOT NULL, page INTEGER NOT NULL,
  {_enum("state", "accepted flagged blank")}, from_image INTEGER NOT NULL, judgement INTEGER NOT NULL,
  register_value TEXT, page_check INTEGER, PRIMARY KEY(sheet_id, field));
{FLAGS_TABLE}
CREATE TABLE IF NOT EXISTS tool_calls (id INTEGER PRIMARY KEY,
  sheet_id INTEGER NOT NULL REFERENCES sheets(id),
  turn INTEGER NOT NULL, tool TEXT NOT NULL, args TEXT NOT NULL, result TEXT NOT NULL, note TEXT NOT NULL,
  ms INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS api_calls (id INTEGER PRIMARY KEY, run_id TEXT REFERENCES runs(id),
  sheet_id INTEGER REFERENCES sheets(id), {_enum("purpose", "agent register_explain other")}, turn INTEGER,
  ts TEXT NOT NULL, http_status TEXT NOT NULL, usage TEXT NOT NULL, cost_usd REAL NOT NULL,
  assumed_billed INTEGER NOT NULL, trace_ref TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS register (catalog TEXT NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL,
  source TEXT NOT NULL, PRIMARY KEY(catalog, field, source));
CREATE TABLE IF NOT EXISTS audit (id INTEGER PRIMARY KEY, ts TEXT NOT NULL,
  flag_id INTEGER NOT NULL REFERENCES flags(id), {_enum("action", "accept other edit not_in_doc")},
  before TEXT, after TEXT);
CREATE INDEX IF NOT EXISTS sheets_run ON sheets(run_id, status);
CREATE INDEX IF NOT EXISTS flags_sheet ON flags(sheet_id, status);
CREATE INDEX IF NOT EXISTS api_calls_run ON api_calls(run_id);
"""


def now() -> str:
    """UTC timestamp, milliseconds (same format as the ledger lines)."""
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _insert(c: sqlite3.Connection, table: str, row: Mapping[str, Any], *, ignore: bool = False) -> int:
    """INSERT one row from a column → value mapping; returns its rowid. Table and column names are ours."""
    columns = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    verb = "INSERT OR IGNORE" if ignore else "INSERT"
    cur = c.execute(f"{verb} INTO {table} ({columns}) VALUES ({marks})", tuple(row.values()))
    return int(cur.lastrowid or 0)


def _update(c: sqlite3.Connection, table: str, values: Mapping[str, Any], where: str, *args: Any) -> None:
    """UPDATE from a column → value mapping. Table, columns and `where` are ours; values are bound."""
    sets = ", ".join(f"{k} = ?" for k in values)
    c.execute(f"UPDATE {table} SET {sets} WHERE {where}", (*values.values(), *args))
