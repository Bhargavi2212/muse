"""One Ember agent on one datasheet (04-TRD §2.1-2.3): request loop → SheetResult.

Loop ported from research/phase0/agent_phase0.py `run_sheet`: send the packet; for every function_call run the
tool, echo the call and its output back; page images go in one user message after that turn's outputs; at most
MAX_TOOL_TURNS tool turns, then one "stop using tools" turn. The final message must be valid schema agent-v3.
One sheet's failure is a status=error result with its trace kept (07 §4): API errors, a bad final answer, and
any unexpected exception (logged with its traceback). BudgetStop, ConfigError (e.g. the ledger can't be
written) and cancellation propagate: they stop the run, not just the sheet.
`turns` = API calls made for the sheet (Phase 0 counted distinct tool turns + 1; they differ only when no
final answer arrives after the stop turn).
"""

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, cast

import jsonschema

from backlog import config, ember, explain_prompt, intake, pages
from backlog.errors import BudgetStop, ConfigError, EmberError, SchemaError
from backlog.models import AgentFinal, ExplainResult, SheetResult, ToolCall, Usage
from backlog.prompt import build_instructions
from backlog.score import page_check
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


@dataclass
class _State:
    """What one sheet's conversation has produced so far (kept even if it fails part-way)."""

    usage: Usage = field(
        default_factory=lambda: Usage(input_tokens=0, cached_tokens=0, output_tokens=0, reasoning_tokens=0)
    )
    calls: list[ToolCall] = field(default_factory=list)
    raw: str | None = None
    error: str | None = None
    turns: int = 0


OnToolCall = Callable[[ToolCall], None]


def _notify(hook: OnToolCall | None, call: ToolCall, sheet_id: str) -> None:
    if hook is None:
        return
    try:
        hook(call)
    except Exception:
        log.exception(
            "sheet %s: on_tool_call failed", sheet_id, extra={"sheet_id": sheet_id, "event": "hook_error"}
        )


async def _converse(
    pdf: Path,
    *,
    run_id: str,
    sheet_id: str,
    motor_type_fallback: Literal["AC", "unknown"] | None,
    state: _State,
    on_tool_call: OnToolCall | None = None,
) -> None:
    """The TRD §2.1 loop; fills `state`. EmberError ends it with state.error; anything else propagates."""
    with pages.PDFIUM_LOCK:  # intake's agent-v4.1 path uses pdfium, which isn't thread-safe (Phase 3 U4)
        packet = intake.packet_text(pdf)
    sheet_sha = intake.sha256(pdf)
    inputs: list[object] = [{"role": "user", "content": [
        {"type": "input_text", "text": config.PACKET_TEXT_PREFIX + packet},
        {"type": "input_text", "text": USER_TASK},
    ]}]  # fmt: skip
    for turn in range(config.MAX_TOOL_TURNS + 1):
        state.turns = turn + 1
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
            state.error = str(exc)
            log.warning(
                "sheet %s: Ember call failed on turn %d: %s",
                sheet_id,
                turn,
                exc,
                extra={"sheet_id": sheet_id, "event": "sheet_api_error"},
            )
            break
        _add_usage(state.usage, body)
        items = _items(body)
        function_calls = [i for i in items if i.get("type") == "function_call"]
        if not function_calls:
            state.raw = _message_text(items)
            break
        images: list[tuple[int, str]] = []
        for fc in function_calls:
            name, call_id = str(fc.get("name", "")), str(fc.get("call_id", ""))
            raw_args = fc.get("arguments", "{}")  # echoed back exactly as Ember sent it (Phase 0)
            inputs.append({"type": "function_call", "call_id": call_id, "name": name, "arguments": raw_args})
            try:
                args = json.loads(str(raw_args or "{}"))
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
            call: ToolCall = {
                "turn": turn,
                "tool": name,
                "args": args,
                "result": output,
                "note": note,
                "ms": round((time.monotonic() - t0) * 1000),
            }
            state.calls.append(call)
            _notify(on_tool_call, call, sheet_id)
        for page, b64 in images:
            inputs.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_file",
                            "filename": f"{pdf.stem}_page{page}.pdf",
                            "file_data": f"data:application/pdf;base64,{b64}",
                        }
                    ],
                }
            )


