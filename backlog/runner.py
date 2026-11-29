"""The run: an async pool of agents over a run's sheets, with pause/resume, budget stop, events (Phase 2 U4).

03 §1 run lifecycle, spec U4, plan rev 2 (Q10, Q13, Q14, Q18, B2, B3):
- one `ember.session` per run (the ledger lock allows one spending process), `concurrency` sheets at a time;
- sheet status queued → running → done | error; error sheets get one more try at the end (status retrying);
  a resumed run redoes running/retrying/error sheets again (03 §1), so a resume is another chance for them;
- any exception in a sheet (a step or store error, a run-level ConfigError) starts no more sheets and the
  run ends `failed`: a bug must never keep billing the rest of a 3,433-sheet run;
- `finish_sheet`: agent result → normalise → register compare → store, then `sheet_done` (steps plug in from
  U5/U6; until then the result is stored as Ember gave it);
- pause: no new sheets start, running ones finish; first Ctrl+C pauses, a second cancels in-flight calls
  (each recorded as a billed hang by ember.py); the lock is released either way;
- BudgetStop → `paused_budget` (final); a run-level error (ConfigError) → `failed`;
- a progress line every 50 sheets; the sanity stop pauses after the first 200 sheets if errors > 5% or
  $/sheet > $0.0015.
Store writes are synchronous on the event-loop thread (one connection, never awaited concurrently).
"""

import asyncio
import json
import logging
import signal
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import FrameType
from typing import Any

from backlog import agent, corpus, ember, flag_filters, intake, normalise, pages, register
from backlog.errors import BudgetStop, ConfigError
from backlog.events import Bus, Clock, Notices, SheetRow
from backlog.models import ApiCallRow, CodeFlag, FieldRow, RunStatus, SheetRef, SheetResult, ToolCall
from backlog.store import Store, derived_sheet_columns

log = logging.getLogger(__name__)

PROGRESS_EVERY = 50  # plan B2: one progress line per 50 finished sheets
SANITY_AFTER = 200  # plan B3: check once, after the first 200 sheets of a run
SANITY_MAX_ERROR_RATE = 0.05  # plan B3
SIGINT_DEBOUNCE_S = 1.5  # Windows delivers one Ctrl+C to uv and to Python: one press, two signals
SANITY_MAX_USD_PER_SHEET = 0.0020  # Bhargavi, Nov 29: agent-v4.1 re-trial $0.00139/sheet (plan B3: $0.0015)
RUNNABLE = ("queued", "running", "retrying", "error")  # 03 §1: what a (resumed) run still has to do
BALDOR = "Baldor"  # vendor of manifest (corpus) sheets; folder sheets: "" (plan Q18)


@dataclass
class Finished:
    """One sheet on its way to the store; `finish_sheet` steps fill fields, code flags and sheet columns."""

    sheet_id: int
    ref: SheetRef
    result: SheetResult
    fields: list[FieldRow] | None = None
    code_flags: list[CodeFlag] = field(default_factory=list)
    sheet_extra: dict[str, Any] = field(default_factory=dict)
    ember_flags: list[dict[str, Any]] | None = (
        None  # Ember's flags after the flag filters (None: as returned)
    )
    _pages: list[str] | None = None

    @property
    def page_texts(self) -> list[str]:
        """The page texts Ember saw (layout packet), read once per sheet."""
        if self._pages is None:
            with pages.PDFIUM_LOCK:  # pdfium isn't thread-safe: the API runs a run beside its page routes
                self._pages = intake.page_texts(intake.packet_text(self.ref.pdf))
        return self._pages


Step = Callable[[Finished], Finished]


def normalise_step(item: Finished) -> Finished:
    """Plan Q13 / U5: done sheets get normalised fields, the motor-type flag and derived sheet columns."""
    final = item.result.final
    if item.result.status != "done" or final is None:
        return item
    n = normalise.normalise_sheet(
        final,
        fallback=item.ref.motor_type_fallback,
        catalog_file=item.ref.catalog,
        page_texts=item.page_texts,
    )
    item.fields = n.fields
    item.code_flags = [*item.code_flags, *n.code_flags]
    item.sheet_extra = {**item.sheet_extra, **n.sheet_extra}
    return item


