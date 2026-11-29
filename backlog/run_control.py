"""Starting, pausing and resuming runs from the API process (Phase 3 U5; spec §2, TRD §3). L4.

- `estimate`: the Start screen's "Before you start" numbers, with the same formulas as `backlog run`'s
  estimate, plus the text-layer counts from a cached scan (DATA_DIR/cache/scan.json, one entry per PDF keyed
  by path, size and mtime; the first scan of 3,433 PDFs is slow, later ones read the cache; plan D18).
- `resume_refs`: the checks and sheet list `backlog run --resume` uses (shared, so both refuse the same).
- `RunManager`: a run started from the screens runs in this process on its own thread and event loop, as
  `backlog run` does in its own process. One spending process at a time: a slot is reserved atomically,
  and the ledger lock (ember.py) still guards money across processes. A run whose session never started
  (e.g. a CLI run took the ledger lock first) is marked failed, never left "running". On shutdown the API
  pauses its runs, then cancels what is still in flight (each call billed as a hang, like the CLI's second
  Ctrl+C) so the ledger has every line and the lock is released.
"""

import asyncio
import contextlib
import json
import logging
import os
import tempfile
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backlog import config, corpus, ember, intake, register, runner
from backlog.errors import BudgetStop, ConfigError
from backlog.events import Bus
from backlog.logging_setup import JsonLinesFormatter, RedactFilter, RunContextFilter
from backlog.models import Selection, SheetRef
from backlog.store import Store, open_store

log = logging.getLogger(__name__)
SCAN_CACHE = "scan.json"
PAUSE_GRACE_S = 120.0  # shutdown: running sheets may finish (a sheet is ~4 s; a hung call times out at 90 s)
CANCEL_GRACE_S = 30.0  # then in-flight calls are cancelled and recorded as hangs
Setup = Callable[[Store], dict[int, SheetRef]]  # stores the run's sheets, returns them


class RunConflict(ConfigError):
    """The run can't start or change now (another spending process, already running, not running here)."""


# --- estimate -----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Estimate:
    """`backlog run`'s numbers before y/N (03 §1), plus the text-layer counts the Start screen shows."""

    found: int
    ac_list: int
    dc_or_unclear: int
    in_no_manifest: int
    duplicates: int
    unsupported: int
    missing: int
    register_matched: int
    with_text: int
    without_text: int
    n_sheets: int
    est_usd: float
    left_usd: float

    @property
    def over_budget(self) -> bool:
        return self.est_usd > self.left_usd


def estimate(settings: config.Settings, selection: Selection) -> Estimate:
    """The CLI's formulas (commands.start) on a cached scan; no API call ($0)."""
    scan = _scan(settings, selection.refs)
    present = [r for r in selection.refs if str(r.pdf) in scan]  # a PDF gone since it was listed: missing
    seen: set[str] = set()
    kept: list[SheetRef] = []
    for ref in present:
        sha = str(scan[str(ref.pdf)]["sha256"])
        if sha not in seen:
            seen.add(sha)
            kept.append(ref)
    unsupported = [r for r in kept if not corpus.is_motor_datasheet(r.pdf)] if selection.check_motor else []
    n_sheets = len(kept) - len(unsupported)
    store = open_store(settings)
    try:
        matched = sum(1 for r in kept if store.register_rows(register.register_catalog(r.catalog)))
    finally:
        store.close()
    with_text = sum(1 for r in kept if scan[str(r.pdf)]["has_text"])
    return Estimate(
        found=len(selection.refs),
        ac_list=sum(r.motor_type_fallback == "AC" for r in kept),
        dc_or_unclear=sum(r.on_dc_list for r in kept),
        in_no_manifest=sum(r.motor_type_fallback is None for r in kept),
        duplicates=len(present) - len(kept),
        unsupported=len(unsupported),
        missing=len(selection.missing) + len(selection.refs) - len(present),
        register_matched=matched,
        with_text=with_text,
        without_text=len(kept) - with_text,
        n_sheets=n_sheets,
        est_usd=n_sheets * config.EST_USD_PER_SHEET * config.ESTIMATE_MARGIN,
        left_usd=config.BUDGET_STOP_USD - ember.Ledger(settings.ledger_path).spent,
    )


