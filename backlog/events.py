"""Run events (TRD §3 SSE shapes): types, an in-process bus, and the events.jsonl log (Phase 2 U4).

Every event is written to `DATA_DIR/runs/<run_id>/events.jsonl` with `t` = seconds since the run started;
a resumed run continues from the last `t` in the file, so `t` never goes back. Phase 3's replay plays this
file and the live API streams the bus. The clock is injectable so tests are exact (07 §3).
"""

import json
import logging
import time
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, TypedDict

from backlog.models import CallStats, RunStatus

log = logging.getLogger(__name__)
Clock = Callable[[], float]
T_DECIMALS = 3  # events.jsonl `t` resolution (ms)
SLOW_P95_S = 20.0  # 03 §7: banner when p95 call latency > 20 s
SLOW_WINDOW = 50  # the last 50 calls (Phase 3 plan D12)
SLOW_MIN_CALLS = 20  # fewer calls: one early hang would be the p95 (review U3)
BACKOFF_BANNER_S = 60.0  # 03 §7: 429/5xx back-off banner only if it lasts > 1 min


class SheetRow(TypedDict):
    """One row of the live sheet feed (plan Q11): what `sheet_done` carries and Phase 3's list shows."""

    id: int
    catalog: str
    status: str
    motor_type: str | None
    n_flags_queued: int
    n_tool_calls: int
    cost_usd: float
    seconds: float
    error: str | None


class ToolCallEvent(TypedDict):
    type: Literal["tool_call"]
    sheet_id: int
    catalog: str
    turn: int
    tool: str
    note: str


class SheetDoneEvent(TypedDict):
    type: Literal["sheet_done"]
    row: SheetRow


class CostEvent(TypedDict):
    type: Literal["cost"]
    spent: float
    per_sheet: float
    cached_pct: float


class StatusEvent(TypedDict):
    type: Literal["status"]
    status: RunStatus


NoticeKind = Literal["slow", "rate_limited", "retrying", "recovered"]


class NoticeEvent(TypedDict):
    """Phase 3 plan D12: what the Live run banners and the row's "retrying" state show (03 §7)."""

    type: Literal["notice"]
    kind: NoticeKind
    detail: str
    sheet_id: int | None


Event = ToolCallEvent | SheetDoneEvent | CostEvent | StatusEvent | NoticeEvent
Subscriber = Callable[[dict[str, Any]], None]


class Bus:
    """Publishes each event with its `t` to events.jsonl (if given) and to every subscriber, in order."""

    def __init__(self, log_path: Path | None = None, *, clock: Clock = time.monotonic) -> None:
        self._clock = clock
        self._start = clock()
        self._path = log_path
        self._subscribers: list[Subscriber] = []
        self._offset = 0.0
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            earlier = read_events(log_path)
            self._offset = float(earlier[-1]["t"]) if earlier else 0.0

    def subscribe(self, fn: Subscriber) -> None:
        self._subscribers.append(fn)

    def publish(self, event: Event) -> dict[str, Any]:
        """Stamp, append to events.jsonl, hand to subscribers; a failing subscriber is logged, not raised."""
        t = round(self._offset + self._clock() - self._start, T_DECIMALS)
        stamped: dict[str, Any] = {"t": t, **event}
        if self._path is not None:
            with self._path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(stamped) + "\n")
        for fn in self._subscribers:
            try:
                fn(stamped)
            except Exception:
                log.exception(
                    "event subscriber failed on %s", event["type"], extra={"event": "subscriber_error"}
                )
        return stamped


class Notices:
    """Turns ember's per-attempt CallStats into notice events (plan D12), kept in memory, no schema change.

    slow: p95 of the last SLOW_WINDOW call latencies > SLOW_P95_S (once, until it recovers);
    rate_limited: retries with no successful call in between for > BACKOFF_BANNER_S;
    retrying: a sheet's call is retried (hang or 429/5xx); recovered: a slow or rate_limited spell ended.
    """

    def __init__(self, publish: Callable[[Event], object], *, clock: Clock = time.monotonic) -> None:
        self._publish = publish
        self._clock = clock
        self._latencies: deque[float] = deque(maxlen=SLOW_WINDOW)
        self._backoff_since: float | None = None
        self.slow = False
        self.rate_limited = False

    def on_call(self, stats: CallStats) -> None:
        sheet = int(stats["sheet_id"]) if stats["sheet_id"] and stats["sheet_id"].isdigit() else None
        self._latencies.append(stats["latency_s"])
        if stats["outcome"] in ("retry", "hang"):
            why = f"retrying in {stats['wait_s']:.0f} s" if stats["outcome"] == "retry" else "the call hung"
            self._notice("retrying", why, sheet)
        if stats["outcome"] == "retry":
            now = self._clock()
            self._backoff_since = now if self._backoff_since is None else self._backoff_since
            waited = (
                now + stats["wait_s"] - self._backoff_since
            )  # this wait included: the spell lasts that long
            if not self.rate_limited and waited > BACKOFF_BANNER_S:
                self.rate_limited = True
                self._notice("rate_limited", f"Ember has asked us to wait for {waited:.0f} s")
        elif stats["outcome"] == "ok":
            self._backoff_since = None
            if self.rate_limited:
                self.rate_limited = False
                self._notice("recovered", "rate_limited")
        p95 = self.p95()
        if p95 is not None and p95 > SLOW_P95_S and not self.slow:
            self.slow = True
            self._notice("slow", f"p95 call time {p95:.0f} s over the last {len(self._latencies)} calls")
        elif self.slow and p95 is not None and p95 <= SLOW_P95_S:
            self.slow = False
            self._notice("recovered", "slow")

    def p95(self) -> float | None:
        if len(self._latencies) < SLOW_MIN_CALLS:
            return None
        ordered = sorted(self._latencies)
        return ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))]

    def _notice(self, kind: NoticeKind, detail: str, sheet_id: int | None = None) -> None:
        self._publish(NoticeEvent(type="notice", kind=kind, detail=detail, sheet_id=sheet_id))


def read_events(path: Path) -> list[dict[str, Any]]:
    """All events of a run, in file order (replay, tests)."""
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