def filter_step(item: Finished) -> Finished:
    """Bhargavi, Nov 29: the code-only flag filters (flag_filters.py) on a normalised done sheet.

    Downgraded Ember flags stay as info with their filter cause; a DC motor's "0"/"00" poles field is blanked.
    """
    final = item.result.final
    if item.result.status != "done" or final is None or item.fields is None:
        return item
    flags, blank = flag_filters.apply(final, item.sheet_extra.get("motor_type") or "unknown")
    item.ember_flags = flags
    if blank:
        item.fields = [
            FieldRow(**{**f, "value_raw": "", "value_norm": ""}) if f["field"] in blank else f
            for f in item.fields
        ]
    return item


def register_step(store: Store) -> Step:
    """Plan Q13 / U6: compare a done sheet with the register rows of its extracted catalog (TRD §2.5).

    Only rows already in the store are seen: the dev keys, and the sealed keys only after the lock (03 §4).
    """

    def step(item: Finished) -> Finished:
        if item.result.status != "done" or item.fields is None:
            return item
        catalog = item.sheet_extra.get("catalog_extracted") or register.register_catalog(item.ref.catalog)
        rows = store.register_rows(catalog)
        if rows:
            item.fields = register.with_register_values(item.fields, rows)
            item.code_flags = [*item.code_flags, *register.compare(item.fields, rows, item.page_texts)]
        return item

    return step


def keep_reviewed_step(store: Store) -> Step:
    """Re-derivation only: fields with a resolved flag keep their reviewed row and derived columns."""

    def step(item: Finished) -> Finished:
        if item.fields is None:
            return item
        reviewed = {
            r[0]
            for r in store.conn.execute(
                "SELECT field FROM flags WHERE sheet_id = ? AND status NOT IN ('open', 'info')",
                (item.sheet_id,),
            )
        }
        if not reviewed:
            return item
        stored = {f["field"]: f for f in store.field_rows(item.sheet_id)}
        item.fields = [stored.get(f["field"], f) if f["field"] in reviewed else f for f in item.fields]
        extra = dict(item.sheet_extra)
        for name in reviewed & stored.keys():
            extra.update(derived_sheet_columns(name, stored[name]["value_raw"]))
        item.sheet_extra = extra
        return item

    return step


def default_steps(store: Store) -> tuple[Step, ...]:
    """The finish_sheet pipeline of a run: normalise, then register compare (plan Q13)."""
    return (normalise_step, filter_step, register_step(store))


@dataclass(frozen=True)
class RunSummary:
    """What a run ended with (07 §2.1 runner.run)."""

    run_id: str
    status: str
    by_status: dict[str, int]
    spent_usd: float
    per_sheet_usd: float
    cached_share: float
    paused_reason: str | None


