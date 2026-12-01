"""Exports of one run (TRD §4; 05 §2 DATA_DIR/exports/<run_id>/) (Phase 2 U7).

register.csv / register.xlsx: one row per done sheet (normalised values + units, page and state per field,
kW, explosion-proof, queued flags, source sha256). maximo.csv: Maximo asset specification rows, accepted
values only by default (`include_queued` adds values whose flag is still open). queue.csv: every queued flag,
open or resolved. report.md: summary, cost, cached share, flags by type and cause, pattern counts.
trace.jsonl: the public trace (ember.public_trace: packet text, pages and search output hashed).
maximo.xlsx: the same rows as maximo.csv, for opening in Excel (Bhargavi, Nov 29: US Excel turns ALNVALUE
"2/4", "12/6" or "10-15" in the CSV into dates). ALNVALUE is always a text cell; NUMVALUE a number.
Values are written as stored; nothing here changes a result.
"""

import csv
import json
import re
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from openpyxl import Workbook

from backlog import config
from backlog.ember import public_trace
from backlog.normalise import FIELD_UNITS, hp_to_kw
from backlog.score import FIELDS
from backlog.store import QUEUED_TYPES, Store, describe_commits

MAXIMO_ATTRS = {  # TRD §4: ASSETATTRID per field, with MEASUREUNITID (plan Q9)
    "rated_power_hp": ("RATEDHP", "HP"),
    "voltage_v": ("VOLTAGE", "V"),
    "full_load_current_a": ("FLA", "A"),
    "rated_speed_rpm": ("RPM", "RPM"),
    "number_of_poles": ("POLES", ""),
    "frame": ("FRAME", ""),
    "enclosure": ("ENCLOSURE", ""),
    "efficiency_full_load_pct": ("EFF", "%"),
    "insulation_class": ("INSCLASS", ""),
    "service_factor": ("SF", ""),
    "power_factor_pct": ("PF", "%"),
    "phase": ("PHASE", ""),
    "nema_design_code": ("NEMADESIGN", ""),
    "frequency_hz": ("FREQ", "HZ"),
}
MAXIMO_TEXT_ATTRS = frozenset({"FRAME", "ENCLOSURE", "INSCLASS", "NEMADESIGN"})  # always ALNVALUE
PLAIN_NUMBER = re.compile(r"^\d+(?:\.\d+)?$")
MAXIMO_COLUMNS = ("ASSETNUM", "CLASSSTRUCTUREID", "ASSETATTRID", "ALNVALUE", "NUMVALUE", "MEASUREUNITID")
# Include-queued Maximo files (Bhargavi, Nov 29): own names, one more column saying which values a person
# has not reviewed yet; the default maximo.csv/.xlsx never carry it (Maximo imports them as they are).
REVIEW_STATUS = "REVIEW_STATUS"
MAXIMO_UNVERIFIED = "maximo_incl_unverified"  # .csv / .xlsx
REVIEW = {"accepted": "accepted", "flagged": "unverified"}  # fields.state → REVIEW_STATUS
MAXIMO_CLASS = {
    "AC": "MOTOR-AC",
    "DC": "MOTOR-DC",
    "unknown": "MOTOR-AC",
}  # spec U7: unknown → MOTOR-AC, counted
QUEUE_COLUMNS = (
    "catalog",
    "field",
    "type",
    "cause",
    "status",
    "chosen_value",
    "chosen_page",
    "other_value",
    "other_page",
    "detail",
    "source",
    "value_before",
    "value_after",
    "resolved_at",
)
DEV_VARIANCE = "eval/dev_variance_agent-v4.md"
PATTERNS = {  # report.md pattern counts: (type, cause) → label
    ("contradiction", "perf_header_enclosure"): "perf-header enclosure",
    ("contradiction", "printed_zero"): "printed zero rating",
    ("contradiction", "nameplate_vs_spec"): "nameplate vs specifications",
    ("register_mismatch", "other"): "register mismatch",
    ("register_mismatch", "enclosure_naming"): "enclosure naming (info)",
    ("register_mismatch", "register_partial"): "sheet prints more ratings than the register (info)",
    ("judgement", "sync_speed"): "rated speed = synchronous speed (judged)",
}


