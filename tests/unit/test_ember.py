"""ember.py: the one path to the Meta API (CLAUDE.md §2.3, TRD §5, 05 §3; Phase 1 spec U7). No network."""

import asyncio
import base64
import contextlib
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
    room = ember.worst_case_cost(PAYLOAD) * 1.5  # room for one in-flight attempt, not two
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
        with pytest.raises(ConfigError):
            await _call(settings, [httpx.Response(401, json={"error": "bad key test-key-1234"})], seen)

    caplog.set_level("DEBUG", logger="backlog")
    asyncio.run(run())
    assert "test-key-1234" not in caplog.text


def _fill_ledger(settings: config.Settings, room: float) -> None:
    """Leave exactly `room` dollars under the stop."""
    ember.Ledger(settings.ledger_path)
    filler = config.BUDGET_STOP_USD - config.OPENING_BALANCE_USD - room
    with settings.ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"kind": "api_call", "cost_usd": filler}) + "\n")


async def test_retry_after_a_hang_needs_budget_too(settings: config.Settings) -> None:
    """Review blocker: a retry is a new request and must pass the budget check; spend never passes $8.00."""
    _fill_ledger(settings, ember.worst_case_cost(PAYLOAD) * 1.2)  # room for one attempt, not two
    seen: list[httpx.Request] = []
    with pytest.raises(BudgetStop):
        await _call(settings, [httpx.ReadTimeout, httpx.Response(200, json=OK_BODY)], seen)
    assert len(seen) == 1
    assert ember.Ledger(settings.ledger_path).spent <= config.BUDGET_STOP_USD


async def test_spend_never_passes_the_stop_with_many_parallel_calls(settings: config.Settings) -> None:
    _fill_ledger(settings, 0.05)
    big = {"input_tokens": 20000, "output_tokens": 8000}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={**OK_BODY, "usage": big})

    async def one(i: int) -> None:
        with contextlib.suppress(BudgetStop):
            await ember.call(PAYLOAD, purpose="agent", run_id="r1", sheet_id=f"S{i}", turn=0)

    async with ember.session(run_id="r1", api_key="test-key-0000", transport=httpx.MockTransport(handler)):
        await asyncio.gather(*(one(i) for i in range(32)))
    assert ember.Ledger(settings.ledger_path).spent <= config.BUDGET_STOP_USD


def test_worst_case_covers_a_full_output() -> None:
    assert ember.worst_case_cost(PAYLOAD) >= config.MAX_OUTPUT_TOKENS * config.PRICE_OUT


async def test_hang_counter_resets_after_a_response(settings: config.Settings) -> None:
    """TRD §5: two hangs IN A ROW. hang, 503, hang, 200 succeeds; both hangs billed, the 503 not."""
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    responses = [httpx.ReadTimeout, httpx.Response(503), httpx.ReadTimeout, httpx.Response(200, json=OK_BODY)]
    await _call(settings, responses, seen, rows)
    assert [r["http_status"] for r in rows] == ["ReadTimeout", "ReadTimeout", 200]