class Runner:
    """One run of `run_id` over its stored sheets. Build it, then `await runner.run(...)`."""

    def __init__(
        self,
        store: Store,
        run_id: str,
        *,
        concurrency: int,
        bus: Bus | None = None,
        steps: Sequence[Step] | None = None,
        clock: Clock = time.monotonic,
        commit: str = "",
    ) -> None:
        self.commit = commit  # stored per sheet as ember_commit (runs.commits)
        self.store = store
        self.run_id = run_id
        self.concurrency = concurrency
        self.bus = bus or Bus(None, clock=clock)
        self.notices = Notices(self.bus.publish, clock=clock)  # 03 §7 banners (Phase 3 plan D12)
        self.steps = list(default_steps(store) if steps is None else steps)
        self.clock = clock
        self.paused_reason: str | None = None
        self._budget_stopped = False
        self._crash: Exception | None = None  # run-level error or a bug: the run ends `failed`
        self._tasks: list[asyncio.Task[None]] = []
        self._finished = 0
        self._started = clock()
        self._finished_before = 0
        self._sanity_checked = False
        self._first_sigint: float | None = None

    # --- control --------------------------------------------------------------------------------------------
    def pause(self, reason: str) -> None:
        """Start no more sheets; sheets already running finish (03 §1 Pause)."""
        if self.paused_reason is None:
            self.paused_reason = reason
            log.warning("pausing run %s: %s", self.run_id, reason, extra={"event": "pause"})

    def on_sigint(self, *_: object) -> None:
        """Plan Q10: first Ctrl+C pauses gracefully; a second, deliberate one cancels the running sheets.

        On Windows one key press can arrive twice (the console signals both `uv` and the Python child), so a
        second SIGINT within SIGINT_DEBOUNCE_S of the first is the same press (R1 re-trial, Nov 29: 15
        in-flight sheets were cancelled after a single Ctrl+C).
        """
        now = self.clock()
        if self._first_sigint is None:
            self._first_sigint = now
            self.pause(f"Ctrl+C (press again after {SIGINT_DEBOUNCE_S:.0f} s to stop the running sheets)")
            return
        if now - self._first_sigint < SIGINT_DEBOUNCE_S:
            return  # the same key press, delivered twice
        self.cancel_running("second Ctrl+C")

    def cancel_running(self, why: str = "API shutdown") -> None:
        """Cancel the running sheets; each in-flight call is recorded as a billed hang (ember.py)."""
        log.warning(
            "%s: cancelling %d running sheets (each in-flight call is billed as a hang)",
            why,
            sum(not t.done() for t in self._tasks),
            extra={"event": "cancel"},
        )
        self.pause(why)
        for task in self._tasks:
            task.cancel()

    # --- the run --------------------------------------------------------------------------------------------
    async def run(self, refs: dict[int, SheetRef]) -> RunSummary:
        """Run every runnable sheet in `refs` (sheet id → ref), retry errors once, return the summary."""
        run = self.store.run(self.run_id)
        if run is None:
            raise ConfigError(f"run {self.run_id} does not exist")
        if run["status"] == "paused_budget":
            raise BudgetStop(f"run {self.run_id} stopped at the budget limit; it can't be resumed (03 §1)")
        todo = [(sid, ref) for sid, ref in sorted(refs.items()) if self._status(sid) in RUNNABLE]
        self._finished_before = sum(1 for sid in refs if self._status(sid) == "done")  # errors are redone
        holding_lock = False
        try:
            async with ember.session(
                run_id=self.run_id, on_api_call=self._on_api_call, on_call_stats=self.notices.on_call
            ):
                holding_lock = True  # only now is this process the run (a second `--resume` fails above)
                self._set_status("running")
                await self._pool(todo, retry=False)
                if not self._stopping():
                    again = [(sid, ref) for sid, ref in todo if self._status(sid) == "error"]
                    await self._pool(again, retry=True)
        except BaseException:  # a bug, a store error, Ctrl+C escaping: never leave the run "running"
            if holding_lock:
                self._set_status("failed")
            raise
        if self._crash is not None:
            self._set_status("failed")
            raise self._crash
        status: RunStatus = (
            "paused_budget" if self._budget_stopped else "paused" if self.paused_reason else "done"
        )
        self._set_status(status)
        return self.summary()

    async def _pool(self, todo: list[tuple[int, SheetRef]], *, retry: bool) -> None:
        semaphore = asyncio.Semaphore(self.concurrency)

        async def one(sheet_id: int, ref: SheetRef) -> None:
            async with semaphore:
                if self._stopping():
                    return
                try:
                    await self._sheet(sheet_id, ref, retry=retry)
                except Exception as exc:  # a store or step error: start no more sheets (each would be billed)
                    log.exception(
                        "run %s stopped by sheet %d", self.run_id, sheet_id, extra={"event": "crash"}
                    )
                    if self._crash is None:
                        self._crash = exc
                    self.pause(f"stopped by an error on sheet {sheet_id}: {type(exc).__name__}: {exc}")

        self._tasks = [asyncio.create_task(one(sid, ref)) for sid, ref in todo]
        results = await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []
        for r in results:
            if isinstance(r, asyncio.CancelledError):
                continue  # second Ctrl+C: the sheet stays "running" and is redone on resume
            if isinstance(r, BaseException):
                raise r

    async def _sheet(self, sheet_id: int, ref: SheetRef, *, retry: bool) -> None:
        self.store.set_sheet_status(sheet_id, "retrying" if retry else "running")
        try:
            result = await agent.run_sheet(
                ref.pdf,
                run_id=self.run_id,
                sheet_id=str(sheet_id),
                motor_type_fallback=ref.motor_type_fallback,
                on_tool_call=self._tool_hook(sheet_id, ref),
            )
        except BudgetStop:
            self._budget_stopped = True
            self.store.set_sheet_status(sheet_id, "queued")  # not run: picked up if ever resumed
            self.pause("budget stop")
            return
        except ConfigError as exc:
            self._crash = exc
            self.pause(f"run-level error: {exc}")
            return
        self.finish_sheet(Finished(sheet_id=sheet_id, ref=ref, result=result))

    def finish_sheet(self, item: Finished) -> Finished:
        """Plan Q13: agent → normalise → register compare → store, then `sheet_done` and `cost` events."""
        for step in self.steps:
            item = step(item)
        if self.commit:
            item.sheet_extra = {**item.sheet_extra, "ember_commit": self.commit}
        self.store.write_result(
            item.sheet_id,
            item.result,
            fields=item.fields,
            code_flags=item.code_flags,
            sheet_extra=item.sheet_extra,
            ember_flags=item.ember_flags,
        )
        self._finished += 1
        self.bus.publish({"type": "sheet_done", "row": self.sheet_row(item.sheet_id)})
        summary = self.store.run_summary(self.run_id)
        self.bus.publish(
            {
                "type": "cost",
                "spent": summary["spent_usd"],
                "per_sheet": summary["per_sheet_usd"],
                "cached_pct": summary["cached_share"],
            }
        )
        self._progress()
        self._sanity()
        return item

    # --- events, progress, sanity ---------------------------------------------------------------------------
    def _tool_hook(self, sheet_id: int, ref: SheetRef) -> Callable[[ToolCall], None]:
        def hook(call: ToolCall) -> None:
            self.bus.publish(
                {
                    "type": "tool_call",
                    "sheet_id": sheet_id,
                    "catalog": ref.catalog,
                    "turn": call["turn"],
                    "tool": call["tool"],
                    "note": call["note"],
                }
            )

        return hook

    def _on_api_call(self, row: ApiCallRow) -> None:
        """05 §3: one api_calls row per ledger line; a failure stops the run (the call was billed)."""
        sheet = row["sheet_id"]
        try:
            self.store.add_api_call(row, sheet_id=int(sheet) if sheet is not None else None)
        except Exception as exc:
            raise ConfigError(
                f"could not record a billed call ({exc}); add this row by hand: {json.dumps(row)}"
            ) from exc

    def sheet_row(self, sheet_id: int) -> SheetRow:
        """The live-feed row for one sheet (plan Q11)."""
        s = self.store.conn.execute("SELECT * FROM sheets WHERE id = ?", (sheet_id,)).fetchone()
        queued = self.store.conn.execute(
            "SELECT COUNT(*) FROM flags WHERE sheet_id = ? AND status = 'open'", (sheet_id,)
        ).fetchone()[0]
        return SheetRow(
            id=sheet_id,
            catalog=s["catalog_file"],
            status=s["status"],
            motor_type=s["motor_type"],
            n_flags_queued=int(queued),
            n_tool_calls=int(s["n_tool_calls"] or 0),
            cost_usd=float(s["cost_usd"] or 0.0),
            seconds=float(s["seconds"] or 0.0),
            error=s["error"],
        )

    def _progress(self) -> None:
        if self._finished % PROGRESS_EVERY:
            return
        s = self.store.run_summary(self.run_id)
        total = sum(n for status, n in s["by_status"].items() if status != "unsupported")
        done = s["by_status"].get("done", 0) + s["by_status"].get("error", 0)
        rate = self._finished / max(self.clock() - self._started, 1e-9)
        eta = (total - done) / rate if rate else 0.0
        log.info(
            "progress %d/%d done, %d errors, $%.4f spent, $%.5f/sheet, %.0f%% cached, ETA %.0f s",
            done,
            total,
            s["by_status"].get("error", 0),
            s["spent_usd"],
            s["per_sheet_usd"],
            100 * s["cached_share"],
            eta,
            extra={"event": "progress"},
        )

    def _sanity(self) -> None:
        """Plan B3: once the run's first 200 sheets are done, pause on too many errors or a high cost."""
        if self._sanity_checked or self._finished_before >= SANITY_AFTER:
            return
        finished = self.store.conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(status = 'error'), 0), COALESCE(SUM(cost_usd), 0) FROM sheets"
            " WHERE run_id = ? AND status IN ('done', 'error')",
            (self.run_id,),
        ).fetchone()
        if finished[0] < SANITY_AFTER:
            return
        self._sanity_checked = True  # measured over the run's finished sheets, resumed sessions included
        error_rate = finished[1] / finished[0]
        per_sheet = finished[2] / finished[0]
        if error_rate > SANITY_MAX_ERROR_RATE or per_sheet > SANITY_MAX_USD_PER_SHEET:
            self.pause(
                f"sanity stop after {SANITY_AFTER} sheets: {error_rate:.1%} errors "
                f"(max {SANITY_MAX_ERROR_RATE:.0%}), ${per_sheet:.5f}/sheet "
                f"(max ${SANITY_MAX_USD_PER_SHEET}); "
                "check, then resume with --resume"
            )

    # --- helpers --------------------------------------------------------------------------------------------
    def _stopping(self) -> bool:
        return self.paused_reason is not None or self._budget_stopped or self._crash is not None

    def _status(self, sheet_id: int) -> str:
        row = self.store.conn.execute("SELECT status FROM sheets WHERE id = ?", (sheet_id,)).fetchone()
        return str(row["status"]) if row else ""

    def _set_status(self, status: RunStatus) -> None:
        self.store.set_run_status(self.run_id, status)
        self.bus.publish({"type": "status", "status": status})

    def summary(self) -> RunSummary:
        s = self.store.run_summary(self.run_id)
        run = self.store.run(self.run_id) or {}
        return RunSummary(
            run_id=self.run_id,
            status=str(run.get("status")),
            by_status=s["by_status"],
            spent_usd=s["spent_usd"],
            per_sheet_usd=s["per_sheet_usd"],
            cached_share=s["cached_share"],
            paused_reason=self.paused_reason,
        )


