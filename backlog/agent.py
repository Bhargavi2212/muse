"""One Ember agent on one datasheet (04-TRD §2.1-2.3): request loop → SheetResult.

Loop ported from research/phase0/agent_phase0.py `run_sheet`: send the packet; for every function_call run the
tool, echo the call and its output back; page images go in one user message after that turn's outputs; at most
MAX_TOOL_TURNS tool turns, then one "stop using tools" turn. The final message must be valid schema agent-v3.
One sheet's failure is a status=error result with its trace kept (07 §4); BudgetStop is raised to the caller.
"""

import json
import logging
import time
from pathlib import Path
from typing import Literal, cast

import jsonschema

from backlog import config, ember, intake
from backlog.errors import EmberError, SchemaError
from backlog.models import AgentFinal, SheetResult, ToolCall, Usage
from backlog.prompt import build_instructions
from backlog.tools import FIELDS, TOOLS, run_tool

log = logging.getLogger(__name__)

JsonObject = dict[str, object]

USER_TASK = "Extract and check the rated data for this motor."
STOP_TOOLS = "Stop using tools now and return the final JSON."
SCHEMA_NAME = "motor_datasheet_agent_v3"
MOTOR_TYPE_VALUES = ["AC", "DC", ""]
FLAG_TYPES = ["contradiction", "check_fail", "judgement", "image_read", "expected_variation"]
FLAG_CAUSES = ["perf_header_enclosure", "printed_zero", "nameplate_vs_spec", "sync_speed", "other"]


def _closed(properties: dict[str, object]) -> dict[str, object]:
    """A strict-mode object: every property required, nothing else allowed (Meta structured output)."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(properties),
        "properties": properties,
    }


_VALUE_PAGE = _closed({"value": {"type": "string"}, "page": {"type": "integer"}})
SCHEMA: dict[str, object] = _closed({
    "motor_type": _closed({
        "value": {"type": "string", "enum": MOTOR_TYPE_VALUES},
        "page": {"type": "integer"},
    }),
    "fields": _closed({f: _VALUE_PAGE for f in FIELDS}),
    "flags": {"type": "array", "items": _closed({
        "type": {"type": "string", "enum": FLAG_TYPES},
        "cause": {"type": "string", "enum": FLAG_CAUSES},
        "field": {"type": "string"},
        "detail": {"type": "string"},
        "chosen_value": {"type": "string"},
        "chosen_page": {"type": "integer"},
        "other_value": {"type": "string"},
        "other_page": {"type": "integer"},
    })},
})  # fmt: skip


def request_body(inputs: list[object]) -> JsonObject:
    """TRD §2.1: the same body every turn; only `input` grows."""
    return {
        "model": config.MODEL,
        "instructions": build_instructions(),
        "store": False,
        "reasoning": {"effort": config.EFFORT},
        "max_output_tokens": config.MAX_OUTPUT_TOKENS,
        "prompt_cache_key": config.CACHE_KEY,
        "tools": TOOLS,
        "tool_choice": "auto",
        "text": {"format": {"type": "json_schema", "name": SCHEMA_NAME, "schema": SCHEMA, "strict": True}},
        "input": inputs,
    }


def parse_final(text: str) -> AgentFinal:
    """Ember's final message → AgentFinal, or SchemaError (not JSON, or not schema agent-v3)."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise SchemaError(f"final answer is not JSON ({exc.msg})") from exc
    try:
        jsonschema.validate(data, SCHEMA)
    except jsonschema.ValidationError as exc:
        raise SchemaError(f"final answer fails schema agent-v3: {exc.message}") from exc
    return cast(AgentFinal, data)


def _items(body: JsonObject) -> list[JsonObject]:
    output = body.get("output")
    return [i for i in output if isinstance(i, dict)] if isinstance(output, list) else []


def _message_text(items: list[JsonObject]) -> str:
    parts = []
    for item in items:
        content = item.get("content")
        if item.get("type") == "message" and isinstance(content, list):
            parts += [
                str(p.get("text", ""))
                for p in content
                if isinstance(p, dict) and p.get("type") == "output_text"
            ]
    return "".join(parts)


