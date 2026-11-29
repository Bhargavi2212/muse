"""`backlog serve`: uvicorn on 127.0.0.1 with a shutdown that can't lose a billed call (Phase 3 U5 review).

uvicorn runs the app's shutdown hook only after every connection has closed, and a second Ctrl+C
force-quits without it; the Live screen keeps an event stream open for the whole run. So the first exit
signal itself starts `RunManager.shutdown` (pause, let running sheets finish, then cancel what is in
flight, each call recorded as a billed hang) on a non-daemon thread: the interpreter waits for that thread
even after a force quit, so every billed call gets its ledger line and the ledger lock is released. Event
streams end as soon as `app.state.shutting_down` is set, and a bounded graceful-shutdown timeout stops
uvicorn waiting on anything else.
"""

import threading
from types import FrameType

import uvicorn
from fastapi import FastAPI

from backlog import config
from backlog.api.app import HOST, create_app

GRACEFUL_SHUTDOWN_S = 5  # uvicorn: how long to wait for open connections after the first signal


class SafeServer(uvicorn.Server):
    """uvicorn.Server whose first exit signal starts the app's run shutdown at once."""

    def __init__(self, server_config: uvicorn.Config, app: FastAPI) -> None:
        super().__init__(server_config)
        self.backlog_app = app
        self.stopper: threading.Thread | None = None

    def handle_exit(self, sig: int, frame: FrameType | None) -> None:
        if self.stopper is None:
            self.backlog_app.state.shutting_down = True  # event streams end; no new run can start
            self.stopper = threading.Thread(target=self.backlog_app.state.runs.shutdown, name="run-shutdown")
            self.stopper.start()  # non-daemon: survives a force quit until the ledger is consistent
        super().handle_exit(sig, frame)


def serve(settings: config.Settings, port: int) -> None:
    """Run the API on 127.0.0.1:`port` until Ctrl+C (TRD §3)."""
    app = create_app(settings)
    server_config = uvicorn.Config(app, host=HOST, port=port, timeout_graceful_shutdown=GRACEFUL_SHUTDOWN_S)
    SafeServer(server_config, app).run()
