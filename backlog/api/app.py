"""FastAPI factory (TRD §3, 07 §1.1): the local API for the screens (Phase 3 U2-U5).

The API listens on 127.0.0.1 only (spec §2: a run started from the UI holds the API key in-process),
refuses other Host headers (no DNS rebinding), and allows CORS only from the Vite dev server. Every write
(POST) must carry the `X-Backlog: 1` header and, when the browser sends an Origin, come from this machine:
a cross-site page can't send a custom header without a CORS preflight, which only the dev server passes, so
no other website can start, resume or pause a run, resolve a flag or load register rows (review U5). Each
request opens its own store connection. On shutdown, runs started here are paused, then cancelled, so every
billed call has its ledger line and the ledger lock is released.
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from backlog import config
from backlog.store import Store

HOST = "127.0.0.1"
DEFAULT_PORT = 8000
DEV_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]  # Vite dev server
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]  # Host header check: no DNS rebinding onto the local API
WRITE_HEADER = "x-backlog"  # every POST sends `X-Backlog: 1` (forces a CORS preflight cross-site)
READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def create_app(settings: config.Settings) -> FastAPI:
    """The app for these settings; routes come from the routes_* modules."""
    from backlog.api import (
        routes_check,
        routes_control,
        routes_evidence,
        routes_exports,
        routes_pages,
        routes_queue,
        routes_runs,
        routes_sheets,
        sse,
    )
    from backlog.run_control import RunManager

    runs = RunManager(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await run_in_threadpool(runs.shutdown)

    app = FastAPI(title="Datasheet Backlog", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.runs = runs  # runs started from the screens (Phase 3 U5)
    app.state.shutting_down = False  # set by serve.SafeServer on the first exit signal
    app.add_middleware(CORSMiddleware, allow_origins=DEV_ORIGINS, allow_methods=["*"], allow_headers=["*"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    app.middleware("http")(_local_writes_only)
    for module in (
        routes_runs,
        routes_sheets,
        routes_pages,
        routes_queue,
        routes_exports,
        routes_control,
        routes_evidence,
        routes_check,
        sse,
    ):
        app.include_router(module.router)
    return app


async def _local_writes_only(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Refuse a write without `X-Backlog: 1`, or from an Origin that isn't this machine (review U5: CSRF)."""
    if request.method not in READ_METHODS:
        origin = request.headers.get("origin")
        local = origin is None or urlsplit(origin).hostname in ALLOWED_HOSTS
        if request.headers.get(WRITE_HEADER) != "1" or not local:
            return JSONResponse({"detail": "writes come from this machine's screens only"}, status_code=403)
    return await call_next(request)


def get_settings(request: Request) -> config.Settings:
    """The settings the app was made with."""
    settings: config.Settings = request.app.state.settings
    return settings


def get_store(settings: Annotated[config.Settings, Depends(get_settings)]) -> Iterator[Store]:
    """A read-only store for one request (the writers are the runner and the review actions)."""
    if not settings.store_path.is_file():
        raise HTTPException(404, "no store yet: start a run first")
    store = Store.open(settings.store_path, readonly=True)
    try:
        yield store
    finally:
        store.close()


def not_found(what: str) -> HTTPException:
    """404 naming what is missing."""
    return HTTPException(404, f"{what} not found")
