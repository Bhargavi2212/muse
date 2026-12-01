"""Run routes (TRD §3): corpora, the register sources, a run's summary, its sheet rows, the budget."""

import csv
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from backlog import commands, config, corpus, ember, intake, queries
from backlog.api.app import get_settings, get_store, not_found
from backlog.models import BudgetOut, CorpusOut, RegisterSourceOut, RunOut, SheetsPage, StoredSheetStatus
from backlog.store import Store

router = APIRouter()
BALDOR_TEXT = (
    "Vendor datasheet PDFs from the Common Crawl archive. AC and DC motors;"
    " DC sheets get the DC physics checks."
)
DEV_TEXT = "The tuning set. Every number from it is reported as a dev number."
XVENDOR_TEXT = (
    "Other vendors' motor sheets in four layouts (AutomationDirect cut sheets, WEG, TECO, IronHorse data"
    " sheets); accuracy only on the hand-keyed ones, per layout."
)


@router.get("/corpora")
def corpora(settings: Annotated[config.Settings, Depends(get_settings)]) -> list[CorpusOut]:
    """Prepared corpora with sheet counts (plan D5: cross-vendor appears in Phase 4, no placeholder)."""
    out = []
    if settings.corpus_manifest.is_file() and settings.dc_manifest.is_file():
        manifests = intake.load_manifests(settings.corpus_manifest, settings.dc_manifest)
        n = len(corpus.baldor_corpus(settings.corpus_dir, manifests).refs)
        out.append(CorpusOut(name="baldor", label="Baldor motors", n_sheets=n, description=BALDOR_TEXT))
    if settings.dev_dir.is_dir():
        n = len(list(settings.dev_dir.glob("*.pdf")))
        out.append(CorpusOut(name="dev", label="Dev set", n_sheets=n, description=DEV_TEXT))
    manifest = settings.repo_root / commands.XV_MANIFEST
    if manifest.is_file():  # plan D5: the card appears once the corpus exists (Phase 4 U2)
        with manifest.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        keyed = sum(1 for row in rows if row["keyed"] == "y")
        label = f"Other vendors ({keyed} keyed)"
        out.append(CorpusOut(name="xvendor", label=label, n_sheets=len(rows), description=XVENDOR_TEXT))
    return out


@router.get("/register")
def register_sources(store: Annotated[Store, Depends(get_store)]) -> list[RegisterSourceOut]:
    """Register sources in the store with row counts (Start screen: what a run will compare against)."""
    return queries.register_sources(store.conn)


@router.get("/runs/{run_id}")
def run(run_id: str, store: Annotated[Store, Depends(get_store)]) -> RunOut:
    """Summary of one run: counts by status, cost, cached share, flags by type and cause (TRD §3)."""
    out = queries.run_out(store.conn, run_id, store.run_summary(run_id)) if store.run(run_id) else None
    if out is None:
        raise not_found(f"run {run_id}")
    return out


@router.get("/runs/{run_id}/sheets")
def sheets(
    run_id: str,
    store: Annotated[Store, Depends(get_store)],
    status: StoredSheetStatus | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=queries.MAX_PAGE_SIZE)] = queries.PAGE_SIZE,
) -> SheetsPage:
    """Sheet rows, newest finished first (Live table; Errors filter = status=error), keyset-paged."""
    if store.run(run_id) is None:
        raise not_found(f"run {run_id}")
    try:
        return queries.sheets_page(store.conn, run_id, status=status, cursor=cursor, limit=limit)
    except queries.CursorError as e:
        raise HTTPException(422, str(e)) from e


@router.get("/budget")
def budget(settings: Annotated[config.Settings, Depends(get_settings)]) -> BudgetOut:
    """Project spend from the ledger and what is left before the $8.00 stop (TRD §5)."""
    spent = ember.Ledger(settings.ledger_path).spent
    return BudgetOut(
        spent_usd=spent, stop_usd=config.BUDGET_STOP_USD, left_usd=config.BUDGET_STOP_USD - spent
    )
