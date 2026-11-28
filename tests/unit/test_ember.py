"""ember.py: the one path to the Meta API (CLAUDE.md §2.3, TRD §5, 05 §3; Phase 1 spec U7). No network."""

import asyncio
import base64
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from backlog import config, ember
from backlog.errors import BudgetStop, ConfigError, EmberError, EmberHang

OK_USAGE = {
    "input_tokens": 1000,
    "input_tokens_details": {"cached_tokens": 600},
    "output_tokens": 300,
    "output_tokens_details": {"reasoning_tokens": 200},
}
OK_BODY = {"status": "completed", "output": [], "usage": OK_USAGE}
PACKET = (
    config.PACKET_TEXT_PREFIX + "=== PAGE 1 ===\nCUSTOMER INFORMATION PACKET X1\n=== PAGE 2 ===\nSpeed | 1775"
)
PAYLOAD: dict[str, Any] = {
    "model": config.MODEL,
    "input": [
        {
            "role": "user",
            "content": [
                {"type": "input_text", "text": PACKET},
                {"type": "input_text", "text": "Extract and check the rated data for this motor."},
            ],
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "input_file",
                    "filename": "S1_page4.pdf",
                    "file_data": "data:application/pdf;base64," + base64.b64encode(b"%PDF-1.4 x").decode(),
                }
            ],
        },
    ],
}


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    slept: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        slept.append(seconds)

    monkeypatch.setattr(ember.asyncio, "sleep", fake_sleep)
    return slept


def _transport(responses: list[Any], seen: list[httpx.Request]) -> httpx.MockTransport:
    """Each request takes the next item: an httpx.Response, or an exception class to raise (a hang)."""

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        item = responses.pop(0)
        if isinstance(item, type) and issubclass(item, Exception):
            raise item("simulated", request=request)
        assert isinstance(item, httpx.Response)
        return item

    return httpx.MockTransport(handler)


def _ledger(settings: config.Settings) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in settings.ledger_path.read_text(encoding="utf-8").splitlines()]


async def _call(
    settings: config.Settings,
    responses: list[Any],
    seen: list[httpx.Request],
    rows: list[Any] | None = None,
    **kw: Any,
) -> dict[str, Any]:
    async with ember.session(
        run_id="r1",
        api_key="test-key-1234",
        transport=_transport(responses, seen),
        on_api_call=(rows.append if rows is not None else None),
    ):
        return await ember.call(
            PAYLOAD, purpose="agent", run_id="r1", sheet_id="S1", turn=0, sheet_sha="abc123", **kw
        )