def write_all(
    run_id: str, out_dir: Path, *, store: Store, traces_dir: Path, include_queued: bool = False
) -> list[Path]:
    """Write every export of `run_id` into `out_dir`; returns the paths (07 §2.1)."""
    return [
        *write_tables(run_id, out_dir, store=store, include_queued=include_queued),
        write_trace(run_id, out_dir, store=store, traces_dir=traces_dir),
    ]


def write_tables(run_id: str, out_dir: Path, *, store: Store, include_queued: bool = False) -> list[Path]:
    """Register (csv, xlsx), Maximo (csv, xlsx), queue.csv and report.md: everything a review changes."""
    out_dir.mkdir(parents=True, exist_ok=True)
    sheets = store.sheets(run_id, status="done")
    fields = _fields_by_sheet(store, run_id)
    header, rows = register_table(sheets, fields, _queued_counts(store, run_id))
    paths = [
        _write_csv(out_dir / "register.csv", header, rows),
        _write_xlsx(out_dir / "register.xlsx", header, rows),
        *write_maximo(out_dir, sheets, fields, include_queued=False),
        *(write_maximo(out_dir, sheets, fields, include_queued=True) if include_queued else []),
        _write_csv(out_dir / "queue.csv", list(QUEUE_COLUMNS), queue_rows(store, run_id)),
    ]
    report = out_dir / "report.md"
    report.write_text(report_md(store, run_id, sheets), encoding="utf-8")
    return [*paths, report]


def write_maximo(
    out_dir: Path,
    sheets: Sequence[dict[str, Any]],
    fields: dict[int, dict[str, dict[str, Any]]],
    *,
    include_queued: bool,
) -> list[Path]:
    """maximo.csv + maximo.xlsx (accepted values only); with `include_queued`, the separate
    maximo_incl_unverified.csv/.xlsx: queued values too, REVIEW_STATUS accepted/unverified on every row."""
    out_dir.mkdir(parents=True, exist_ok=True)
    if include_queued:
        header = [*MAXIMO_COLUMNS, REVIEW_STATUS]
        rows = maximo_rows(sheets, fields, True)
        return [
            _write_csv(out_dir / f"{MAXIMO_UNVERIFIED}.csv", header, rows),
            _write_maximo_xlsx(out_dir / f"{MAXIMO_UNVERIFIED}.xlsx", rows, header),
        ]
    maximo = maximo_rows(sheets, fields, False)
    return [
        _write_csv(out_dir / "maximo.csv", list(MAXIMO_COLUMNS), maximo),
        _write_maximo_xlsx(out_dir / "maximo.xlsx", maximo),
    ]


def write_maximo_for(run_id: str, out_dir: Path, *, store: Store, include_queued: bool) -> list[Path]:
    """`write_maximo` from the store (the API's include-queued download, Phase 3 plan D2)."""
    sheets = store.sheets(run_id, status="done")
    return write_maximo(out_dir, sheets, _fields_by_sheet(store, run_id), include_queued=include_queued)


