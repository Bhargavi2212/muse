"""Run events (TRD §3 SSE shapes): types, an in-process bus, and the events.jsonl log (Phase 2 U4).

Every event is written to `DATA_DIR/runs/<run_id>/events.jsonl` with `t` = seconds since the run started;
a resumed run continues from the last `t` in the file, so `t` never goes back. Phase 3's replay plays this
file and the live API streams the bus. The clock is injectable so tests are exact (07 §3).
"""

import json
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal, TypedDict

from backlog.models import RunStatus

log = logging.getLogger(__name__)
Clock = Callable[[], float]
T_DECIMALS = 3  # events.jsonl `t` resolution (ms)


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


Event = ToolCallEvent | SheetDoneEvent | CostEvent | StatusEvent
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


def read_events(path: Path) -> list[dict[str, Any]]:
    """All events of a run, in file order (replay, tests)."""
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
