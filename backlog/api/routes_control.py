"""Run control and review actions (TRD §3, Phase 3 U5): estimate, start, pause, resume, resolve, register.

Starting or resuming spends money: the same refusals as `backlog run` (dirty tree or frozen files changed
→ 409, estimate over the budget left → 409, another spending process holds the ledger lock → 409). The
screen only calls `POST /runs` after its own confirm dialog (spec §2). Sealed register rows load only
through the CLI (CLAUDE.md §2.5): there is no HTTP path to them.
"""

import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from backlog import commands, config, register, run_control
from backlog.api.app import get_settings, not_found
from backlog.errors import BacklogError, BudgetStop, ConfigError, DirtyTree, SealViolation
from backlog.models import (
    EstimateIn,
    EstimateOut,
    PatternIn,
    PatternOut,
    RegisterLoadOut,
    ResolveIn,
    ResolveOut,
    RunActionOut,
    Selection,
    StartIn,
    UndoIn,
    UndoOut,
)
from backlog.store import ACTION_STATUS, Store, open_store

router = APIRouter()
TRIAL_SEED = 20261128  # `backlog run --trial` defaults (cli.py)
MAX_CSV_BYTES = 5_000_000  # a plant register is a few thousand rows


def get_runs(request: Request) -> run_control.RunManager:
    """The app's one RunManager (runs started from the screens)."""
    runs: run_control.RunManager = request.app.state.runs
    return runs


def _selection(settings: config.Settings, body: EstimateIn) -> Selection:
    if (body.corpus is None) == (body.folder is None):
        raise HTTPException(422, "choose a corpus or a folder")
    folder = Path(body.folder) if body.folder else None
    if folder is not None and not folder.is_dir():
        raise HTTPException(422, f"{folder} is not a folder on this machine")
    try:
        return commands.select(settings, corpus_name=body.corpus, folder=folder, trial=body.trial_n,
                               seed=TRIAL_SEED, include_dc=0, exclude_sealed=False,
                               exclude_dev=False)  # fmt: skip
    except ConfigError as exc:
        raise HTTPException(422, str(exc)) from exc


def _estimate_out(settings: config.Settings, body: EstimateIn, commit: str) -> tuple[Selection, EstimateOut]:
    selection = _selection(settings, body)
    est = run_control.estimate(settings, selection)
    folder = Path(body.folder) if body.folder else None
    run_id = commands.run_id_for(selection, commit, body.trial_n, folder)
    names = EstimateOut.model_fields.keys() - {"run_id", "over_budget", "blocked", "usd_per_sheet", "margin"}
    return selection, EstimateOut(
        run_id=run_id,
        over_budget=est.over_budget,
        usd_per_sheet=config.EST_USD_PER_SHEET,
        margin=config.ESTIMATE_MARGIN,
        **{n: getattr(est, n) for n in names},
    )


@router.post("/runs/estimate")
def estimate(
    body: EstimateIn,
    settings: Annotated[config.Settings, Depends(get_settings)],
    runs: Annotated[run_control.RunManager, Depends(get_runs)],
) -> EstimateOut:
    """`backlog run`'s numbers before y/N, plus text-layer counts ($0; the first scan of a corpus is slow).
    `blocked` names what would refuse a start right now (POST /runs checks again: this is for the screen)."""
    try:
        commit, _dirty = commands.commit_of(settings.repo_root)  # names the run; starting re-checks it
    except ConfigError:
        commit = "uncommitted"
    out = _estimate_out(settings, body, commit)[1]
    return out.model_copy(update={"blocked": _blocked(settings, runs, out.run_id)})


def _blocked(settings: config.Settings, runs: run_control.RunManager, run_id: str) -> str | None:
    """The first refusal `POST /runs` would give before spending (budget aside: `over_budget` says that)."""
    try:
        commands.require_clean(settings.repo_root)
        runs.check_can_spend()
        runs.check_new(run_id)
    except (DirtyTree, ConfigError, run_control.RunConflict) as exc:
        return str(exc)
    return None


@router.post("/runs", status_code=202)
def start(
    body: StartIn,
    settings: Annotated[config.Settings, Depends(get_settings)],
    runs: Annotated[run_control.RunManager, Depends(get_runs)],
) -> RunActionOut:
    """Start a run in this process (COSTS MONEY; the screen confirms first). Refused like `backlog run`."""
    try:
        commit = commands.require_clean(settings.repo_root)
        runs.check_can_spend()
        selection, est = _estimate_out(settings, body, commit)
        if est.over_budget:
            raise BudgetStop(f"estimate ${est.est_usd:.4f} is above the ${est.left_usd:.4f} left")
        runs.start_new(
            selection, run_id=est.run_id, commit=commit, concurrency=body.concurrency, est_usd=est.est_usd
        )
    except (DirtyTree, BudgetStop, run_control.RunConflict) as exc:
        raise HTTPException(409, str(exc)) from exc
    except ConfigError as exc:
        raise HTTPException(409, str(exc)) from exc
    return RunActionOut(run_id=est.run_id, message=f"started (estimate ${est.est_usd:.4f})")


@router.post("/runs/{run_id}/pause", status_code=202)
def pause(run_id: str, runs: Annotated[run_control.RunManager, Depends(get_runs)]) -> RunActionOut:
    """Start no more sheets; running ones finish (03 §1). Only a run started from the screens."""
    try:
        runs.pause(run_id)
    except run_control.RunConflict as exc:
        raise HTTPException(409, str(exc)) from exc
    return RunActionOut(run_id=run_id, message="pausing: running sheets finish first")


