"""The agent loop (04-TRD §2.1; Phase 1 spec U8) against fake_ember: no network, no API."""

import base64
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from backlog import agent, config, ember
from backlog.errors import BudgetStop, EmberError
from backlog.prompt import build_instructions

from .test_schema import good_final

USAGE = {
    "input_tokens": 100,
    "input_tokens_details": {"cached_tokens": 40},
    "output_tokens": 20,
    "output_tokens_details": {"reasoning_tokens": 5},
}


def final_response(text: str | None = None) -> dict[str, Any]:
    body = text if text is not None else json.dumps(good_final())
    return {
        "status": "completed",
        "usage": USAGE,
        "output": [{"type": "message", "content": [{"type": "output_text", "text": body}]}],
    }


def tool_response(*calls: tuple[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "status": "completed",
        "usage": USAGE,
        "output": [
            {"type": "function_call", "call_id": f"c{i}", "name": name, "arguments": json.dumps(args)}
            for i, (name, args) in enumerate(calls)
        ],
    }


DRAFT = {f: "" for f in agent.FIELDS} | {
    "motor_type": "AC",
    "rated_speed_rpm": "1775",
    "frequency_hz": "60",
    "number_of_poles": "4",
}


@pytest.fixture
def sheet(make_pdf: Callable[..., Path]) -> Path:
    return make_pdf("S1.pdf", ["CUSTOMER INFORMATION PACKET X1\nSpeed | 1775 RPM", "Frame | 213T"])


async def _run(monkeypatch: pytest.MonkeyPatch, fake: Any, pdf: Path) -> Any:
    monkeypatch.setattr(ember, "call", fake.call)
    unused = httpx.MockTransport(lambda r: httpx.Response(500))
    async with ember.session(run_id="r1", api_key="test-key-0000", transport=unused):
        return await agent.run_sheet(pdf, run_id="r1", sheet_id="S1", motor_type_fallback=None)


async def test_request_body_and_no_tool_calls(
    settings: config.Settings, monkeypatch: pytest.MonkeyPatch, fake_ember: Callable[..., Any], sheet: Path
) -> None:
    fake = fake_ember({("S1", 0): final_response()})
    result = await _run(monkeypatch, fake, sheet)
    assert (
        result.status == "done"
        and result.final == good_final()
        and result.turns == 1
        and result.tool_calls == []
    )
    body = fake.calls[0]["payload"]
    assert {
        k: body[k]
        for k in ("model", "store", "reasoning", "max_output_tokens", "prompt_cache_key", "tool_choice")
    } == {
        "model": "muse-ember-1.0",
        "store": False,
        "reasoning": {"effort": "minimal"},
        "max_output_tokens": 8000,
        "prompt_cache_key": "backlog-agent-v3",
        "tool_choice": "auto",
    }
    assert body["instructions"] == build_instructions()
    assert [t["name"] for t in body["tools"]] == ["run_physics_check", "search_document", "get_page_image"]
    assert body["text"]["format"] == {
        "type": "json_schema",
        "name": "motor_datasheet_agent_v3",
        "schema": agent.SCHEMA,
        "strict": True,
    }
    first = body["input"][0]["content"]
    assert first[0]["text"].startswith(config.PACKET_TEXT_PREFIX + "=== PAGE 1 ===")
    assert first[1]["text"] == "Extract and check the rated data for this motor."
    assert fake.calls[0]["sheet_sha"] and fake.calls[0]["purpose"] == "agent"
    assert result.usage == {
        "input_tokens": 100,
        "cached_tokens": 40,
        "output_tokens": 20,
        "reasoning_tokens": 5,
    }


async def test_physics_call_then_final(
    settings: config.Settings, monkeypatch: pytest.MonkeyPatch, fake_ember: Callable[..., Any], sheet: Path
) -> None:
    fake = fake_ember({("S1", 0): tool_response(("run_physics_check", DRAFT)), ("S1", 1): final_response()})
    result = await _run(monkeypatch, fake, sheet)
    assert result.status == "done" and result.turns == 2
    (call,) = result.tool_calls
    assert call["tool"] == "run_physics_check" and call["turn"] == 0 and call["note"] == "check: all pass"
    turn1 = fake.calls[1]["payload"]["input"]
    assert turn1[1] == {
        "type": "function_call",
        "call_id": "c0",
        "name": "run_physics_check",
        "arguments": json.dumps(DRAFT),
    }
    assert turn1[2]["type"] == "function_call_output" and turn1[2]["call_id"] == "c0"
    assert json.loads(turn1[2]["output"])[0]["check"] == "rated_speed_vs_synchronous"


async def test_page_image_is_attached_after_all_outputs(
    settings: config.Settings, monkeypatch: pytest.MonkeyPatch, fake_ember: Callable[..., Any], sheet: Path
) -> None:
    fake = fake_ember(
        {
            ("S1", 0): tool_response(
                ("get_page_image", {"page": 2}), ("search_document", {"query": "frame"})
            ),
            ("S1", 1): final_response(),
        }
    )
    result = await _run(monkeypatch, fake, sheet)
    assert [c["note"] for c in result.tool_calls] == ["page 2", "search 'frame' → 1 lines"]
    turn1 = fake.calls[1]["payload"]["input"]
    assert [i.get("type", i.get("role")) for i in turn1[1:]] == [
        "function_call",
        "function_call_output",
        "function_call",
        "function_call_output",
        "user",
    ]
    attached = turn1[-1]["content"][0]
    assert attached["type"] == "input_file" and attached["filename"] == "S1_page2.pdf"
    assert base64.b64decode(attached["file_data"].split(",", 1)[1]).startswith(b"%PDF")
    assert turn1[2]["output"] == "Page 2 of 2 is attached in the next message."


async def test_turn_limit_sends_the_stop_turn(
    settings: config.Settings, monkeypatch: pytest.MonkeyPatch, fake_ember: Callable[..., Any], sheet: Path
) -> None:
    limit = config.MAX_TOOL_TURNS
    responses = {("S1", t): tool_response(("search_document", {"query": "x"})) for t in range(limit)}
    responses[("S1", limit)] = final_response()
    fake = fake_ember(responses)
    result = await _run(monkeypatch, fake, sheet)
    assert result.status == "done" and result.turns == limit + 1 and len(result.tool_calls) == limit
    stop = fake.calls[limit]["payload"]["input"][-1]
    assert stop == {
        "role": "user",
        "content": [{"type": "input_text", "text": "Stop using tools now and return the final JSON."}],
    }
    assert all("Stop using tools" not in json.dumps(c["payload"]["input"][-1]) for c in fake.calls[:limit])


async def test_tools_after_the_stop_turn_is_an_error(
    settings: config.Settings, monkeypatch: pytest.MonkeyPatch, fake_ember: Callable[..., Any], sheet: Path
) -> None:
    responses = {
        ("S1", t): tool_response(("search_document", {"query": "x"}))
        for t in range(config.MAX_TOOL_TURNS + 1)
    }
    result = await _run(monkeypatch, fake_ember(responses), sheet)
    assert result.status == "error" and result.final is None and "no final answer" in (result.error or "")


async def test_invalid_final_is_a_sheet_error_with_the_raw_text(
    settings: config.Settings, monkeypatch: pytest.MonkeyPatch, fake_ember: Callable[..., Any], sheet: Path
) -> None:
    result = await _run(monkeypatch, fake_ember({("S1", 0): final_response('{"fields": {}}')}), sheet)
    assert result.status == "error" and result.final is None
    assert result.raw == '{"fields": {}}' and "schema" in (result.error or "")


async def test_api_failure_is_a_sheet_error(
    settings: config.Settings, monkeypatch: pytest.MonkeyPatch, sheet: Path
) -> None:
    async def failing(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise EmberError("HTTP 400: bad request")

    monkeypatch.setattr(ember, "call", failing)
    async with ember.session(
        run_id="r1", api_key="test-key-0000", transport=httpx.MockTransport(lambda r: None)
    ):  # type: ignore[arg-type,return-value]
        result = await agent.run_sheet(sheet, run_id="r1", sheet_id="S1", motor_type_fallback=None)
    assert result.status == "error" and "HTTP 400" in (result.error or "")


async def test_budget_stop_is_not_swallowed(
    settings: config.Settings, monkeypatch: pytest.MonkeyPatch, sheet: Path
) -> None:
    async def stop(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise BudgetStop("at the stop")

    monkeypatch.setattr(ember, "call", stop)
    async with ember.session(
        run_id="r1", api_key="test-key-0000", transport=httpx.MockTransport(lambda r: None)
    ):  # type: ignore[arg-type,return-value]
        with pytest.raises(BudgetStop):
            await agent.run_sheet(sheet, run_id="r1", sheet_id="S1", motor_type_fallback=None)
