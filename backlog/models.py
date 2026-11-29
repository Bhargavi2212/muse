"""Shared types for Phase 1 (07 §1.1, §3): JSON shapes as TypedDicts, value objects as frozen dataclasses.

Shapes follow 04-TRD §2.3 (agent output) and 05-BACKEND-SCHEMA (api_calls, tool_calls). Later phases add
their own types here (pydantic API models arrive with the API in Phase 2+).
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, TypedDict

MotorType = Literal["AC", "DC", "unknown"]
CheckOutcome = Literal["PASS", "FAIL", "REVIEW", "SKIP"]
FlagType = Literal["contradiction", "check_fail", "judgement", "image_read", "expected_variation"]
FlagCause = Literal["perf_header_enclosure", "printed_zero", "nameplate_vs_spec", "sync_speed", "other"]
SheetStatus = Literal["done", "error"]
MatchResult = Literal["ok", "missing", "wrong", "extra"]
ScoreLabel = Literal["ok", "missing", "wrong", "doc_vs_db", "extra_in_doc"]
Purpose = Literal["agent", "register_explain", "other"]
# Stored flags (05 §1): Ember's types/causes plus the code-made ones (TRD §2.5); Ember's schema keeps its own.
StoredFlagType = Literal[
    "contradiction", "register_mismatch", "check_fail", "judgement", "image_read", "expected_variation"
]
StoredFlagCause = Literal[
    "perf_header_enclosure",
    "printed_zero",
    "nameplate_vs_spec",
    "sync_speed",
    "enclosure_naming",
    "register_partial",
    "other",
    # flag filters (Bhargavi, Nov 29): Ember flags downgraded to info by code
    "not_applicable",
    "rounding",
    "formatting",
    "partial",
    "unit_kw",
    "wrong_branch",
]
FlagSource = Literal["ember", "code"]
FlagStatus = Literal["open", "accepted", "other", "edited", "not_in_doc", "info"]
ResolveAction = Literal["accept", "other", "edit", "not_in_doc"]
RunStatus = Literal["running", "paused", "paused_budget", "done", "failed"]
StoredSheetStatus = Literal["queued", "running", "retrying", "done", "error", "unsupported", "duplicate"]
FieldState = Literal["accepted", "flagged", "blank"]


class CheckResult(TypedDict):
    """One physics/range check outcome (TRD §2.2)."""

    check: str
    result: CheckOutcome
    detail: str


class FieldValue(TypedDict):
    """A value as printed and the page it was read from; "" and 0 when not printed (TRD §2.3)."""

    value: str
    page: int


class MotorTypeValue(TypedDict):
    """Ember's motor type as the sheet states it (TRD §2.3)."""

    value: Literal["AC", "DC", ""]
    page: int


class Flag(TypedDict):
    """One finding on one field, as Ember returns it (TRD §2.3)."""

    type: FlagType
    cause: FlagCause
    field: str
    detail: str
    chosen_value: str
    chosen_page: int
    other_value: str
    other_page: int


class AgentFinal(TypedDict):
    """Ember's final answer for a sheet, valid against schema agent-v3 (TRD §2.3)."""

    motor_type: MotorTypeValue
    fields: dict[str, FieldValue]
    flags: list[Flag]


class ToolCall(TypedDict):
    """One tool call in the agent timeline (05 tool_calls; note = the chip text, TRD §3)."""

    turn: int
    tool: str
    args: dict[str, object]
    result: str
    note: str
    ms: int


class Usage(TypedDict):
    """Token totals for a sheet (summed over turns)."""

    input_tokens: int
    cached_tokens: int
    output_tokens: int
    reasoning_tokens: int


class ApiCallRow(TypedDict):
    """One API call as written to the ledger and api_calls (05 §1, §3)."""

    ts: str
    cost_usd: float
    usage: dict[str, object]
    purpose: Purpose
    run_id: str | None
    sheet_id: str | None
    turn: int | None
    http_status: int | str
    assumed_billed: bool
    trace_ref: str


class CodeFlag(TypedDict):
    """A flag made by code (register compare, motor-type check), source "code" (TRD §2.3, §2.5)."""

    type: StoredFlagType
    cause: StoredFlagCause
    field: str
    detail: str
    chosen_value: str
    chosen_page: int
    other_value: str
    other_page: int


class FieldRow(TypedDict):
    """One stored field (05 fields) before its state is set; the store derives `state` (05 §1)."""

    field: str
    value_raw: str
    value_norm: str
    unit: str
    page: int
    from_image: bool
    judgement: bool
    register_value: str | None
    page_check: bool | None


class RegisterRow(TypedDict):
    """One register value for a catalog (05 register; TRD §2.6)."""

    catalog: str
    field: str
    value: str
    source: str


@dataclass(frozen=True)
class PdfInfo:
    """Intake facts about one PDF (07 §2.1)."""

    pages: int
    has_text: bool
    sha256: str


@dataclass(frozen=True)
class SheetRef:
    """One PDF a run will process (07 §2.1 runner.run): its file, catalog and manifest motor-type fallback.

    `motor_type_fallback` (TRD §2.3): "AC" (AC manifest), "unknown" (DC-or-unclear manifest), None (neither).
    """

    catalog: str
    pdf: Path
    motor_type_fallback: Literal["AC", "unknown"] | None

    @property
    def on_dc_list(self) -> bool:
        """In the DC-or-unclear manifest (trial selection's DC pool, plan U3)."""
        return self.motor_type_fallback == "unknown"


@dataclass(frozen=True)
class SheetResult:
    """Everything one agent run on one sheet produced (07 §2.1 agent.run_sheet)."""

    status: SheetStatus
    final: AgentFinal | None
    raw: str | None
    tool_calls: list[ToolCall]
    usage: Usage
    cost_usd: float
    seconds: float
    turns: int
    error: str | None = None


@dataclass(frozen=True)
class ScoreRow:
    """One scored field: key value, Ember's value, strict result, result with the enclosure map."""

    field: str
    truth: str
    pred: str
    result: ScoreLabel
    result_mapped: MatchResult


@dataclass(frozen=True)
class SheetScore:
    """Strict score of one sheet plus what could not be scored (TRD §7, Phase 1 spec U9)."""

    rows: list[ScoreRow]
    n_key_fields: int
    unscored_fields: list[str] = field(default_factory=list)
    unknown_key_labels: list[str] = field(default_factory=list)
