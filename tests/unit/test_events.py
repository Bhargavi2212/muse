"""Notice events (Phase 3 U3, plan D12; 03 §7 banners): slow calls, long back-off, retries, recovery."""

from typing import Any

from backlog.events import BACKOFF_BANNER_S, SLOW_MIN_CALLS, SLOW_P95_S, SLOW_WINDOW, Notices
from backlog.models import CallStats


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def _stats(
    outcome: str = "ok", latency: float = 2.0, wait: float = 0.0, sheet: str | None = "7"
) -> CallStats:
    return CallStats(sheet_id=sheet, latency_s=latency, outcome=outcome, wait_s=wait)  # type: ignore[typeddict-item]


def _notices() -> tuple[Notices, list[dict[str, Any]], Clock]:
    out: list[dict[str, Any]] = []
    clock = Clock()
    return Notices(lambda e: out.append(dict(e)), clock=clock), out, clock


def test_slow_needs_enough_calls_then_fires_once_and_recovers() -> None:
    n, out, _ = _notices()
    for _ in range(SLOW_MIN_CALLS - 1):
        n.on_call(_stats(latency=SLOW_P95_S + 10))
    assert out == []  # too few calls for a p95
    n.on_call(_stats(latency=SLOW_P95_S + 10))
    for _ in range(5):
        n.on_call(_stats(latency=SLOW_P95_S + 10))
    assert [e["kind"] for e in out] == ["slow"]  # once, not per call
    for _ in range(SLOW_WINDOW):
        n.on_call(_stats(latency=1.0))
    assert [e["kind"] for e in out] == ["slow", "recovered"] and out[1]["detail"] == "slow"


def test_p95_ignores_a_few_slow_calls() -> None:
    n, out, _ = _notices()
    for i in range(SLOW_WINDOW):
        n.on_call(_stats(latency=SLOW_P95_S + 30 if i >= SLOW_WINDOW - 2 else 3.0))  # 2 of 50 slow
    assert out == []


def test_rate_limited_only_after_a_minute_of_back_off() -> None:
    n, out, clock = _notices()
    n.on_call(_stats("retry", wait=0))
    clock.now = BACKOFF_BANNER_S - 1
    n.on_call(_stats("retry", wait=0))
    assert [e["kind"] for e in out] == ["retrying", "retrying"]
    clock.now = BACKOFF_BANNER_S + 1
    n.on_call(_stats("retry", wait=0))
    assert out[-1]["kind"] == "rate_limited"
    n.on_call(_stats("ok"))
    assert out[-1] == {"type": "notice", "kind": "recovered", "detail": "rate_limited", "sheet_id": None}


def test_a_success_resets_the_back_off_clock() -> None:
    n, out, clock = _notices()
    n.on_call(_stats("retry", wait=30))
    clock.now = 50
    n.on_call(_stats("ok"))
    clock.now = 100
    n.on_call(_stats("retry", wait=30))  # a new spell, not 100 s of back-off
    assert "rate_limited" not in [e["kind"] for e in out]


def test_retrying_names_the_sheet() -> None:
    n, out, _ = _notices()
    n.on_call(_stats("hang", sheet="12"))
    n.on_call(_stats("retry", wait=7, sheet=None))
    assert [(e["kind"], e["sheet_id"], e["detail"]) for e in out] == [
        ("retrying", 12, "the call hung"),
        ("retrying", None, "retrying in 7 s"),
    ]


def test_one_wait_longer_than_a_minute_shows_the_banner_at_once() -> None:
    """Review U3: the spell's length includes the wait just asked for (a 61 s Retry-After lasts > 1 min)."""
    n, out, _ = _notices()
    n.on_call(_stats("retry", wait=BACKOFF_BANNER_S + 1))
    assert [e["kind"] for e in out] == ["retrying", "rate_limited"]
