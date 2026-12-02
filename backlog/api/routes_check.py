"""Check a new datasheet (Phase 4 U11, docs/phases/PHASE-4-check-new-sheet.md): upload one PDF → a 1-sheet run
(the same agent, prompt, store, ledger and budget as any run) → the register compare the runner does for every
sheet → Ember's reason for each difference (F12, explain-v1) → keep yours or take the new value.

Local app only: the replay site has no API. Uploads are checked before anything is sent (PDF only, ≤ 20 MB),
saved to DATA_DIR/uploads/<id>/<name>.pdf (one folder per file, so the check is a folder run of that folder).
"Take the new value" (or a typed value) writes one register row, source `approved:<date> (<run id>)`; "Keep
mine" writes none. Each choice is one audit row, as in the queue (store.resolve_flags).
"""

import hashlib
import io
import logging
import re
from datetime import date
from pathlib import Path
from typing import Annotated

import pypdfium2 as pdfium
from fastapi import APIRouter, Depends, HTTPException, UploadFile

from backlog import commands, config, ember, queue_view, register, run_control
from backlog.api.app import get_settings, not_found
from backlog.api.routes_control import _item_flags, _selection, get_runs
from backlog.errors import BacklogError, BudgetStop, ConfigError, DirtyTree
from backlog.logging_setup import LOGGER_NAME
from backlog.models import (
    CheckDecideIn,
    CheckDecision,
    CheckResultOut,
    CheckUploadOut,
    EstimateIn,
    RunActionOut,
)
from backlog.store import APPROVED_PREFIX, Store, open_store

router = APIRouter()

MAX_BYTES = 20 * 1024 * 1024
UPLOADS = "uploads"
CHECK_PREFIX = "check-"
# The Baldor database copies loaded as your records (the 26 dev motors + the 200 sealed ones, public since
# the sealed lock): shown as one records set (Bhargavi, Dec 1)
BALDOR_COPY = ("Baldor product database (saved Nov 26)", "sealed")
BALDOR_COPY_NAME = "Baldor product database copy (226 motors, saved Nov 26)"
CHOICE_ACTION = {"keep": "other", "take": "accept", "edit": "edit"}
STATUS_CHOICE = {"other": "keep", "accepted": "take", "edited": "edit"}


def records_name(store: Store) -> str:
    """Your records as one name: the Baldor copies as one set, then any other source, then approved values."""
    sources = [
        r["source"]
        for r in store.rows(
            "SELECT DISTINCT source FROM register WHERE source NOT LIKE 'run:%' ORDER BY source"
        )
    ]
    names: list[str] = []
    both = all(s in sources for s in BALDOR_COPY)
    if both:
        names.append(BALDOR_COPY_NAME)
    names += [s for s in sources if not (both and s in BALDOR_COPY) and not s.startswith(APPROVED_PREFIX)]
    if any(s.startswith(APPROVED_PREFIX) for s in sources):
        names.append("the values you approved")
    return ", ".join(names) or "none loaded"


def _folder(settings: config.Settings, upload_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{16}", upload_id):
        raise not_found(f"upload {upload_id}")
    folder = settings.data_dir / UPLOADS / upload_id
    if not folder.is_dir():
        raise not_found(f"upload {upload_id}")
    return folder


@router.post("/sheets/check")
async def upload(
    file: UploadFile, settings: Annotated[config.Settings, Depends(get_settings)]
) -> CheckUploadOut:
    """Save one PDF (≤ 20 MB, checked before anything is sent) and say what a check would cost. $0."""
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "the file is over 20 MB")
    if not data.startswith(b"%PDF"):
        raise HTTPException(415, "not a PDF")
    try:
        pages = len(pdfium.PdfDocument(io.BytesIO(data)))
    except pdfium.PdfiumError as exc:
        raise HTTPException(415, f"the PDF can't be read: {exc}") from exc
    upload_id = hashlib.sha256(data).hexdigest()[:16]
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", Path(file.filename or "sheet.pdf").stem)[:80] or "sheet"
    folder = settings.data_dir / UPLOADS / upload_id
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.pdf"):  # the same bytes under another name: one file per upload
        if old.name != f"{stem}.pdf":
            old.unlink()
    (folder / f"{stem}.pdf").write_bytes(data)
    store = open_store(settings)
    try:
        records = records_name(store)
    finally:
        store.close()
    est = config.EST_USD_PER_SHEET * config.ESTIMATE_MARGIN + commands.EST_USD_PER_EXPLAIN
    left = config.BUDGET_STOP_USD - ember.Ledger(settings.ledger_path).spent
    return CheckUploadOut(
        upload_id=upload_id, file_name=f"{stem}.pdf", pages=pages, records=records, est_usd=est, left_usd=left
    )


