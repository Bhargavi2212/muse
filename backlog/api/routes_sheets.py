"""Sheet routes (TRD §3): one sheet's fields, flags and tool calls; its public trace."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends

from backlog import config, exports, queries
from backlog.api.app import get_settings, get_store, not_found
from backlog.models import SheetDetail
from backlog.store import Store

router = APIRouter()


@router.get("/sheets/{sheet_id}")
def sheet(sheet_id: int, store: Annotated[Store, Depends(get_store)]) -> SheetDetail:
    """One sheet: its fields, every flag and every tool call (Sheet detail)."""
    detail = queries.sheet_detail(store.conn, sheet_id)
    if detail is None:
        raise not_found(f"sheet {sheet_id}")
    return detail


@router.get("/sheets/{sheet_id}/trace")
def trace(
    sheet_id: int,
    store: Annotated[Store, Depends(get_store)],
    settings: Annotated[config.Settings, Depends(get_settings)],
) -> list[dict[str, Any]]:
    """The sheet's public trace (TRD §4: keys removed, packet text replaced by its hash)."""
    row = store.conn.execute("SELECT run_id, sha256 FROM sheets WHERE id = ?", (sheet_id,)).fetchone()
    if row is None:
        raise not_found(f"sheet {sheet_id}")
    return list(exports.public_traces(settings.traces_dir / row["run_id"], [dict(row)]))
