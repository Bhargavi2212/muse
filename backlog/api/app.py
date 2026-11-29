"""FastAPI factory (TRD §3, 07 §1.1): read routes now (Phase 3 U2); live events, pages, actions follow.

The API listens on 127.0.0.1 only (spec §2: a run started from the UI holds the API key in-process) and
allows CORS only from the Vite dev server. Each request opens its own read-only store connection.
"""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from backlog import config
from backlog.store import Store

HOST = "127.0.0.1"
DEFAULT_PORT = 8000
DEV_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]  # Vite dev server
ALLOWED_HOSTS = ["127.0.0.1", "localhost"]  # Host header check: no DNS rebinding onto the local API


def create_app(settings: config.Settings) -> FastAPI:
    """The app for these settings; routes come from the routes_* modules."""
    from backlog.api import routes_exports, routes_pages, routes_queue, routes_runs, routes_sheets, sse

    app = FastAPI(title="Datasheet Backlog", version="0.1.0")
    app.state.settings = settings
    app.add_middleware(CORSMiddleware, allow_origins=DEV_ORIGINS, allow_methods=["*"], allow_headers=["*"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)
    for module in (routes_runs, routes_sheets, routes_pages, routes_queue, routes_exports, sse):
        app.include_router(module.router)
    return app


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