@router.post("/sheets/check/{upload_id}/run", status_code=202)
def start_check(
    upload_id: str,
    settings: Annotated[config.Settings, Depends(get_settings)],
    runs: Annotated[run_control.RunManager, Depends(get_runs)],
) -> RunActionOut:
    """Check it (COSTS MONEY, ≈ $0.004 with one explanation): a 1-sheet run of the upload, refused like any
    run. A file already checked at this commit opens its result instead of running again; a check that failed
    or was paused after its intake resumes."""
    folder = _folder(settings, upload_id)
    try:
        commit = commands.require_clean(settings.repo_root)
        run_id = f"{CHECK_PREFIX}{commit}-{upload_id[:8]}"
        store = open_store(settings)
        try:
            existing = store.run(run_id)
        finally:
            store.close()
        if existing is not None and existing["status"] == "done":
            return RunActionOut(run_id=run_id, message="already checked")
        est = config.EST_USD_PER_SHEET * config.ESTIMATE_MARGIN + commands.EST_USD_PER_EXPLAIN
        left = config.BUDGET_STOP_USD - ember.Ledger(settings.ledger_path).spent
        if est > left:
            raise BudgetStop(f"estimate ${est:.4f} is above the ${left:.4f} left")
        if existing is not None and existing["n_found"]:  # failed or paused after intake: resume it
            runs.resume(run_id, commit=commit, concurrency=1)
            return RunActionOut(run_id=run_id, message="resumed")
        runs.check_can_spend()
        selection = _selection(settings, EstimateIn(folder=str(folder)))
        runs.start_new(selection, run_id=run_id, commit=commit, concurrency=1, est_usd=est)
    except (DirtyTree, BudgetStop, run_control.RunConflict, ConfigError) as exc:
        raise HTTPException(409, str(exc)) from exc
    return RunActionOut(run_id=run_id, message="started")


def _check_run(store: Store, run_id: str) -> dict[str, object]:
    if not run_id.startswith(CHECK_PREFIX):
        raise not_found(f"check {run_id}")
    run = store.run(run_id)
    if run is None:
        raise not_found(f"check {run_id}")
    return run


@router.post("/sheets/check/runs/{run_id}/explain")
def explain(run_id: str, settings: Annotated[config.Settings, Depends(get_settings)]) -> RunActionOut:
    """Ember's reason for each difference (F12, COSTS MONEY: one call each, ≈ $0.002), once the run is
    done."""
    store = open_store(settings)
    try:
        run = _check_run(store, run_id)
    finally:
        store.close()
    if run["status"] != "done":
        raise HTTPException(409, f"{run_id} is {run['status']}: explain once it is done")
    lines: list[str] = []
    logger = logging.getLogger(LOGGER_NAME)
    kept = list(logger.handlers)  # explain_mismatches sets its own run log; the API's comes back after
    try:
        code = commands.explain_mismatches(
            settings, run_id, yes=True, echo=lines.append, confirm=lambda _: True
        )
    except (BudgetStop, ConfigError) as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        for handler in list(logger.handlers):
            if handler not in kept:
                logger.removeHandler(handler)
                handler.close()
        for handler in kept:
            if handler not in logger.handlers:
                logger.addHandler(handler)
    return RunActionOut(run_id=run_id, message=lines[-1] if lines else f"exit {code}")