def _add_usage(total: Usage, body: JsonObject) -> None:
    usage = body.get("usage")
    if not isinstance(usage, dict):
        return
    inp, out = usage.get("input_tokens_details"), usage.get("output_tokens_details")
    total["input_tokens"] += int(usage.get("input_tokens") or 0)
    total["output_tokens"] += int(usage.get("output_tokens") or 0)
    total["cached_tokens"] += int((inp.get("cached_tokens") if isinstance(inp, dict) else 0) or 0)
    total["reasoning_tokens"] += int((out.get("reasoning_tokens") if isinstance(out, dict) else 0) or 0)


async def run_sheet(
    pdf: Path,
    *,
    run_id: str,
    sheet_id: str,
    motor_type_fallback: Literal["AC", "unknown"] | None,
) -> SheetResult:
    """Run the agent on one sheet inside an `ember.session`. BudgetStop propagates; other failures → error."""
    started = time.monotonic()
    packet = intake.packet_text(pdf)
    sheet_sha = intake.sha256(pdf)
    inputs: list[object] = [{"role": "user", "content": [
        {"type": "input_text", "text": config.PACKET_TEXT_PREFIX + packet},
        {"type": "input_text", "text": USER_TASK},
    ]}]  # fmt: skip
    usage: Usage = {"input_tokens": 0, "cached_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0}
    calls: list[ToolCall] = []
    raw: str | None = None
    error: str | None = None
    turns = 0
    for turn in range(config.MAX_TOOL_TURNS + 1):
        turns = turn + 1
        if turn == config.MAX_TOOL_TURNS:
            inputs.append({"role": "user", "content": [{"type": "input_text", "text": STOP_TOOLS}]})
        try:
            body = await ember.call(
                request_body(inputs),
                purpose="agent",
                run_id=run_id,
                sheet_id=sheet_id,
                turn=turn,
                sheet_sha=sheet_sha,
            )
        except EmberError as exc:
            error = str(exc)
            log.warning(
                "sheet %s: Ember call failed on turn %d: %s",
                sheet_id,
                turn,
                exc,
                extra={"sheet_id": sheet_id, "event": "sheet_api_error"},
            )
            break
        _add_usage(usage, body)
        items = _items(body)
        function_calls = [i for i in items if i.get("type") == "function_call"]
        if not function_calls:
            raw = _message_text(items)
            break
        images: list[tuple[int, str]] = []
        for fc in function_calls:
            name, call_id = str(fc.get("name", "")), str(fc.get("call_id", ""))
            arguments = str(fc.get("arguments") or "{}")
            inputs.append({"type": "function_call", "call_id": call_id, "name": name, "arguments": arguments})
            try:
                args = json.loads(arguments)
            except json.JSONDecodeError:
                args = {}
            args = args if isinstance(args, dict) else {}
            t0 = time.monotonic()
            output, note, image = run_tool(
                name, args, packet=packet, pdf=pdf, motor_type_fallback=motor_type_fallback
            )
            if image is not None:
                images.append(image)
            inputs.append({"type": "function_call_output", "call_id": call_id, "output": output})
            calls.append(
                {
                    "turn": turn,
                    "tool": name,
                    "args": args,
                    "result": output,
                    "note": note,
                    "ms": round((time.monotonic() - t0) * 1000),
                }
            )
        for page, b64 in images:
            inputs.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_file",
                            "filename": f"{sheet_id}_page{page}.pdf",
                            "file_data": f"data:application/pdf;base64,{b64}",
                        }
                    ],
                }
            )
    final: AgentFinal | None = None
    if raw is not None:
        try:
            final = parse_final(raw)
        except SchemaError as exc:
            error = str(exc)
    elif error is None:
        error = f"no final answer after {turns} turns"
    session = ember.current_session()
    result = SheetResult(
        status="done" if final is not None else "error",
        final=final,
        raw=raw,
        tool_calls=calls,
        usage=usage,
        cost_usd=round(session.cost_for(sheet_id), 6),
        seconds=round(time.monotonic() - started, 1),
        turns=turns,
        error=error,
    )
    log.info(
        "sheet %s %s: %d turns, %d tool calls, $%.5f",
        sheet_id,
        result.status,
        turns,
        len(calls),
        result.cost_usd,
        extra={"sheet_id": sheet_id, "event": "sheet_done"},
    )
    return result