@router.post("/runs/{run_id}/resume", status_code=202)
def resume(
    run_id: str,
    settings: Annotated[config.Settings, Depends(get_settings)],
    runs: Annotated[run_control.RunManager, Depends(get_runs)],
) -> RunActionOut:
    """Resume a paused or interrupted run in this process (COSTS MONEY); refused for paused_budget."""
    if not settings.store_path.is_file():
        raise not_found(f"run {run_id}")
    store = open_store(settings)
    try:
        if store.run(run_id) is None:
            raise not_found(f"run {run_id}")
    finally:
        store.close()
    try:
        commit = commands.require_clean(settings.repo_root)
        runs.resume(run_id, commit=commit, concurrency=config.CONCURRENCY)
    except (DirtyTree, BudgetStop, ConfigError) as exc:
        raise HTTPException(409, str(exc)) from exc
    return RunActionOut(run_id=run_id, message="resumed")


@router.post("/flags/{flag_id}/resolve")
def resolve(
    flag_id: int, body: ResolveIn, settings: Annotated[config.Settings, Depends(get_settings)]
) -> ResolveOut:
    """Resolve the queue item this flag is in (plan D3): every flag in it, one audit row each (03 §2)."""
    if body.action == "edit" and body.value is None:
        raise HTTPException(422, "edit needs a value")
    store = open_store(settings)
    try:
        ids = _item_flags(store, flag_id)
        store.resolve_flags(ids, body.action, body.value)
        row = store.conn.execute("SELECT value_after FROM flags WHERE id = ?", (flag_id,)).fetchone()
    except BacklogError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        store.close()
    return ResolveOut(flag_ids=ids, status=ACTION_STATUS[body.action], value_after=row["value_after"])


def _item_flags(store: Store, flag_id: int) -> list[int]:
    """The open flags of the same queue item as `flag_id` (same sheet, field, type and value pair)."""
    flag = store.conn.execute("SELECT * FROM flags WHERE id = ?", (flag_id,)).fetchone()
    if flag is None:
        raise not_found(f"flag {flag_id}")
    rows = store.conn.execute(
        "SELECT id FROM flags WHERE sheet_id = ? AND field = ? AND type = ? AND chosen_value IS ?"
        " AND other_value IS ? AND status = 'open' ORDER BY id",  # IS: a blank (NULL) value matches too
        (flag["sheet_id"], flag["field"], flag["type"], flag["chosen_value"], flag["other_value"]),
    ).fetchall()
    ids = [r["id"] for r in rows]
    return ids if flag_id in ids else [flag_id]  # a resolved flag: resolve_flags refuses it


@router.post("/patterns/resolve")
def resolve_pattern(
    body: PatternIn, settings: Annotated[config.Settings, Depends(get_settings)]
) -> PatternOut:
    """Phase 4 U3: every open card of one pattern (type + cause) of a run, one action; one audit row per flag
    with a shared bulk_id (05). Cards already resolved are left as they are."""
    store = open_store(settings)
    try:
        if store.run(body.run) is None:
            raise not_found(f"run {body.run}")
        bulk_id, n_items, n_flags = store.resolve_pattern(body.run, body.type, body.cause, body.action)
    except BacklogError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        store.close()
    return PatternOut(bulk_id=bulk_id, n_items=n_items, n_flags=n_flags)


@router.post("/patterns/undo")
def undo_pattern(body: UndoIn, settings: Annotated[config.Settings, Depends(get_settings)]) -> UndoOut:
    """Undo a pattern action: its flags reopen with their earlier values; one `undo` audit row each (05)."""
    store = open_store(settings)
    try:
        n_flags = store.undo_bulk(body.bulk_id)
    except BacklogError as exc:
        raise HTTPException(409, str(exc)) from exc
    finally:
        store.close()
    return UndoOut(bulk_id=body.bulk_id, n_flags=n_flags)


@router.post("/register/load")
def register_load(
    settings: Annotated[config.Settings, Depends(get_settings)],
    source: Annotated[str, Form()],
    file: Annotated[UploadFile | None, File()] = None,
) -> RegisterLoadOut:
    """`register-load dev` or a CSV upload (catalog,field,value,source). Sealed rows: CLI only."""
    try:
        if source == "dev":
            rows = register.load_dev(settings.require("dev_dir"))
        elif source == "csv" and file is not None:
            data = file.file.read(MAX_CSV_BYTES + 1)
            if len(data) > MAX_CSV_BYTES:
                raise HTTPException(422, f"{file.filename}: larger than {MAX_CSV_BYTES // 1_000_000} MB")
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "upload.csv"  # a fixed name: the upload's own may not be valid here
                path.write_bytes(data)
                try:
                    rows = register.load_csv(path)
                except (ConfigError, SealViolation) as exc:  # name the user's file, not the temp path
                    raise type(exc)(str(exc).replace(str(path), file.filename or "the file")) from exc
        else:
            raise HTTPException(422, "source must be dev, or csv with a file (sealed rows load from the CLI)")
        store = open_store(settings)
        try:
            n = store.add_register_rows(rows, sealed_lock=settings.sealed_lock)
        finally:
            store.close()
    except (ConfigError, SealViolation) as exc:
        raise HTTPException(422, str(exc)) from exc
    except UnicodeDecodeError as exc:
        raise HTTPException(422, f"{file.filename if file else 'file'}: not UTF-8 text") from exc
    return RegisterLoadOut(source=source, rows=n, catalogs=len({r["catalog"] for r in rows}))