def _scan(settings: config.Settings, refs: Sequence[SheetRef]) -> dict[str, dict[str, Any]]:
    """sha256 + text layer per PDF, from DATA_DIR/cache/scan.json when the file is unchanged (plan D18).

    A PDF pypdf can't read still gets its hash (has_text False), as `runner.prepare` treats it; a PDF that
    has gone is left out. The cache is only a speed-up: unreadable or unwritable, it is rebuilt or skipped.
    """
    path = settings.data_dir / "cache" / SCAN_CACHE
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        cache: dict[str, dict[str, Any]] = loaded if isinstance(loaded, dict) else {}
    except (OSError, ValueError):
        cache = {}
    changed = False
    out: dict[str, dict[str, Any]] = {}
    for ref in refs:
        try:
            stat = ref.pdf.stat()
        except OSError:
            continue
        key, stamp = str(ref.pdf), [stat.st_size, stat.st_mtime_ns]
        entry = cache.get(key)
        if not isinstance(entry, dict) or entry.get("stamp") != stamp:
            entry = _scan_one(ref.pdf, stamp)
            if entry is None:
                continue
            cache[key] = entry
            changed = True
        out[key] = entry
    if changed:
        with contextlib.suppress(OSError):  # a cache we can't write is only slower next time
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".scan-", suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(cache, fh)
            Path(tmp).replace(path)
    return out


def _scan_one(pdf: Path, stamp: list[int]) -> dict[str, Any] | None:
    try:
        info = intake.info(pdf)
        return {"stamp": stamp, "sha256": info.sha256, "has_text": info.has_text, "pages": info.pages}
    except OSError:
        return None
    except Exception:  # pypdf can't read it: hashed anyway, no text layer (as runner.prepare does)
        log.warning("can't read %s for the estimate", pdf.name, extra={"event": "estimate_scan"})
        try:
            return {"stamp": stamp, "sha256": intake.sha256(pdf), "has_text": False, "pages": 0}
        except OSError:
            return None


# --- resume -------------------------------------------------------------------------------------------------
def resume_refs(settings: config.Settings, store: Store, run_id: str) -> dict[int, SheetRef]:
    """The stored sheets `run --resume` would run again, after the same refusals (03 §1)."""
    run = store.run(run_id)
    if run is None:
        raise ConfigError(f"no run {run_id} in the store")
    if run["status"] == "paused_budget":
        raise BudgetStop(f"run {run_id} stopped at the budget limit; it can't be resumed (03 §1)")
    if run["prompt_version"] != config.PROMPT_VERSION:  # one run, one prompt (agent-v4.1 review)
        raise ConfigError(
            f"{run_id} was made with {run['prompt_version']}; this code is {config.PROMPT_VERSION}: "
            "start a new run"
        )
    if intake_unfinished(store, run):
        raise ConfigError(
            f"intake of {run_id} did not finish (stopped while storing its sheets, no API call made): "
            "run the original `backlog run ...` command again"
        )
    manifests = intake.load_manifests(settings.require("corpus_manifest"), settings.require("dc_manifest"))
    return {
        s["id"]: SheetRef(
            s["catalog_file"], Path(s["path"]), intake.manifest_motor_type(s["catalog_file"], manifests)
        )
        for s in store.sheets(run_id)
        if s["status"] != "unsupported"
    }


def intake_unfinished(store: Store, run: dict[str, Any]) -> bool:
    """A run row whose sheets were never all stored (prepare sets n_found last) and that spent nothing."""
    calls = store.conn.execute("SELECT COUNT(*) FROM api_calls WHERE run_id = ?", (run["id"],)).fetchone()[0]
    return bool(run["n_found"] == 0 and calls == 0)


# --- in-process runs ----------------------------------------------------------------------------------------
@dataclass
class _Active:
    """A reserved or running run of this manager."""

    thread: threading.Thread | None = None
    loop: asyncio.AbstractEventLoop | None = None
    worker: runner.Runner | None = None
    pause_requested: bool = False
    ended: threading.Event = field(default_factory=threading.Event)