def write_trace(run_id: str, out_dir: Path, *, store: Store, traces_dir: Path) -> Path:
    """trace.jsonl, the public trace (changes only when the run makes API calls)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    trace = out_dir / "trace.jsonl"
    with trace.open("w", encoding="utf-8") as fh:
        for record in public_traces(traces_dir / run_id, store.sheets(run_id)):
            fh.write(json.dumps(record) + "\n")
    return trace


def export_dir(settings: config.Settings, run_id: str) -> Path:
    """05 §2: DATA_DIR/exports/<run_id>/."""
    return settings.data_dir / "exports" / run_id


# --- register -----------------------------------------------------------------------------------------------
def register_table(
    sheets: Sequence[dict[str, Any]],
    fields: dict[int, dict[str, dict[str, Any]]],
    queued: dict[int, tuple[int, int]],
) -> tuple[list[str], list[list[Any]]]:
    """TRD §4 register: one row per sheet; per field value (normalised), unit, page, state; kW after HP."""
    header = ["catalog", "vendor", "motor_type", "explosion_proof", "flags", "open_flags", "source_sha256"]
    for name in FIELDS:
        header += [name, f"{name}_unit", f"{name}_page", f"{name}_state"]
        if name == "rated_power_hp":
            header.append("rated_power_kw")
    rows = []
    for s in sheets:
        row: list[Any] = [
            s["catalog_file"],
            s["vendor"],
            s["motor_type"],
            _bool(s["explosion_proof"]),
            queued.get(s["id"], (0, 0))[0],
            queued.get(s["id"], (0, 0))[1],
            s["sha256"],
        ]
        for name in FIELDS:
            f = fields.get(s["id"], {}).get(name, {})
            row += [
                f.get("value_norm", ""),
                f.get("unit", FIELD_UNITS.get(name, "")),
                f.get("page", 0),
                f.get("state", ""),
            ]
            if name == "rated_power_hp":
                row.append(hp_to_kw(str(f.get("value_norm", ""))))
        rows.append(row)
    return header, rows


# --- Maximo -------------------------------------------------------------------------------------------------
def maximo_rows(
    sheets: Sequence[dict[str, Any]], fields: dict[int, dict[str, dict[str, Any]]], include_queued: bool
) -> list[list[Any]]:
    """TRD §4 Maximo spec CSV. ASSETNUM = catalog (until tags are matched); one row per attribute.

    Accepted values only by default (flagged values need review first). With `include_queued`, flagged
    values too, and each row ends with REVIEW_STATUS: "accepted" or "unverified" (still in the queue).
    A single plain number goes to NUMVALUE; a multi-rating ("230/460") or text value to ALNVALUE. Text
    attributes (FRAME, ENCLOSURE, INSCLASS, NEMADESIGN) are always ALNVALUE, so each has one datatype in
    Maximo. ENCLOSURE is the printed code (XPFC keeps "XP"). The unit is sent only when normalise parsed
    the value (its stored unit is set).
    """
    allowed = {"accepted", "flagged"} if include_queued else {"accepted"}
    out = []
    for s in sheets:
        cls = MAXIMO_CLASS.get(s["motor_type"] or "unknown", "MOTOR-AC")
        for name, (attr, unit) in MAXIMO_ATTRS.items():
            f = fields.get(s["id"], {}).get(name)
            if not f or f["state"] not in allowed:
                continue
            value = f["value_raw"].strip() if name == "enclosure" else f["value_norm"]
            numeric = None if attr in MAXIMO_TEXT_ATTRS else _single_number(value)
            unit = unit if f["unit"] else ""  # "3.7 kW", "N/A" kept as printed: no unit claimed
            out.append(
                [
                    s["catalog_file"],
                    cls,
                    attr,
                    "" if numeric is not None else value,
                    numeric if numeric is not None else "",
                    unit,
                    *([REVIEW[f["state"]]] if include_queued else []),
                ]
            )
    return out


def _single_number(value: str) -> str | None:
    """A plain decimal number ("5", "1.5"), else None ("NaN", "1e2", "1/2", "-" are not numbers here)."""
    return value if PLAIN_NUMBER.match(value) else None


# --- queue, report, trace -----------------------------------------------------------------------------------
def queue_rows(store: Store, run_id: str) -> list[list[Any]]:
    """TRD §4 queue CSV: queued flags (open and resolved) with values, pages and the action taken."""
    marks = ", ".join("?" for _ in QUEUED_TYPES)
    cur = store.conn.execute(
        "SELECT s.catalog_file AS catalog, f.* FROM flags f JOIN sheets s ON s.id = f.sheet_id"
        " WHERE s.run_id = ?"
        f" AND f.type IN ({marks}) AND f.status != 'info' ORDER BY s.catalog_file, f.field, f.id",
        (run_id, *sorted(QUEUED_TYPES)),
    )
    return [[row[c] for c in QUEUE_COLUMNS] for row in cur]


def report_md(store: Store, run_id: str, sheets: Sequence[dict[str, Any]]) -> str:
    """TRD §4 report: run summary, cost, cached share, flags by type and cause, pattern counts."""
    s = store.run_summary(run_id)
    run = store.run(run_id) or {}
    n = len(sheets)
    unknown = sum(1 for sh in sheets if (sh["motor_type"] or "unknown") == "unknown")
    lines = [
        f"# Run {run_id}",
        "",
        f"Corpus `{run.get('corpus')}` · prompt {run.get('prompt_version')} · effort {run.get('effort')} · "
        f"commit `{run.get('commit_hash')}` · status {run.get('status')}",
        "",
        f"Commits: {describe_commits(run)}.",
        "",
        "## Summary",
        "| status | sheets |",
        "|---|---|",
        *(f"| {k} | {v} |" for k, v in sorted(s["by_status"].items())),
        "",
        "## Cost",
        f"- spent ${s['spent_usd']:.4f} (every agent call of this run, hangs included; F12 explain calls are"
        " in the ledger only, purpose register_explain)",
        f"- per done sheet ${s['per_sheet_usd']:.5f}",
        f"- cached input {s['cached_share']:.1%}",
        "",
        "## Flags by type and cause",
        "| type | cause | status | flags |",
        "|---|---|---|---|",
        *(f"| {f['type']} | {f['cause']} | {f['status']} | {f['n']} |" for f in s["flags"]),
        "",
        "## Patterns (sheets with at least one)",
        *(f"- {label}: {k} of {n} sheets" for label, k in _pattern_counts(store, run_id).items()),
        "",
        f"Maximo class MOTOR-AC was used for {unknown} sheets whose motor type is unknown (not stated and "
        "not on the AC list).",
        "",
        f"This is a single run; run-to-run variation on the 26 dev sheets is measured in `{DEV_VARIANCE}`.",
    ]
    return "\n".join(lines) + "\n"


def _pattern_counts(store: Store, run_id: str) -> dict[str, int]:
    cur = store.conn.execute(
        "SELECT f.type, f.cause, COUNT(DISTINCT f.sheet_id) FROM flags f JOIN sheets s ON s.id = f.sheet_id"
        " WHERE s.run_id = ? GROUP BY 1, 2",
        (run_id,),
    )
    counts = {(r[0], r[1]): r[2] for r in cur}
    return {label: counts.get(key, 0) for key, label in PATTERNS.items()}


def public_traces(traces: Path, sheets: Iterable[dict[str, Any]]) -> Iterable[dict[str, Any]]:
    """TRD §4 public trace: every request/response of the run's sheets (DATA_DIR/traces/<run>/), hashed."""
    for s in sheets:
        path = traces / f"{s['sha256']}.jsonl"
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    yield public_trace(json.loads(line))


