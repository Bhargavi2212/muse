"""Live run events over SSE (TRD §3, spec §2): tails DATA_DIR/runs/<run_id>/events.jsonl.

One source for live events: the same file whether the run was started by the API or by the CLI in another
terminal, and the file replay plays. Each `sheet_done` is enriched into a FeedRow from the store as it is
now (spec §2, plan D7/D14). Every event's SSE `id` is its line number in the file (1, 2, ...): `?from=<id>`
or the browser's Last-Event-ID header resumes after it with nothing lost or repeated. (Event `t`s can be
equal, e.g. a sheet_done and its cost event share one, so `t` can't mark a resume point.) A heartbeat comment
goes out every HEARTBEAT_S. The stream ends once the file is read to its end and the LAST status in it is
final (done, paused_budget, failed): a reconnect after the end closes at once, and a resumed run (more
events after a `done`) keeps streaming; a paused run keeps the stream open for its resume.
"""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import Response, StreamingResponse

from backlog import config, queries, runner
from backlog.api.app import get_settings, not_found
from backlog.store import Store

log = logging.getLogger(__name__)
router = APIRouter()
HEARTBEAT_S = 15.0
POLL_S = 0.25
READ_CHUNK = 1 << 20  # bytes per read: a 10k-event file streams in pieces, not one 70 MB burst
ENRICH_SLICE = 300  # sheet_done rows enriched per store query
RECONNECT_MS = 2000  # SSE `retry:` the browser waits before reconnecting
FINAL_STATUSES = frozenset({"done", "paused_budget", "failed"})


@router.get("/runs/{run_id}/events")
async def events(
    run_id: str,
    request: Request,
    settings: Annotated[config.Settings, Depends(get_settings)],
    from_id: Annotated[int | None, Query(alias="from", ge=0)] = None,
    last_event_id: Annotated[int | None, Header()] = None,
) -> Response:
    """The run's events after line `from` (or Last-Event-ID), then new ones as they are written."""
    if not settings.store_path.is_file():
        raise not_found("store")
    store = Store.open(settings.store_path, readonly=True)
    try:
        if store.run(run_id) is None:
            raise not_found(f"run {run_id}")
    finally:
        store.close()  # the stream opens its own connection; none is held by a dependency
    # a reconnect sends Last-Event-ID and keeps the first URL's `from`: the header is the newer position
    after = last_event_id if last_event_id is not None else (from_id or 0)
    path = runner.events_path(settings.runs_dir, run_id)
    ended = await asyncio.to_thread(ended_at, path)
    if ended is not None and after >= ended:
        # nothing more will come: 204 tells EventSource to stop reconnecting (review U3); the screen
        # also closes its EventSource on a final status event
        return Response(status_code=204)
    stream = stream_events(
        path,
        settings.store_path,
        after=after,
        is_disconnected=request.is_disconnected,
        should_stop=lambda: bool(getattr(request.app.state, "shutting_down", False)),
    )
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(stream, media_type="text/event-stream", headers=headers)


async def stream_events(
    path: Path,
    store_path: Path,
    *,
    after: int = 0,
    is_disconnected: Callable[[], Awaitable[bool]],
    poll_s: float = POLL_S,
    heartbeat_s: float = HEARTBEAT_S,
    clock: Callable[[], float] = time.monotonic,
    should_stop: Callable[[], bool] = lambda: False,
) -> AsyncIterator[str]:
    """SSE messages for the events after line `after`; follows the file until it ends on a final status."""
    store = Store.open(store_path, readonly=True)
    try:
        yield f"retry: {RECONNECT_MS}\n\n"
        offset, line_no, partial, status = 0, 0, b"", ""
        last_sent = clock()
        while True:
            chunk, offset, reset = _read_from(path, offset)
            if reset:  # the file was replaced or truncated: start it again
                line_no, partial, status = 0, b"", ""
            lines = (partial + chunk).split(b"\n")
            partial = lines.pop()  # an unfinished last line waits for the writer
            batch: list[tuple[int, dict[str, Any]]] = []
            for raw in lines:
                if not raw.strip():
                    continue
                line_no += 1
                event = _parse(raw)
                if event is None:
                    log.warning("skipping unreadable line %d of %s", line_no, path, extra={"event": "sse"})
                    continue
                if event.get("type") == "status":
                    status = str(event.get("status", ""))
                if line_no > after:
                    batch.append((line_no, event))
            for start in range(0, len(batch), ENRICH_SLICE):
                part = await asyncio.to_thread(_enrich, store, batch[start : start + ENRICH_SLICE])
                for event_id, event in part:
                    yield f"id: {event_id}\nevent: {event['type']}\ndata: {json.dumps(event)}\n\n"
                last_sent = clock()
            if len(chunk) == READ_CHUNK:
                continue  # more of the file is waiting: read it before anything else
            if status in FINAL_STATUSES and not partial:
                return
            if should_stop() or await is_disconnected():  # the API is shutting down, or the client left
                return
            if clock() - last_sent >= heartbeat_s:
                yield ": heartbeat\n\n"
                last_sent = clock()
            await asyncio.sleep(poll_s)
    finally:
        store.close()


def _parse(raw: bytes) -> dict[str, Any] | None:
    """One events.jsonl line, or None if it isn't an event this stream can send (skipped, logged)."""
    try:
        event = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(event, dict) or not isinstance(event.get("type"), str):
        return None
    if event["type"] == "sheet_done" and not isinstance((event.get("row") or {}).get("id"), int):
        return None
    return event


def ended_at(path: Path) -> int | None:
    """The file's last line number if the run is over (whole lines, the last status final), else None."""
    if not path.is_file():
        return None
    data = path.read_bytes()
    if data and not data.endswith(b"\n"):
        return None  # the writer is mid-line
    line_no, status = 0, ""
    for raw in data.split(b"\n"):
        if raw.strip():
            line_no += 1
            event = _parse(raw)
            if event is not None and event["type"] == "status":
                status = str(event.get("status", ""))
    return line_no if status in FINAL_STATUSES else None


def _read_from(path: Path, offset: int) -> tuple[bytes, int, bool]:
    """Up to READ_CHUNK new bytes since `offset` (none if the run hasn't written its first event); the flag
    says the file shrank below `offset` (replaced), so reading restarted at 0."""
    if not path.is_file():
        return b"", offset, False
    reset = path.stat().st_size < offset
    start = 0 if reset else offset
    with path.open("rb") as fh:
        fh.seek(start)
        data = fh.read(READ_CHUNK)
    return data, start + len(data), reset


def _enrich(store: Store, batch: list[tuple[int, dict[str, Any]]]) -> list[tuple[int, dict[str, Any]]]:
    """Replace each sheet_done's SheetRow with the sheet's FeedRow from the store, as it is now."""
    ids = [e["row"]["id"] for _, e in batch if e["type"] == "sheet_done"]
    rows = {r.id: r for r in queries.feed_rows(store.conn, ids)}
    out = []
    for event_id, event in batch:
        if event["type"] == "sheet_done" and event["row"]["id"] in rows:
            event = {**event, "row": rows[event["row"]["id"]].model_dump()}
        out.append((event_id, event))
    return out