@dataclass(frozen=True)
class Prepared:
    """A run's sheets after intake (03 §1): store id → ref, plus what was skipped."""

    sheets: dict[int, SheetRef]
    duplicates: list[SheetRef]
    unsupported: list[SheetRef]


def prepare(store: Store, run_id: str, refs: Sequence[SheetRef], *, check_motor: bool) -> Prepared:
    """03 §1 intake: drop later copies (plan Q20), store one row per sheet (pages, text layer), and mark PDFs
    that fail the motor-word test `unsupported` (folder runs only: `check_motor`). Idempotent on resume.
    """
    kept, duplicates = corpus.split_duplicates(refs)
    sheets: dict[int, SheetRef] = {}
    unsupported: list[SheetRef] = []
    for ref, digest in kept:
        pdf = _safe_info(ref.pdf)
        motor = not check_motor or corpus.is_motor_datasheet(ref.pdf)
        sheet_id = store.upsert_sheet(
            run_id,
            sha256=digest,
            path=ref.pdf,
            catalog_file=ref.catalog,
            vendor=BALDOR if ref.motor_type_fallback else "",
            pages=pdf[0],
            has_text=pdf[1],
            status="queued" if motor else "unsupported",
        )
        if motor:
            sheets[sheet_id] = ref
        else:
            unsupported.append(ref)
    with store.tx() as c:
        c.execute("UPDATE runs SET n_found = ?, n_sheets = ? WHERE id = ?", (len(refs), len(kept), run_id))
    for ref in duplicates:
        log.info(
            "%s is a duplicate of an earlier PDF in this run; skipped", ref.pdf, extra={"event": "duplicate"}
        )
    return Prepared(sheets=sheets, duplicates=duplicates, unsupported=unsupported)


