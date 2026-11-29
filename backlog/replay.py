"""The public replay's static files (TRD §6, Phase 3 U11): one recorded run, playable with no API and $0.

L4. Reads the store, the run's events file, the demo sheets' PDFs and the public traces; writes
`web/public/replay/` (git-ignored). Shapes are the API's own models, so the replay adapter reads what the
live adapter reads:
- run.json (+ replay: recorded_at, duration_s, budget, pages), events.jsonl (sheet_done enriched to FeedRows),
  sheets/<id>.json for every sheet, queue.json, maximo_preview.json, exports/ (the small export files);
- for the demo sheets only (replay/pages.txt, Bhargavi): pages/<id>/<n>.png for every page a flag, a field or
  Ember's get_page_image refers to, boxes/<id>/<n>.json (text -> rectangles for every value the screens box
  there), traces/<id>.jsonl (public: keys removed, packet text hashed);
- lines/<id>.json for sheets without renders: the packet line of each queued value on each of its pages.
"""

import csv
import io
import json
import logging
import re
import shutil
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from backlog import config, ember, exports, intake, pages, queries, queue_view
from backlog.errors import ConfigError
from backlog.models import BudgetOut, MaximoRowOut
from backlog.store import Store

log = logging.getLogger(__name__)

QUEUED_TYPES = frozenset(queries.QUEUED_TYPES)
PREVIEW_MOTOR = "CEBM3710T"  # the Export preview's motor (Bhargavi, Nov 29; web/src/screens/Export.tsx)
PREVIEW_ROWS = 10
# the small export files the replay offers (Bhargavi, Nov 29: not the full token trace, 179 MB on R2)
EXPORT_FILES = (
    "maximo.xlsx",
    "maximo.csv",
    f"{exports.MAXIMO_UNVERIFIED}.xlsx",
    f"{exports.MAXIMO_UNVERIFIED}.csv",
    "register.xlsx",
    "register.csv",
    "queue.csv",
    "report.md",
)


def read_list(path: Path) -> list[str]:
    """Catalog numbers from replay/pages.txt: whitespace-separated, `#` starts a comment."""
    words: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        words += line.split("#", 1)[0].split()
    return list(dict.fromkeys(words))


def export_replay(
    settings: config.Settings,
    store: Store,
    run_id: str,
    out: Path,
    demo_catalogs: Sequence[str],
    *,
    preview_motor: str = PREVIEW_MOTOR,
) -> dict[str, int]:
    """Write the replay of `run_id` into `out` (replaced); returns file counts by kind."""
    run = store.run(run_id)
    if run is None:
        raise ConfigError(f"run {run_id} is not in the store")
    demo = _demo_sheets(store, run_id, demo_catalogs)
    events_path = settings.runs_dir / run_id / "events.jsonl"
    if not events_path.is_file():
        raise ConfigError(f"{events_path} is missing: the replay plays the run's event file")

    # built outside web/public (Vite copies everything there into the site) and swapped in only when whole
    tmp = settings.data_dir / "cache" / "replay-tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        counts = _write_all(settings, store, run_id, run, demo, events_path, tmp, preview_motor)
        _swap(tmp, out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)  # a failed export leaves nothing behind
    return counts


def _write_all(
    settings: config.Settings,
    store: Store,
    run_id: str,
    run: dict[str, Any],
    demo: list[dict[str, Any]],
    events_path: Path,
    tmp: Path,
    preview_motor: str,
) -> dict[str, int]:
    counts: dict[str, int] = {}
    # the quick checks first: a bad preview motor is found in seconds, not after the renders
    counts["exports"] = _copy_exports(store, run_id, tmp / "exports")
    _write_json(tmp / "maximo_preview.json", _preview(tmp / "exports" / "maximo.csv", preview_motor))

    events, duration = _events(store, events_path)
    _write_lines(tmp / "events.jsonl", events)
    counts["events"] = len(events)

    sheet_ids = [
        r[0] for r in store.conn.execute("SELECT id FROM sheets WHERE run_id = ? ORDER BY id", (run_id,))
    ]
    for sid in sheet_ids:
        detail = queries.sheet_detail(store.conn, sid)
        assert detail is not None
        _write_json(tmp / "sheets" / f"{sid}.json", detail.model_dump(mode="json"))
    counts["sheets"] = len(sheet_ids)

    queue = queue_view.queue(store.conn, run_id)
    _write_json(tmp / "queue.json", queue.model_dump(mode="json"))

    rendered: dict[str, list[int]] = {}
    for s in demo:
        rendered[str(s["id"])] = _render_sheet(store, s, tmp)
    counts["pages"] = sum(len(v) for v in rendered.values())
    _write_lines(
        tmp / "pages.txt",
        [f"{s['id']} {s['catalog_file']} {s['source_url']}" for s in demo],
        as_json=False,
    )

    demo_ids = {s["id"] for s in demo}
    with_lines: list[int] = []
    for sid, items in _queued_by_sheet(store, run_id).items():
        if sid in demo_ids:
            continue  # rendered: the page itself is shown
        lines = _source_lines(Path(items[0]["path"]), items)
        if lines:
            _write_json(tmp / "lines" / f"{sid}.json", lines)
            with_lines.append(sid)
    counts["lines"] = len(with_lines)

    with_traces: list[int] = []
    for s in demo:
        records = list(exports.public_traces(settings.traces_dir / run_id, [s]))
        if records:  # no trace file: no link (never an empty file)
            _write_lines(tmp / "traces" / f"{s['id']}.jsonl", records)
            with_traces.append(s["id"])
    counts["traces"] = len(with_traces)

    summary = queries.run_out(store.conn, run_id, store.run_summary(run_id))
    assert summary is not None
    spent = ember.Ledger(settings.ledger_path).spent
    budget = BudgetOut(
        spent_usd=spent, stop_usd=config.BUDGET_STOP_USD, left_usd=config.BUDGET_STOP_USD - spent
    )
    replay = {
        "recorded_at": run["started_at"],
        "duration_s": duration,
        "budget": budget.model_dump(mode="json"),
        "pages": rendered,
        "lines": with_lines,  # sheets with a lines/<id>.json: the screens never ask for one that isn't there
        "traces": with_traces,  # sheets with a public trace
    }
    _write_json(tmp / "run.json", {**summary.model_dump(mode="json"), "replay": replay})
    return counts