async def test_retries_ending_on_a_hang_are_billed_once(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    with pytest.raises(EmberError):
        await _call(
            settings, [httpx.Response(503)] * (config.MAX_ATTEMPTS - 1) + [httpx.ReadTimeout], seen, rows
        )
    assert [r["cost_usd"] for r in rows] == [config.HANG_COST_USD]


async def test_unreadable_200_is_billed_and_raises(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    with pytest.raises(EmberError, match="not JSON"):
        await _call(settings, [httpx.Response(200, content=b"<html>gateway</html>")], seen, rows)
    assert len(rows) == 1 and rows[0]["cost_usd"] == config.ERROR_COST_USD


async def test_cancelled_call_is_recorded_as_billed(settings: config.Settings) -> None:
    started = asyncio.Event()

    async def never(request: httpx.Request) -> httpx.Response:
        started.set()
        await asyncio.Event().wait()
        raise AssertionError("unreachable")

    rows: list[Any] = []
    async with ember.session(
        run_id="r1", api_key="test-key-0000", transport=httpx.MockTransport(never), on_api_call=rows.append
    ):
        task = asyncio.create_task(ember.call(PAYLOAD, purpose="agent", run_id="r1", sheet_id="S1", turn=0))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert [(r["http_status"], r["cost_usd"]) for r in rows] == [("CancelledError", config.HANG_COST_USD)]


async def test_retry_after_is_capped(settings: config.Settings, _no_sleep: list[float]) -> None:
    seen: list[httpx.Request] = []
    responses = [httpx.Response(429, headers={"Retry-After": "9999"}), httpx.Response(200, json=OK_BODY)]
    await _call(settings, responses, seen)
    assert _no_sleep == [ember.MAX_RETRY_WAIT_S]


async def test_error_body_echoing_the_key_is_redacted(
    settings: config.Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("DEBUG", logger="backlog")
    seen: list[httpx.Request] = []
    with pytest.raises(ConfigError) as err:
        await _call(settings, [httpx.Response(401, text="invalid key test-key-1234 for this org")], seen)
    trace = (settings.traces_dir / "r1" / "abc123.jsonl").read_text(encoding="utf-8")
    for where in (str(err.value), trace, caplog.text):
        assert "test-key-1234" not in where
    assert "[REDACTED]" in str(err.value) and "HTTP 401" in caplog.text


async def test_rows_carry_a_trace_ref(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    await _call(settings, [httpx.Response(200, json=OK_BODY)], seen, rows)
    assert rows[0]["trace_ref"] == "traces/r1/abc123.jsonl"
    assert (settings.data_dir / rows[0]["trace_ref"]).is_file()


def test_empty_ledger_file_gets_the_opening_line(settings: config.Settings) -> None:
    settings.ledger_path.parent.mkdir(parents=True, exist_ok=True)
    settings.ledger_path.write_text("", encoding="utf-8")
    assert ember.Ledger(settings.ledger_path).spent == pytest.approx(config.OPENING_BALANCE_USD)


def test_damaged_ledger_is_refused(settings: config.Settings) -> None:
    ember.Ledger(settings.ledger_path)
    with settings.ledger_path.open("a", encoding="utf-8") as fh:
        fh.write('{"kind": "api_call", "cost_u')
    with pytest.raises(ConfigError, match="damaged"):
        ember.Ledger(settings.ledger_path)


def test_short_key_is_a_config_error(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("MODEL_API_KEY=abc\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="looks wrong"):
        ember.load_api_key(env)


def test_public_trace_hides_search_lines_images_and_wrapped_packets() -> None:
    record = {
        "request": {
            "input": [
                {"role": "user", "content": [{"type": "input_text", "text": "  " + PACKET}, "not-a-dict"]},
                {"type": "function_call", "call_id": "c1", "name": "search_document", "arguments": "{}"},
                {"type": "function_call_output", "call_id": "c1", "output": "p2: Speed | 1775 RPM"},
                {"type": "function_call", "call_id": "c2", "name": "run_physics_check", "arguments": "{}"},
                {"type": "function_call_output", "call_id": "c2", "output": '[{"check": "power_balance"}]'},
                {
                    "role": "user",
                    "content": [{"type": "input_image", "image_url": "data:image/png;base64,iVBORw0KGgo="}],
                },
            ]
        },
        "response": {"output": []},
    }
    public = ember.public_trace(record)
    text = json.dumps(public)
    for vendor in ("CUSTOMER INFORMATION PACKET", "Speed | 1775", "iVBORw0KGgo"):
        assert vendor not in text
    items: Any = public["request"]["input"]  # type: ignore[index]
    assert items[2]["output"]["redacted_search"]["lines"] == 1
    assert items[4]["output"] == '[{"check": "power_balance"}]'  # physics output (Ember's own draft) stays
    assert items[0]["content"][1] == "not-a-dict"


async def test_non_utf8_200_is_billed_and_raises(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    with pytest.raises(EmberError, match="not JSON"):
        await _call(settings, [httpx.Response(200, content=b"\xff\xfe\x00bad")], seen, rows)
    assert [r["cost_usd"] for r in rows] == [config.ERROR_COST_USD]


async def test_decoding_error_is_billed_and_raises(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    with pytest.raises(EmberError, match="unreadable"):
        await _call(settings, [httpx.DecodingError], seen, rows)
    assert [(r["http_status"], r["cost_usd"]) for r in rows] == [("DecodingError", config.ERROR_COST_USD)]


async def test_200_without_usage_is_assumed_billed(settings: config.Settings) -> None:
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    await _call(settings, [httpx.Response(200, json={"status": "completed", "output": []})], seen, rows)
    assert rows[0]["cost_usd"] == config.ERROR_COST_USD and rows[0]["assumed_billed"] is True


async def test_one_spending_process_per_ledger(settings: config.Settings) -> None:
    lock = settings.ledger_path.with_suffix(".lock")
    async with ember.session(run_id="r1", api_key="test-key-0000"):
        assert lock.is_file()
        with pytest.raises(ConfigError, match="another backlog session"):
            async with ember.session(run_id="r2", api_key="test-key-0000"):
                pass
    assert not lock.exists()
    async with ember.session(run_id="r3", api_key="test-key-0000"):  # free again
        pass


async def test_ledger_write_failure_stops_spending(
    settings: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ledger line that cannot be written raises ConfigError (run-level); the spend is still counted."""
    seen: list[httpx.Request] = []

    def broken(self: ember.Ledger, row: Any) -> None:
        raise OSError("disk full")

    async with ember.session(
        run_id="r1", api_key="test-key-0000", transport=_transport([httpx.Response(200, json=OK_BODY)], seen)
    ) as s:
        monkeypatch.setattr(ember.Ledger, "_append", broken)
        before = s.ledger.spent
        with pytest.raises(ConfigError, match="could not write the ledger"):
            await ember.call(PAYLOAD, purpose="agent", run_id="r1", sheet_id="S1", turn=0)
        assert s.ledger.spent == pytest.approx(before + ember.cost(OK_USAGE))


@pytest.mark.parametrize("status", [401, 403])
async def test_rejected_key_stops_the_run(settings: config.Settings, status: int) -> None:
    """A 401/403 is wrong for every sheet: ConfigError (run-level), recorded once, no retry, key not shown."""
    seen: list[httpx.Request] = []
    rows: list[Any] = []
    body = {"error": {"code": "invalid_api_key", "type": "authentication_error"}}
    with pytest.raises(ConfigError, match=f"rejected MODEL_API_KEY .*HTTP {status}") as info:
        await _call(settings, [httpx.Response(status, json=body)], seen, rows)
    assert len(seen) == 1 and len(rows) == 1 and rows[0]["http_status"] == status
    assert "test-key-1234" not in str(info.value) and "1234" in str(info.value)


async def test_call_stats_report_each_attempt_without_changing_the_request(settings: config.Settings) -> None:
    """Phase 3 U3 (plan D12): ember reports each attempt's outcome; the requests are byte-identical."""
    plain: list[httpx.Request] = []
    await _call(settings, [httpx.Response(200, json=OK_BODY)], plain)
    seen: list[httpx.Request] = []
    stats: list[Any] = []
    responses = [httpx.ReadTimeout, httpx.Response(429, headers={"Retry-After": "7"}),
                 httpx.Response(200, json=OK_BODY)]  # fmt: skip
    async with ember.session(
        run_id="r1",
        api_key="test-key-1234",
        transport=_transport(responses, seen),
        on_call_stats=stats.append,
    ):
        await ember.call(PAYLOAD, purpose="agent", run_id="r1", sheet_id="S1", turn=0, sheet_sha="abc123")
    assert [(s["outcome"], s["wait_s"], s["sheet_id"]) for s in stats] == [
        ("hang", 0.0, "S1"),
        ("retry", 7.0, "S1"),
        ("ok", 0.0, "S1"),
    ]
    assert all(s["latency_s"] >= 0 for s in stats)
    assert {r.content for r in seen} == {plain[0].content}  # the callback never touches the request


async def test_a_failing_stats_callback_never_costs_a_ledger_line(settings: config.Settings) -> None:
    """Review U3: the callback is logged and ignored; the billed call keeps its ledger row and trace."""
    seen: list[httpx.Request] = []
    rows: list[Any] = []

    def broken(_: Any) -> None:
        raise OSError("disk full")

    responses = [httpx.Response(429, headers={"Retry-After": "1"}), httpx.Response(200, json=OK_BODY)]
    async with ember.session(
        run_id="r1",
        api_key="test-key-1234",
        transport=_transport(responses, seen),
        on_api_call=rows.append,
        on_call_stats=broken,
    ):
        body = await ember.call(
            PAYLOAD, purpose="agent", run_id="r1", sheet_id="S1", turn=0, sheet_sha="abc123"
        )
    assert body == OK_BODY and len(seen) == 2
    assert len(rows) == 1 and len(_ledger(settings)) == 2  # opening line + the billed call


async def test_an_error_reply_reports_error(settings: config.Settings) -> None:
    stats: list[Any] = []
    async with ember.session(
        run_id="r1",
        api_key="test-key-1234",
        transport=_transport([httpx.Response(400, text="bad")], []),
        on_call_stats=stats.append,
    ):
        with pytest.raises(EmberError):
            await ember.call(PAYLOAD, purpose="agent", run_id="r1", sheet_id="S1", turn=0, sheet_sha="abc123")
    assert [s["outcome"] for s in stats] == ["error"]
