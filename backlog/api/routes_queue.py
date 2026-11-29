"""Review queue route (TRD §3, plan D3): open queued flags as items, grouped type → cause."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from backlog import queue_view
from backlog.api.app import get_store, not_found
from backlog.models import QueueOut, StoredFlagCause, StoredFlagType
from backlog.store import Store

router = APIRouter()


@router.get("/queue")
def queue(
    run: str,
    store: Annotated[Store, Depends(get_store)],
    flag_type: Annotated[StoredFlagType | None, Query(alias="type")] = None,
    field: str | None = None,
    cause: StoredFlagCause | None = None,
    vendor: str | None = None,
) -> QueueOut:
    """Open queued flags as items (plan D3), grouped type → cause, with pattern counts."""
    if store.run(run) is None:
        raise not_found(f"run {run}")
    return queue_view.queue(store.conn, run, type_=flag_type, field=field, cause=cause, vendor=vendor)