def _swap(tmp: Path, out: Path) -> None:
    """Put the finished replay in place of `out`. The old one must be gone first (an old sheet's pages must
    never survive into a new replay). A rename can be refused on Windows (another drive, or a process such
    as a dev server holding the folder); then copy."""
    shutil.rmtree(out, ignore_errors=True)
    if out.exists():
        raise ConfigError(f"{out} could not be removed (a program has files open in it): close it, run again")
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        tmp.replace(out)
    except OSError as exc:
        log.warning("rename %s -> %s refused (%s); copying instead", tmp, out, exc)
        shutil.copytree(tmp, out)


# --- demo sheets --------------------------------------------------------------------------------------------
def _demo_sheets(store: Store, run_id: str, catalogs: Sequence[str]) -> list[dict[str, Any]]:
    """The listed sheets of the run, in list order; refuses unknown ones and any without a vendor URL."""
    rows = {
        r["catalog_file"]: dict(r)
        for r in store.conn.execute("SELECT * FROM sheets WHERE run_id = ?", (run_id,))
    }
    missing = [c for c in catalogs if c not in rows]
    if missing:
        raise ConfigError(f"not sheets of {run_id}: {', '.join(missing)}")
    no_url = [c for c in catalogs if not rows[c]["source_url"]]
    if no_url:
        raise ConfigError(f"no source_url (the replay links the vendor PDF): {', '.join(no_url)}")
    return [rows[c] for c in catalogs]


def demo_pages(detail: dict[str, Any]) -> list[int]:
    """Every page the screens can show for a sheet: its flags' pages, its fields' pages, the pages Ember
    asked to see (get_page_image), within the sheet."""
    n = detail["sheet"]["pages"] or 0
    want: set[int] = set()
    for f in detail["flags"]:
        want |= {f["chosen_page"], f["other_page"]}
    want |= {f["page"] for f in detail["fields"]}
    for c in detail["tool_calls"]:
        if c["tool"] == "get_page_image":
            page = _page_number(c["args"].get("page"))
            if page is not None:
                want.add(page)
    return sorted(p for p in want if 1 <= p <= n)


def _page_number(raw: Any) -> int | None:
    """A get_page_image page as the web reads it (`Number(args.page)`): a whole number, or None."""
    try:
        n = float(str(raw).strip())
    except ValueError:
        return None
    return int(n) if n.is_integer() else None


def box_texts(detail: dict[str, Any], page: int) -> list[str]:
    """Every text a screen asks boxes for on `page`: the queue's chosen / other values on their pages, each
    field's value on its page (Sheet detail; a page Ember asked for boxes the same values)."""
    texts: list[str] = []
    for f in detail["flags"]:
        if f["chosen_page"] == page:
            texts.append(f["chosen_value"])
        if f["other_page"] == page:
            texts.append(f["other_value"])
    texts += [f["value_raw"] for f in detail["fields"] if f["page"] == page]
    return [t for t in dict.fromkeys(texts) if t.strip()]


def _render_sheet(store: Store, sheet: dict[str, Any], out: Path) -> list[int]:
    detail = queries.sheet_detail(store.conn, sheet["id"])
    assert detail is not None
    d = detail.model_dump(mode="json")
    pdf = Path(sheet["path"])
    if not pdf.is_file():
        raise ConfigError(f"{sheet['catalog_file']}: {pdf} is not on this machine (the renders need it)")
    done: list[int] = []
    for n in demo_pages(d):
        try:
            png = pages.render(pdf, n)
        except pages.PageError as exc:
            log.warning("%s page %d not rendered: %s", sheet["catalog_file"], n, exc)
            continue
        target = out / "pages" / str(sheet["id"]) / f"{n}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(png)
        rects = {t: [r.model_dump(mode="json") for r in pages.boxes(pdf, n, t)] for t in box_texts(d, n)}
        _write_json(out / "boxes" / str(sheet["id"]) / f"{n}.json", rects)
        done.append(n)
    return done


