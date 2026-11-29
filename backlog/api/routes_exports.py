"""Export downloads (TRD §3/§4, plan D2): rewritten first when the store changed since they were written.

Three groups, each with its own stamp so a review never rewrites more than it changed: the tables
(register, Maximo, queue, report), the include-queued Maximo files (`with-queued/`, the only files that
option changes) and the public trace (it changes only when the run makes API calls; 179 MB on R2). A lock
per group makes concurrent downloads wait for one rewrite; table files are read into memory under that lock,
so a response never streams a file another request is rewriting.
"""

import csv
import io
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse, Response

from backlog import config, exports, queries
from backlog.api.app import get_settings, get_store, not_found
from backlog.models import MaximoRowOut
from backlog.store import Store

router = APIRouter()
Kind = Literal[
    "register.csv", "register.xlsx", "maximo.csv", "maximo.xlsx", "queue.csv", "report.md", "trace.jsonl"
]
MEDIA = {
    ".csv": "text/csv; charset=utf-8",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".md": "text/markdown; charset=utf-8",
    ".jsonl": "application/x-ndjson",
}
QUEUED_DIR = "with-queued"  # include-queued Maximo files never mix with the default ones (plan D2)
_locks: dict[Path, threading.Lock] = {}
_locks_guard = threading.Lock()


def _lock(stamp: Path) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(stamp, threading.Lock())


@router.get("/exports/{run_id}/{kind}", response_model=None)
def export_file(
    run_id: str,
    kind: Kind,
    store: Annotated[Store, Depends(get_store)],
    settings: Annotated[config.Settings, Depends(get_settings)],
    include_queued: bool = False,
) -> Response:
    """One export file of the run, rewritten first if the store changed (include_queued: Maximo only)."""
    if store.run(run_id) is None:
        raise not_found(f"run {run_id}")
    base = exports.export_dir(settings, run_id)
    if kind == "trace.jsonl":

        def write_trace() -> object:
            return exports.write_trace(run_id, base, store=store, traces_dir=settings.traces_dir)

        stamp = base / ".trace-version"
        with _lock(stamp):
            _refresh(stamp, queries.trace_version(store.conn, run_id), write_trace, base / kind)
        return FileResponse(base / kind, filename=kind, media_type=MEDIA[".jsonl"])
    queued_maximo = include_queued and kind.startswith("maximo.")
    out = base / QUEUED_DIR if queued_maximo else base
    stamp = out / ".store-version"

    def write() -> object:
        if queued_maximo:
            return exports.write_maximo_for(run_id, out, store=store, include_queued=True)
        return exports.write_tables(run_id, out, store=store)

    # include-queued Maximo: its own file names and a REVIEW_STATUS column (never the default files)
    name = f"{exports.MAXIMO_UNVERIFIED}{Path(kind).suffix}" if queued_maximo else kind
    with _lock(stamp):
        _refresh(stamp, queries.store_version(store.conn, run_id), write, out / name)
        body = (out / name).read_bytes()
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    return Response(body, media_type=MEDIA[Path(kind).suffix], headers=headers)


@router.get("/runs/{run_id}/maximo-preview")
def maximo_preview(
    run_id: str,
    catalog: str,
    store: Annotated[Store, Depends(get_store)],
    settings: Annotated[config.Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> list[MaximoRowOut]:
    """The first `limit` rows of maximo.csv for one motor (ASSETNUM = catalog), as the file has them."""
    if store.run(run_id) is None:
        raise not_found(f"run {run_id}")
    base = exports.export_dir(settings, run_id)
    stamp = base / ".store-version"
    with _lock(stamp):
        _refresh(
            stamp,
            queries.store_version(store.conn, run_id),
            lambda: exports.write_tables(run_id, base, store=store),
            base / "maximo.csv",
        )
        text = (base / "maximo.csv").read_text(encoding="utf-8-sig")
    rows = [r for r in csv.DictReader(io.StringIO(text)) if r["ASSETNUM"] == catalog]
    return [MaximoRowOut(**r) for r in rows[:limit]]


def _refresh(stamp: Path, version: str, write: Callable[[], object], target: Path) -> None:
    """Run `write` unless the files next to `stamp` were written from this store version and `target` is
    there (a folder from an earlier build may have a current stamp but not the file now served)."""
    if target.is_file() and stamp.is_file() and stamp.read_text(encoding="utf-8") == version:
        return
    write()
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(version, encoding="utf-8")