@router.get("/sheets/check/runs/{run_id}")
def result(run_id: str, settings: Annotated[config.Settings, Depends(get_settings)]) -> CheckResultOut:
    """The check's result: the sheet's differences from your records (with Ember's reason), the values that
    match, the sheet's own warnings, and what was decided."""
    store = open_store(settings)
    try:
        run = _check_run(store, run_id)
        out = CheckResultOut(run_id=run_id, status=str(run["status"]), records=records_name(store))
        sheets = store.sheets(run_id)
        if not sheets:
            return out
        sheet = sheets[0]
        out.sheet_id, out.catalog = sheet["id"], sheet["catalog_extracted"] or sheet["catalog_file"]
        fields = store.rows("SELECT * FROM fields WHERE sheet_id = ? ORDER BY field", sheet["id"])
        out.ratings_read = sum(1 for f in fields if (f["value_raw"] or "").strip())
        items = [i for g in queue_view.queue(store.conn, run_id).groups for c in g.causes for i in c.items]
        out.differences = [i for i in items if i.type == "register_mismatch"]
        out.others = [i for i in items if i.type != "register_mismatch"]
        reg = store.rows(
            "SELECT field FROM flags WHERE sheet_id = ? AND type = 'register_mismatch' AND status != 'info'",
            sheet["id"],
        )
        differ = {r["field"] for r in reg}
        out.same = [f["field"] for f in fields if f["register_value"] and f["field"] not in differ]
        decided = store.rows(
            "SELECT id, field, status, value_after, chosen_value, other_value FROM flags WHERE sheet_id = ?"
            " AND type = 'register_mismatch' AND status IN ('accepted', 'other', 'edited') ORDER BY id",
            sheet["id"],
        )
        cards: dict[tuple[object, ...], dict[str, object]] = {}  # one per card, as the queue groups them
        for r in decided:
            cards.setdefault((r["field"], r["chosen_value"], r["other_value"], r["status"]), r)
        out.decided = [
            CheckDecision(
                flag_id=int(str(r["id"])),
                field=str(r["field"]),
                choice=STATUS_CHOICE[str(r["status"])],
                value=str(r["value_after"] or ""),
            )
            for r in cards.values()
        ]
        return out
    finally:
        store.close()


@router.post("/sheets/check/runs/{run_id}/decide")
def decide(
    run_id: str, body: CheckDecideIn, settings: Annotated[config.Settings, Depends(get_settings)]
) -> CheckDecision:
    """Keep mine / take the new value / type the right value: one audit row (as in the queue); taking or
    typing a value also writes it to your records (`approved:<date> (<run id>)`)."""
    if body.choice == "edit" and not (body.value or "").strip():
        raise HTTPException(422, "type a value")
    store = open_store(settings)
    try:
        _check_run(store, run_id)
        flag = store.conn.execute(
            "SELECT f.*, s.run_id, s.catalog_extracted, s.catalog_file FROM flags f JOIN sheets s"
            " ON s.id = f.sheet_id WHERE f.id = ?",
            (body.flag_id,),
        ).fetchone()
        if flag is None or flag["run_id"] != run_id or flag["type"] != "register_mismatch":
            raise not_found(f"difference {body.flag_id} in {run_id}")
        if body.choice == "take" and not (flag["chosen_value"] or "").strip():
            raise HTTPException(422, "the sheet gives no value to take: keep yours or type one")
        ids = _item_flags(store, body.flag_id)  # every warning on the card (two sources, one value pair)
        store.resolve_flags(ids, CHOICE_ACTION[body.choice], body.value)  # type: ignore[arg-type]
        value = store.conn.execute("SELECT value_after FROM flags WHERE id = ?", (body.flag_id,)).fetchone()[
            0
        ]
        if body.choice != "keep":
            catalog = flag["catalog_extracted"] or register.register_catalog(flag["catalog_file"])
            source = f"{APPROVED_PREFIX}{date.today().isoformat()} ({run_id})"
            store.add_register_rows(
                [{"catalog": catalog, "field": flag["field"], "value": value or "", "source": source}],
                sealed_lock=settings.sealed_lock,
            )
    except BacklogError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        store.close()
    return CheckDecision(flag_id=body.flag_id, field=flag["field"], choice=body.choice, value=value or "")