# --- source lines (sheets without renders, 03 §5) -----------------------------------------------------------
def _queued_by_sheet(store: Store, run_id: str) -> dict[int, list[dict[str, Any]]]:
    rows = store.conn.execute(
        "SELECT f.*, s.path FROM flags f JOIN sheets s ON s.id = f.sheet_id"
        f" WHERE s.run_id = ? AND f.status = 'open' AND f.type IN ({','.join('?' * len(QUEUED_TYPES))})"
        " ORDER BY f.sheet_id, f.id",
        (run_id, *sorted(QUEUED_TYPES)),
    )
    out: dict[int, list[dict[str, Any]]] = {}
    for r in rows:
        out.setdefault(r["sheet_id"], []).append(dict(r))
    return out


def source_lines(texts: Sequence[str], flags: Iterable[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """{field: [{page, value, line}]}: the first packet line on the page holding the value (case-insensitive);
    a value not found there gets no entry (the screen then says so)."""
    out: dict[str, list[dict[str, Any]]] = {}
    for f in flags:
        for value, page in ((f["chosen_value"], f["chosen_page"]), (f["other_value"], f["other_page"])):
            if not value.strip() or not 1 <= page <= len(texts):
                continue
            entry = {"page": page, "value": value}
            hit = _line_with(texts[page - 1], value)
            if hit is not None and {**entry, "line": hit.strip()} not in out.get(f["field"], []):
                out.setdefault(f["field"], []).append({**entry, "line": hit.strip()})
    return out


def _line_with(text: str, value: str) -> str | None:
    """The first line holding the value; for a combined rating ("4.1 / 2.05", "158 A / 79 A // 161 A") that
    isn't printed joined, the first line holding its first part."""
    lines = text.splitlines()
    parts = [p for p in re.split(r"\s*/+\s*", value) if p.strip()]
    for needle in (value, *parts[:1]):
        hit = next((ln for ln in lines if needle.strip().lower() in ln.lower()), None)
        if hit is not None:
            return hit
    return None


def _source_lines(pdf: Path, flags: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    if not pdf.is_file():
        log.warning("%s is not on this machine: no source lines", pdf)
        return {}
    return source_lines(intake.page_texts(intake.packet_text(pdf)), flags)


# --- events, exports, preview -------------------------------------------------------------------------------
def _events(store: Store, path: Path) -> tuple[list[dict[str, Any]], float]:
    """The run's events, every sheet_done enriched to its FeedRow from the store (as the SSE stream does)."""
    events = []
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip():
            continue
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            log.warning("events.jsonl line %d is not JSON: skipped (as the live stream skips it)", n)
            continue
        if not isinstance(event, dict) or "type" not in event:
            continue
        row = event.get("row")
        if event["type"] == "sheet_done" and not (isinstance(row, dict) and isinstance(row.get("id"), int)):
            log.warning("events.jsonl line %d: sheet_done without a sheet id: skipped", n)
            continue
        events.append(event)
    ids = [e["row"]["id"] for e in events if e.get("type") == "sheet_done" and isinstance(e.get("row"), dict)]
    rows = {r.id: r.model_dump(mode="json") for r in queries.feed_rows(store.conn, ids)}
    for e in events:
        if e.get("type") == "sheet_done" and isinstance(e.get("row"), dict) and e["row"].get("id") in rows:
            e["row"] = rows[e["row"]["id"]]
    duration = max((float(e.get("t", 0)) for e in events), default=0.0)
    return events, duration


def _copy_exports(store: Store, run_id: str, out: Path) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        exports.write_tables(run_id, Path(tmp), store=store, include_queued=True)
        out.mkdir(parents=True, exist_ok=True)
        for name in EXPORT_FILES:
            shutil.copyfile(Path(tmp) / name, out / name)
    return len(EXPORT_FILES)


def _preview(maximo_csv: Path, catalog: str) -> dict[str, Any]:
    rows = csv.DictReader(io.StringIO(maximo_csv.read_text(encoding="utf-8-sig")))
    picked = [MaximoRowOut(**r).model_dump() for r in rows if r["ASSETNUM"] == catalog][:PREVIEW_ROWS]
    if not picked:
        raise ConfigError(f"{catalog} has no rows in maximo.csv: pick another preview motor")
    return {"catalog": catalog, "rows": picked}


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")


def _write_lines(path: Path, records: Iterable[Any], *, as_json: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        for r in records:
            fh.write((json.dumps(r, separators=(",", ":")) if as_json else str(r)) + "\n")