def _safe_info(pdf: Path) -> tuple[int | None, bool | None]:
    """Page count and text layer, or (None, None) for a PDF pypdf can't read (it becomes an error sheet)."""
    try:
        info = intake.info(pdf)
    except Exception as exc:
        log.warning("%s can't be read (%s); it will run and be recorded as an error", pdf.name, exc)
        return None, None
    return info.pages, info.has_text


async def run(
    run_id: str,
    sheets: dict[int, SheetRef],
    *,
    concurrency: int,
    store: Store,
    bus: Bus | None = None,
    steps: Sequence[Step] | None = None,
    commit: str = "",
) -> RunSummary:
    """07 §2.1 `runner.run`: run the stored sheets of `run_id` with Ctrl+C handled per plan Q10."""
    runner = Runner(store, run_id, concurrency=concurrency, bus=bus, steps=steps, commit=commit)
    with sigint_handler(runner.on_sigint):
        summary = await runner.run(sheets)
    store.record_commits(run_id)
    return summary


def rederive(
    store: Store,
    run_id: str,
    sheets: dict[int, SheetRef],
    *,
    commit: str,
    steps: Sequence[Step] | None = None,
) -> int:
    """Re-run the code-only steps (normalise, register compare; $0) on every done sheet of the run with this
    commit's code, from Ember's stored answers (Bhargavi, Nov 28: after a resume at a new commit).

    A field a reviewer resolved keeps its reviewed value, and the sheet columns derived from it
    (explosion_proof, catalog_extracted) follow the reviewed value, also for the register compare.
    Each sheet is one transaction; runs.commits records the commit only after the last sheet, so an
    interrupted re-derivation is simply done again by the next resume at that commit. Returns the count.
    """
    if steps is None:
        chosen: list[Step] = [normalise_step, filter_step, keep_reviewed_step(store), register_step(store)]
    else:
        chosen = list(steps)
    n = 0
    for s in store.sheets(run_id, status="done"):
        ref = sheets.get(s["id"])
        if ref is None or not s["final_json"]:
            continue
        result = SheetResult(
            status="done",
            final=json.loads(s["final_json"]),
            raw=None,
            tool_calls=[],
            usage={"input_tokens": 0, "cached_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0},
            cost_usd=0.0,
            seconds=0.0,
            turns=0,
        )
        item = Finished(sheet_id=s["id"], ref=ref, result=result)
        for step in chosen:
            item = step(item)
        if item.fields is not None:
            store.rederive(s["id"], item.fields, item.code_flags, item.sheet_extra, item.ember_flags)
            n += 1
    store.record_commits(run_id, rederived=commit)
    return n


class sigint_handler:  # lower-case: used like a function in `with sigint_handler(...)`
    """Route SIGINT to `fn` while a run is going; restored after (only in the main thread; Windows-safe)."""

    def __init__(self, fn: Callable[..., None]) -> None:
        self.fn = fn
        self.previous: Any = None

    def __enter__(self) -> "sigint_handler":
        if threading.current_thread() is threading.main_thread():
            loop = asyncio.get_running_loop()

            def handler(signum: int, frame: FrameType | None) -> None:
                loop.call_soon_threadsafe(self.fn)

            self.previous = signal.signal(signal.SIGINT, handler)
        return self

    def __exit__(self, *exc: object) -> None:
        if self.previous is not None:
            signal.signal(signal.SIGINT, self.previous)


def events_path(runs_dir: Path, run_id: str) -> Path:
    """DATA_DIR/runs/<run_id>/events.jsonl (spec U4; replay reads it in Phase 3)."""
    return runs_dir / run_id / "events.jsonl"