async def run_sheet(
    pdf: Path,
    *,
    run_id: str,
    sheet_id: str,
    motor_type_fallback: Literal["AC", "unknown"] | None,
    on_tool_call: OnToolCall | None = None,
) -> SheetResult:
    """Run the agent on one sheet in an `ember.session`. BudgetStop/ConfigError propagate; else → error.

    `on_tool_call(call)` runs after each tool (Phase 2 U4: live `tool_call` events); it never changes what
    Ember is sent, and an exception in it is logged, not raised (events are a view, not the result).
    """
    started = time.monotonic()
    state = _State()
    try:
        await _converse(
            pdf,
            run_id=run_id,
            sheet_id=sheet_id,
            motor_type_fallback=motor_type_fallback,
            state=state,
            on_tool_call=on_tool_call,
        )
    except (BudgetStop, ConfigError):  # run-level: the budget stop, or the ledger/config is broken
        raise
    except Exception as exc:  # 07 §4: one sheet's failure never stops a run; recorded with its traceback
        log.exception(
            "sheet %s: unexpected %s",
            sheet_id,
            type(exc).__name__,
            extra={"sheet_id": sheet_id, "event": "sheet_crash"},
        )
        state.raw, state.error = None, f"unexpected {type(exc).__name__}: {exc}"
    final: AgentFinal | None = None
    if state.raw is not None:
        try:
            final = parse_final(state.raw)
        except SchemaError as exc:
            state.error = str(exc)
    elif state.error is None:
        state.error = f"no final answer after {state.turns} turns"
    result = SheetResult(
        status="done" if final is not None else "error",
        final=final,
        raw=state.raw,
        tool_calls=state.calls,
        usage=state.usage,
        cost_usd=round(ember.current_session().cost_for(sheet_id), 6),
        seconds=round(time.monotonic() - started, 1),
        turns=state.turns,
        error=state.error,
    )
    log.info(
        "sheet %s %s: %d turns, %d tool calls, $%.5f",
        sheet_id,
        result.status,
        result.turns,
        len(result.tool_calls),
        result.cost_usd,
        extra={"sheet_id": sheet_id, "event": "sheet_done"},
    )
    return result


# --- F12: why a register mismatch (TRD §2.7 explain-v1, Phase 4 U9) ----------------------------------------
EXPLAIN_MAX_OUTPUT_TOKENS = 1000  # two sentences + an enum (ember.worst_case_cost still assumes 8000)
EXPLAIN_CACHE_KEY = "backlog-explain-v1"


def explain_request_body(user_text: str) -> JsonObject:
    """One call, no tools, effort minimal, strict json_schema (TRD §2.7)."""
    return {
        "model": config.MODEL,
        "instructions": explain_prompt.EXPLAIN_INSTRUCTIONS,
        "store": False,
        "reasoning": {"effort": "minimal"},
        "max_output_tokens": EXPLAIN_MAX_OUTPUT_TOKENS,
        "prompt_cache_key": EXPLAIN_CACHE_KEY,
        "text": {"format": {"type": "json_schema", "name": explain_prompt.EXPLAIN_SCHEMA_NAME,
                            "schema": explain_prompt.EXPLAIN_SCHEMA, "strict": True}},
        "input": [{"role": "user", "content": [{"type": "input_text", "text": user_text}]}],
    }  # fmt: skip


def parse_explanation(text: str, *, sheet_value: str, page_texts: list[str]) -> ExplainResult:
    """Ember's answer → ExplainResult, or SchemaError. Verified only if the cited page exists and prints the
    sheet's value (score.page_check, the TRD §7 rule); a blank sheet value can't be verified."""
    try:
        data = json.loads(text)
        jsonschema.validate(data, explain_prompt.EXPLAIN_SCHEMA)
    except json.JSONDecodeError as exc:
        raise SchemaError(f"explanation is not JSON ({exc.msg})") from exc
    except jsonschema.ValidationError as exc:
        raise SchemaError(f"explanation fails schema explain-v1: {exc.message}") from exc
    page = int(data["page"])
    verified = page_check(sheet_value, page, page_texts, from_image=False) is True
    return ExplainResult(
        reason=str(data["likely_reason"]),
        text=str(data["explanation"]).strip(),
        page=page,
        verified=verified,
        version=explain_prompt.explain_version_tag(),
    )


async def explain_mismatch(
    *,
    run_id: str,
    flag_id: int,
    field: str,
    sheet_value: str,
    sheet_page: int,
    register_value: str,
    register_source: str,
    pdf: Path,
    max_usd: float,
) -> ExplainResult:
    """One Ember call (through ember.call: budget check before, ledger line after) for one register_mismatch
    flag. BudgetStop, ConfigError and EmberError propagate: the command decides what stops."""
    with pages.PDFIUM_LOCK:
        packet = intake.packet_text(pdf)
    user_text = explain_prompt.explain_input(
        field=field,
        sheet_value=sheet_value,
        sheet_page=sheet_page,
        register_value=register_value,
        register_source=register_source,
        packet=packet,
    )
    payload = explain_request_body(user_text)
    if ember.worst_case_cost(payload) > max_usd:  # the command's own stop ($0.25, TRD §2.7), before the call
        raise BudgetStop(
            f"the next call could cost ${ember.worst_case_cost(payload):.4f}; ${max_usd:.4f} left"
        )
    body = await ember.call(
        payload,
        purpose="register_explain",
        run_id=run_id,
        sheet_id=f"flag-{flag_id}",
        turn=0,
        sheet_sha=intake.sha256(pdf),
    )
    return parse_explanation(
        _message_text(_items(body)), sheet_value=sheet_value, page_texts=intake.page_texts(packet)
    )