async def test_success_writes_opening_line_once_and_one_row(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    body = await _call(settings, [httpx.Response(200, json=OK_BODY)], seen, rows)
    assert body == OK_BODY
    await _call(settings, [httpx.Response(200, json=OK_BODY)], seen, rows)
    ledger = _ledger(settings)
    assert ledger[0]["kind"] == "opening_balance" and ledger[0]["cost_usd"] == config.OPENING_BALANCE_USD
    assert sum(1 for r in ledger if r.get("kind") == "opening_balance") == 1
    assert len(ledger) == 3 and len(rows) == 2
    expected = ember.cost(OK_USAGE)
    assert rows[0]["cost_usd"] == pytest.approx(expected) and rows[0]["assumed_billed"] is False
    assert {k: rows[0][k] for k in ("purpose", "run_id", "sheet_id", "turn", "http_status")} == {
        "purpose": "agent",
        "run_id": "r1",
        "sheet_id": "S1",
        "turn": 0,
        "http_status": 200,
    }
    assert seen[0].headers["Authorization"] == "Bearer test-key-1234"


def test_cost_matches_phase0_formula() -> None:
    # (1000-600)*0.10e-6 + 600*0.004e-6 + max(300, 200)*0.50e-6
    assert ember.cost(OK_USAGE) == pytest.approx(400 * 0.10e-6 + 600 * 0.004e-6 + 300 * 0.50e-6)


async def test_ledger_sum_is_opening_plus_rows(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    for _ in range(3):
        await _call(settings, [httpx.Response(200, json=OK_BODY)], seen, rows)
    total = sum(r["cost_usd"] for r in _ledger(settings))
    assert total == pytest.approx(config.OPENING_BALANCE_USD + sum(r["cost_usd"] for r in rows))
    assert ember.Ledger(settings.ledger_path).spent == pytest.approx(total)


async def test_budget_stop_makes_no_request(settings: config.Settings) -> None:
    ember.Ledger(settings.ledger_path)  # opening line
    with settings.ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(
            json.dumps(
                {"kind": "api_call", "cost_usd": config.BUDGET_STOP_USD - config.OPENING_BALANCE_USD - 0.001}
            )
            + "\n"
        )
    seen: list[httpx.Request] = []
    with pytest.raises(BudgetStop):
        await _call(settings, [httpx.Response(200, json=OK_BODY)], seen)
    assert seen == []


async def test_reserve_stops_two_parallel_calls_from_overshooting(settings: config.Settings) -> None:
    ember.Ledger(settings.ledger_path)
    room = config.RESERVE_PER_CALL_USD * 1.5  # room for one in-flight call, not two
    with settings.ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(
            json.dumps(
                {"kind": "api_call", "cost_usd": config.BUDGET_STOP_USD - config.OPENING_BALANCE_USD - room}
            )
            + "\n"
        )
    release, started = asyncio.Event(), asyncio.Event()
    seen: list[httpx.Request] = []

    async def slow(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        started.set()
        await release.wait()
        return httpx.Response(200, json={**OK_BODY, "usage": {}})

    async with ember.session(run_id="r1", api_key="test-key-0000", transport=httpx.MockTransport(slow)):
        first = asyncio.create_task(ember.call(PAYLOAD, purpose="agent", run_id="r1", sheet_id="S1", turn=0))
        await started.wait()  # first call is in flight
        with pytest.raises(BudgetStop):
            await ember.call(PAYLOAD, purpose="agent", run_id="r1", sheet_id="S2", turn=0)
        release.set()
        await first
    assert len(seen) == 1


async def test_hang_is_billed_then_retried(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    await _call(settings, [httpx.ReadTimeout, httpx.Response(200, json=OK_BODY)], seen, rows)
    assert len(seen) == 2
    assert rows[0]["cost_usd"] == config.HANG_COST_USD and rows[0]["assumed_billed"] is True
    assert rows[0]["http_status"] == "ReadTimeout"


async def test_two_hangs_raise_ember_hang(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    with pytest.raises(EmberHang):
        await _call(
            settings, [httpx.ConnectTimeout, httpx.ReadTimeout, httpx.Response(200, json=OK_BODY)], seen, rows
        )
    assert len(seen) == 2
    assert [r["cost_usd"] for r in rows] == [config.HANG_COST_USD, config.HANG_COST_USD]


async def test_429_retries_with_retry_after_and_is_not_billed(
    settings: config.Settings, _no_sleep: list[float]
) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    await _call(
        settings,
        [httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(200, json=OK_BODY)],
        seen,
        rows,
    )
    assert _no_sleep == [7]
    assert len(rows) == 1 and rows[0]["http_status"] == 200


async def test_retries_exhausted_is_billed_and_raises(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    with pytest.raises(EmberError):
        await _call(settings, [httpx.Response(503)] * config.MAX_ATTEMPTS, seen, rows)
    assert len(seen) == config.MAX_ATTEMPTS
    assert (
        len(rows) == 1 and rows[0]["cost_usd"] == config.ERROR_COST_USD and rows[0]["assumed_billed"] is True
    )


async def test_other_http_error_is_billed_and_raises(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    with pytest.raises(EmberError, match="400"):
        await _call(settings, [httpx.Response(400, json={"error": "bad schema"})], seen, rows)
    assert rows[0]["cost_usd"] == config.ERROR_COST_USD and rows[0]["http_status"] == 400


async def test_trace_has_no_key_and_public_trace_has_no_vendor_text(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    await _call(settings, [httpx.Response(200, json=OK_BODY)], seen)
    trace_file = settings.traces_dir / "r1" / "abc123.jsonl"
    text = trace_file.read_text(encoding="utf-8")
    assert "test-key-1234" not in text and "Authorization" not in text
    assert "CUSTOMER INFORMATION PACKET" in text  # the full trace stays local and complete
    public = json.dumps(ember.public_trace(json.loads(text.splitlines()[0])))
    assert "CUSTOMER INFORMATION PACKET" not in public and "Speed | 1775" not in public
    assert "base64," not in public
    record = json.loads(public)
    packet_item = record["request"]["input"][0]["content"][0]
    assert (
        packet_item["redacted_packet"]["pages"] == 2 and len(packet_item["redacted_packet"]["sha256"]) == 64
    )
    file_item = record["request"]["input"][1]["content"][0]
    assert file_item["redacted_file"]["page"] == 4 and len(file_item["redacted_file"]["sha256"]) == 64
    assert record["request"]["input"][0]["content"][1]["text"].startswith("Extract and check")


async def test_call_outside_a_session_is_refused(settings: config.Settings) -> None:
    with pytest.raises(ConfigError, match="session"):
        await ember.call(PAYLOAD, purpose="agent")


async def test_session_cost_per_sheet(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    responses = [httpx.ReadTimeout, httpx.Response(200, json=OK_BODY)]
    async with ember.session(
        run_id="r1", api_key="test-key-0000", transport=_transport(responses, seen)
    ) as s:
        await ember.call(PAYLOAD, purpose="agent", run_id="r1", sheet_id="S1", turn=0)
        assert s.cost_for("S1") == pytest.approx(config.HANG_COST_USD + ember.cost(OK_USAGE))
        assert s.cost_for("S9") == 0.0


def test_api_key_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = tmp_path / ".env"
    env.write_text("MODEL_API_KEY=from-dotenv-9999\n", encoding="utf-8")
    monkeypatch.setenv("MODEL_API_KEY", "from-environment-1111")
    assert ember.load_api_key(env) == "from-dotenv-9999"  # .env first (Phase 0 rule, spec U7)
    env.write_text("MODEL_API_KEY=\n", encoding="utf-8")
    assert ember.load_api_key(env) == "from-environment-1111"
    monkeypatch.delenv("MODEL_API_KEY")
    with pytest.raises(ConfigError, match="MODEL_API_KEY"):
        ember.load_api_key(env)
    assert ember.key_hint("abcdefgh1234") == "...1234"


def test_no_key_in_logs(
    settings: config.Settings, caplog: pytest.LogCaptureFixture, make_pdf: Callable[..., Path]
) -> None:
    async def run() -> None:
        seen: list[httpx.Request] = []
        with pytest.raises(EmberError):
            await _call(settings, [httpx.Response(401, json={"error": "bad key test-key-1234"})], seen)

    caplog.set_level("DEBUG", logger="backlog")
    asyncio.run(run())
    assert "test-key-1234" not in caplog.text