class RunManager:
    """Runs started from the screens (one at a time: one spending process, CLAUDE.md §2.3)."""

    def __init__(self, settings: config.Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._active: dict[str, _Active] = {}
        self._closed = False  # set by shutdown(): no new run after that (review U5)

    def running(self) -> list[str]:
        """Runs reserved or running here."""
        with self._lock:
            return [r for r, a in self._active.items() if not a.ended.is_set()]

    def check_can_spend(self) -> None:
        """Refuse when a run is active here or another process holds the ledger lock (a quick pre-check;
        `_reserve` repeats the first part atomically and the ledger lock guards the rest)."""
        if self.running():
            raise RunConflict(f"run {self.running()[0]} is running; pause it or wait for it to finish")
        lock = self.settings.ledger_path.with_suffix(".lock")
        if lock.exists():
            try:
                holder = lock.read_text(encoding="utf-8").strip() or "unknown"
            except OSError:
                holder = "unknown"
            raise RunConflict(
                f"another backlog session is spending (lock {lock}, pid {holder}); "
                "if none is running, delete the lock"
            )

    def check_new(self, run_id: str) -> None:
        """Refuse a run id that already exists (a resume, not a new run), unless its intake never finished."""
        if not self.settings.store_path.is_file():
            return
        store = open_store(self.settings)
        try:
            existing = store.run(run_id)
            if existing is not None and not intake_unfinished(store, existing):
                raise RunConflict(f"run {run_id} already exists: resume it instead")
        finally:
            store.close()

    def start_new(
        self, selection: Selection, *, run_id: str, commit: str, concurrency: int, est_usd: float
    ) -> None:
        """Create the run row, store its sheets and run them, on this manager's thread."""
        self.check_can_spend()
        self.check_new(run_id)
        active = self._reserve(run_id)

        def setup(store: Store) -> dict[int, SheetRef]:
            store.create_run(run_id, corpus=selection.corpus, prompt_version=config.PROMPT_VERSION,
                             effort=config.EFFORT, commit=commit, est_usd=est_usd)  # fmt: skip
            return runner.prepare(store, run_id, selection.refs, check_motor=selection.check_motor).sheets

        self._spawn(run_id, active, setup, commit=commit, concurrency=concurrency, rederive_from=None,
                    created_here=True)  # fmt: skip

    def resume(self, run_id: str, *, commit: str, concurrency: int) -> None:
        """`run --resume` from the screens: same refusals, then the remaining sheets on this thread."""
        self.check_can_spend()
        store = open_store(self.settings)
        try:
            resume_refs(self.settings, store, run_id)  # refuse now, in the request, not later in the thread
            run = store.run(run_id) or {}
        finally:
            store.close()
        commits = json.loads(run.get("commits") or "{}")
        last = commits.get("rederived", {}).get("commit") or run.get("commit_hash")
        active = self._reserve(run_id)

        def setup(store: Store) -> dict[int, SheetRef]:
            return resume_refs(self.settings, store, run_id)

        self._spawn(run_id, active, setup, commit=commit, concurrency=concurrency, rederive_from=last,
                    created_here=False)  # fmt: skip

    def pause(self, run_id: str) -> None:
        """Start no more sheets; running ones finish (03 §1). Only for a run started here; a run still
        storing its sheets pauses as soon as it starts."""
        with self._lock:
            active = self._active.get(run_id)
            if active is None or active.ended.is_set():
                raise RunConflict(
                    f"run {run_id} isn't running in this API process (pause a CLI run with Ctrl+C)"
                )
            active.pause_requested = True
            loop, worker = active.loop, active.worker
        if loop is not None and worker is not None:
            with contextlib.suppress(RuntimeError):  # the loop just closed: the run is ending anyway
                loop.call_soon_threadsafe(worker.pause, "paused from the screen")

    def join(self, run_id: str, timeout: float | None = None) -> None:
        """Wait for a run started here to end (tests, shutdown)."""
        with self._lock:
            active = self._active.get(run_id)
        if active is not None:
            active.ended.wait(timeout)

    def shutdown(self, pause_grace_s: float = PAUSE_GRACE_S, cancel_grace_s: float = CANCEL_GRACE_S) -> None:
        """API shutdown: pause every run, let running sheets finish, then cancel what is still in flight
        (each in-flight call recorded as a billed hang, as the CLI's second Ctrl+C does). No new run starts
        after this begins."""
        with self._lock:
            self._closed = True
        if self.running():
            log.warning(
                "finishing runs before the API stops; don't press Ctrl+C again", extra={"event": "shutdown"}
            )
        for run_id in self.running():
            with contextlib.suppress(RunConflict):
                self.pause(run_id)
        for run_id in self.running():
            self.join(run_id, pause_grace_s)
        for run_id in self.running():
            with self._lock:
                active = self._active.get(run_id)
            if active and active.loop and active.worker:
                with contextlib.suppress(RuntimeError):
                    active.loop.call_soon_threadsafe(active.worker.cancel_running)
            self.join(run_id, cancel_grace_s)

    def _reserve(self, run_id: str) -> _Active:
        """Take the one run slot atomically (a double-click can't start two runs)."""
        with self._lock:
            if self._closed:
                raise RunConflict("the API is shutting down: no new run")
            busy = [r for r, a in self._active.items() if not a.ended.is_set()]
            if busy:
                raise RunConflict(f"run {busy[0]} is running; pause it or wait for it to finish")
            active = _Active()
            self._active[run_id] = active
            return active

    def _spawn(
        self,
        run_id: str,
        active: _Active,
        setup: Setup,
        *,
        commit: str,
        concurrency: int,
        rederive_from: str | None,
        created_here: bool,
    ) -> None:
        """Run `setup` then the Runner on a new thread. Only a run this call created is marked failed when
        it never gets going: a resumed run may be another process's (a CLI `--resume` that won the lock)."""

        def work() -> None:
            loop = asyncio.new_event_loop()
            handler = _run_log_handler(self.settings.logs_dir, run_id)
            logging.getLogger("backlog").addHandler(handler)
            store = open_store(self.settings)
            bus = Bus(runner.events_path(self.settings.runs_dir, run_id))
            finished = False
            try:
                sheets = setup(store)
                worker = runner.Runner(store, run_id, concurrency=concurrency, bus=bus, commit=commit)
                with self._lock:
                    active.loop, active.worker = loop, worker
                    if active.pause_requested:
                        worker.pause("paused from the screen")
                loop.run_until_complete(worker.run(sheets))
                finished = True
                store.record_commits(run_id)
                if rederive_from is not None and commit and commit != rederive_from:
                    runner.rederive(store, run_id, sheets, commit=commit)
            except Exception as exc:
                log.exception("run %s stopped with an error", run_id, extra={"event": "api_run_error"})
                if not finished and created_here:
                    _mark_failed(store, bus, run_id, exc)
            finally:
                active.ended.set()
                store.close()
                loop.close()
                logging.getLogger("backlog").removeHandler(handler)
                handler.close()

        thread = threading.Thread(target=work, name=f"run-{run_id}", daemon=True)
        with self._lock:
            active.thread = thread
        thread.start()


def _mark_failed(store: Store, bus: Bus, run_id: str, exc: Exception) -> None:
    """A run that never got going (e.g. a CLI run took the ledger lock first) must not stay "running"."""
    try:
        run = store.run(run_id)
        if run is not None and run["status"] == "running":
            store.set_run_status(run_id, "failed")
            bus.publish({"type": "status", "status": "failed"})
    except Exception:
        log.exception("could not mark run %s failed after: %s", run_id, exc, extra={"event": "api_run_error"})


def _run_log_handler(log_dir: Path, run_id: str) -> logging.Handler:
    """DATA_DIR/logs/<run_id>.jsonl (07 §5) for this run's thread only (the API's own logs stay apart)."""
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_dir / f"{run_id}.jsonl", encoding="utf-8")
    handler.setFormatter(JsonLinesFormatter())
    thread = threading.get_ident()
    handler.addFilter(lambda record: record.thread == thread)
    handler.addFilter(RunContextFilter(run_id))
    handler.addFilter(RedactFilter())
    return handler