# --- helpers ------------------------------------------------------------------------------------------------
def _fields_by_sheet(store: Store, run_id: str) -> dict[int, dict[str, dict[str, Any]]]:
    """Every stored field of the run's sheets, in one query."""
    out: dict[int, dict[str, dict[str, Any]]] = {}
    cur = store.conn.execute(
        "SELECT fields.* FROM fields JOIN sheets ON sheets.id = fields.sheet_id WHERE sheets.run_id = ?",
        (run_id,),
    )
    for r in cur:
        out.setdefault(r["sheet_id"], {})[r["field"]] = dict(r)
    return out


def _queued_counts(store: Store, run_id: str) -> dict[int, tuple[int, int]]:
    """Per sheet: (queued flags open or resolved, still open). Info flags are not counted (05 §1)."""
    cur = store.conn.execute(
        "SELECT f.sheet_id, COUNT(*), COALESCE(SUM(f.status = 'open'), 0) FROM flags f JOIN sheets s"
        " ON s.id = f.sheet_id WHERE s.run_id = ? AND f.status != 'info' GROUP BY 1",
        (run_id,),
    )
    return {r[0]: (r[1], r[2]) for r in cur}


def _bool(value: Any) -> str:
    return "" if value is None else "yes" if value else "no"


def _write_csv(path: Path, header: Sequence[str], rows: Iterable[Sequence[Any]]) -> Path:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:  # BOM: Excel opens UTF-8 correctly
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def _write_maximo_xlsx(
    path: Path, rows: Sequence[Sequence[Any]], header: Sequence[str] = MAXIMO_COLUMNS
) -> Path:
    """The Maximo CSV's rows as a workbook: every cell text ("@" format) except NUMVALUE, a number."""
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "maximo"
    sheet.append(list(header))
    num = MAXIMO_COLUMNS.index("NUMVALUE")
    for row in rows:
        sheet.append([None if v == "" else float(v) if i == num else str(v) for i, v in enumerate(row)])
    for cells in sheet.iter_rows(min_row=2):
        for i, cell in enumerate(cells):
            if i != num:
                cell.number_format = "@"  # text: Excel shows "2/4" as typed, never a date
                if cell.value is not None:
                    cell.data_type = "s"  # never a formula: openpyxl reads "=..." as one (review)
    sheet.freeze_panes = "A2"
    book.save(path)
    return path


def _write_xlsx(path: Path, header: Sequence[str], rows: Iterable[Sequence[Any]]) -> Path:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "register"
    sheet.append(list(header))
    for row in rows:
        sheet.append(list(row))
    sheet.freeze_panes = "B2"
    book.save(path)
    return path
