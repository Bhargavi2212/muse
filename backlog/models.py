"""Shared types for Phase 1 (07 §1.1, §3): JSON shapes as TypedDicts, value objects as frozen dataclasses.

Shapes follow 04-TRD §2.3 (agent output) and 05-BACKEND-SCHEMA (api_calls, tool_calls). Later phases add
their own types here; the pydantic API models (Phase 3) are at the end.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field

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


CallOutcome = Literal["ok", "retry", "hang", "error"]


class CallStats(TypedDict):
    """How one API attempt went (Phase 3 U3): ember.py reports it; the runner turns it into notices."""

    sheet_id: str | None
    latency_s: float
    outcome: CallOutcome
    wait_s: float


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
class Selection:
    """What a new run would process, and how it was chosen (printed before y/N; Phase 2 U8)."""

    corpus: str
    refs: list[SheetRef]
    missing: list[str]
    check_motor: bool
    trial: str


class ExplainResult(TypedDict):
    """One F12 explanation of a register_mismatch (TRD §2.7, Phase 4 U9), as stored on the flag."""

    reason: str  # one of explain_prompt.EXPLAIN_REASONS
    text: str
    page: int
    verified: bool  # the page exists and prints the sheet's value (score.page_check)
    version: str  # explain_prompt.explain_version_tag()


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


# --- API response models (Phase 3 U2; 07 §8: one place; /openapi.json → web/src/types/api.ts) ---------------
# Plain-language cause labels (Phase 3 plan U2), used by the API and copied by name in the web app.
CAUSE_LABELS: dict[str, str] = {
    "perf_header_enclosure": "Performance-page header disagrees",
    "printed_zero": "Rating printed as 0",
    "nameplate_vs_spec": "Nameplate vs spec page",
    "sync_speed": "Rated speed = synchronous speed",
    "enclosure_naming": "Same enclosure, different code",
    "register_partial": "Sheet prints more ratings than the register",
    "other": "Other",
    "not_applicable": "Doesn't apply to this motor (DC poles)",
    "rounding": "Same value, rounded",
    "formatting": "Same value, different formatting",
    "partial": "One page prints more ratings",
    "unit_kw": "Power printed in kW",
    "wrong_branch": "Checked with the wrong motor type",
}


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FieldOut(ApiModel):
    field: str
    value_raw: str
    value_norm: str
    unit: str
    page: int
    state: FieldState
    from_image: bool
    judgement: bool
    register_value: str | None
    page_check: bool | None


class EmberOriginal(ApiModel):
    """What Ember returned for a flag a code filter turned into info (flag_filters: type, cause, detail)."""

    type: str
    cause: str
    cause_label: str
    detail: str


class FlagOut(ApiModel):
    id: int
    field: str
    type: StoredFlagType
    cause: StoredFlagCause
    cause_label: str
    status: FlagStatus
    source: FlagSource
    detail: str
    chosen_value: str
    chosen_page: int
    other_value: str
    other_page: int
    resolved_at: str | None
    value_before: str | None
    value_after: str | None
    info_category: str | None  # an info flag's trail group (plan D7); None for a queued one
    ember_original: EmberOriginal | None  # set when a code filter changed Ember's flag


class ToolCallOut(ApiModel):
    id: int
    turn: int
    tool: str
    args: dict[str, Any]
    result: Any
    note: str
    ms: int | None


class Rect(ApiModel):
    """A highlight box on a page render: page-relative 0-1, origin top-left (Phase 3 U4)."""

    x0: float
    y0: float
    x1: float
    y1: float


class CheckOut(ApiModel):
    """One physics check as the tool returned it to Ember (GATES Nov 29: shown beside Ember's text)."""

    check: str
    result: str
    detail: str


class TrailChip(ApiModel):
    """Agent trail (plan D7): tool calls in order, one chip per queued flag, info flags grouped by type."""

    kind: Literal["tool", "queued", "info"]
    label: str
    type: str | None = None
    field: str | None = None
    count: int = 1


class Cell(ApiModel):
    value: str
    state: FieldState


class FeedRow(ApiModel):
    """A Live run row (spec §2): SheetRow + the table's six values + the agent trail."""

    id: int
    catalog: str
    status: StoredSheetStatus
    motor_type: str | None
    n_flags_queued: int
    n_tool_calls: int
    cost_usd: float | None
    seconds: float | None
    error: str | None
    values: dict[str, Cell]
    trail: list[TrailChip]


class SheetsPage(ApiModel):
    rows: list[FeedRow]
    next_cursor: str | None


class SheetOut(ApiModel):
    id: int
    run_id: str
    catalog_file: str
    catalog_extracted: str | None
    vendor: str
    description: str | None
    pages: int | None
    has_text: bool | None
    text_source: Literal["layout", "rebuilt", "image_only"] | None
    source_url: str | None
    motor_type: MotorType | None
    motor_type_source: Literal["ember", "manifest"] | None
    explosion_proof: bool | None
    status: StoredSheetStatus
    turns: int | None
    n_tool_calls: int | None
    input_tokens: int | None
    cached_tokens: int | None
    output_tokens: int | None
    reasoning_tokens: int | None
    cost_usd: float | None
    seconds: float | None
    error: str | None


class SheetDetail(ApiModel):
    sheet: SheetOut
    fields: list[FieldOut]
    flags: list[FlagOut]
    tool_calls: list[ToolCallOut]


class RegisterNote(ApiModel):
    """The open register_mismatch on the same sheet + field (the card's register note, plan D4)."""

    flag_id: int
    value: str
    source: str


class Revision(ApiModel):
    """A register_mismatch against an earlier run's accepted value (Phase 4 U4): the card reads
    "Before (approved <date>) → After (new sheet, page N)"."""

    run_id: str
    approved_on: str | None  # the date that run finished (YYYY-MM-DD)


class Explanation(ApiModel):
    """F12 (TRD §2.7): Ember's stored reason a register_mismatch differs. `verified` = the cited page exists
    and prints the sheet's value; otherwise the card says "unverified"."""

    reason: str
    text: str
    page: int
    verified: bool


class EnclosureMeaning(ApiModel):
    """Code-derived meaning of an enclosure code (normalise: family + explosion-proof), plan D4."""

    code: str
    family: str
    explosion_proof: bool | None


class QueueItem(ApiModel):
    """One queue card (plan D3): open queued flags with the same sheet, field, type and value pair."""

    key: str
    flag_ids: list[int]
    sheet_id: int
    catalog: str
    description: str | None
    pages: int | None
    field: str
    type: StoredFlagType
    cause: StoredFlagCause
    cause_label: str
    chosen_value: str
    chosen_pages: list[int]
    other_value: str
    other_pages: list[int]
    details: list[str]
    register_note: RegisterNote | None
    meanings: list[EnclosureMeaning]
    checks: list[CheckOut]
    revision: Revision | None = None
    explanation: Explanation | None = None


class AppliedPattern(ApiModel):
    """The latest pattern action on a cause that isn't undone (Phase 4 U3): "applied to N · Undo"."""

    bulk_id: str
    n_items: int
    n_flags: int
    undoable: bool  # false once something touched one of its fields since (the line then has no Undo)


class QueueCause(ApiModel):
    cause: StoredFlagCause
    label: str
    n_items: int
    sheets_with_cause: int
    sheets_in_run: int
    items: list[QueueItem]
    applied: AppliedPattern | None = None


class PatternIn(ApiModel):
    """`POST /patterns/resolve`: every open card of one pattern (type + cause) of a run, one action."""

    run: str
    type: StoredFlagType
    cause: StoredFlagCause
    action: Literal["accept", "other", "not_in_doc"]


class PatternOut(ApiModel):
    bulk_id: str
    n_items: int
    n_flags: int


class UndoIn(ApiModel):
    bulk_id: str


class UndoOut(ApiModel):
    bulk_id: str
    n_flags: int


class QueueGroup(ApiModel):
    type: StoredFlagType
    n_items: int
    causes: list[QueueCause]


class QueueOut(ApiModel):
    run_id: str
    n_items: int
    groups: list[QueueGroup]


class FlagCount(ApiModel):
    type: StoredFlagType
    cause: StoredFlagCause
    status: FlagStatus
    n: int


class RunOut(ApiModel):
    id: str
    corpus: str
    prompt_version: str
    effort: str
    commit_hash: str
    status: RunStatus
    started_at: str
    finished_at: str | None
    n_found: int
    n_sheets: int
    by_status: dict[str, int]
    spent_usd: float
    per_sheet_usd: float
    cached_share: float
    avg_seconds: float
    n_tool_calls: int
    flags: list[FlagCount]
    commits: dict[str, Any]


class BudgetOut(ApiModel):
    spent_usd: float
    stop_usd: float
    left_usd: float


class CorpusOut(ApiModel):
    name: str
    label: str
    n_sheets: int
    description: str


class EstimateIn(ApiModel):
    """A corpus (baldor, dev) or a local folder path (plan D5), optionally a trial of N sheets."""

    corpus: Literal["baldor", "dev", "xvendor"] | None = None
    folder: str | None = None
    trial_n: int | None = None


class EstimateOut(ApiModel):
    """The Start screen's "Before you start" panel: `backlog run`'s numbers + text-layer counts."""

    run_id: str
    found: int
    ac_list: int
    dc_or_unclear: int
    in_no_manifest: int
    duplicates: int
    unsupported: int
    missing: int
    register_matched: int
    with_text: int
    without_text: int
    n_sheets: int
    est_usd: float  # n_sheets * usd_per_sheet * margin
    usd_per_sheet: float
    margin: float
    left_usd: float
    over_budget: bool
    blocked: str | None = None  # why a start would be refused now (dirty tree, frozen files, a run or lock)


class StartIn(EstimateIn):
    concurrency: int = Field(default=32, ge=1, le=64)  # config.CONCURRENCY; 0 would never start a sheet


class RunActionOut(ApiModel):
    run_id: str
    message: str


class CheckUploadOut(ApiModel):
    """Check a new datasheet (Phase 4 U11), before anything is sent to Ember: the file as saved, the records
    it will be compared with, and the estimate: the sheet plus one explanation (each further difference Ember
    explains adds about $0.002)."""

    upload_id: str
    file_name: str
    pages: int
    records: str
    est_usd: float
    left_usd: float


class CheckDecideIn(ApiModel):
    """Keep mine (the records' value), take the new value (the sheet's), or type the right one."""

    flag_id: int
    choice: Literal["keep", "take", "edit"]
    value: str | None = None


class CheckResultOut(ApiModel):
    """The check's result (U11): the run's one sheet compared with your records."""

    run_id: str
    status: str
    records: str
    sheet_id: int | None = None
    catalog: str | None = None
    ratings_read: int = 0
    same: list[str] = []  # fields whose value matches your records
    differences: list["QueueItem"] = []  # open "disagrees with your records" cards, with Ember's reason
    others: list["QueueItem"] = []  # the sheet's own disagreements and failed checks
    decided: list["CheckDecision"] = []  # differences already decided here


class CheckDecision(ApiModel):
    flag_id: int
    field: str
    choice: str
    value: str


class ResolveIn(ApiModel):
    action: ResolveAction
    value: str | None = None


class ResolveOut(ApiModel):
    """The queue item's flags, all resolved (plan D3), and the field's value now."""

    flag_ids: list[int]
    status: FlagStatus
    value_after: str


class RegisterSourceOut(ApiModel):
    """One register source loaded in the store (the Start screen's "Existing register")."""

    source: str
    rows: int
    catalogs: int


class MaximoRowOut(ApiModel):
    """One row of the run's maximo.csv, as written (TRD §4), for the Export screen's preview."""

    ASSETNUM: str
    CLASSSTRUCTUREID: str
    ASSETATTRID: str
    ALNVALUE: str
    NUMVALUE: str
    MEASUREUNITID: str


class RegisterLoadOut(ApiModel):
    source: str
    rows: int
    catalogs: int


# --- Evidence (Phase 4 U8; 02 §4.6, TRD §3 GET /evidence) ---------------------------------------------------
class EvidenceItem(ApiModel):
    """One line of Evidence: its text and the committed files every number in it comes from."""

    label: str = ""
    value: str
    sources: list[str]


class EvidenceTable(ApiModel):
    caption: str
    columns: list[str]
    rows: list[list[str]]
    source: str


class EvidenceSection(ApiModel):
    id: str
    title: str
    items: list[EvidenceItem] = []
    tables: list[EvidenceTable] = []


class EvidenceSource(ApiModel):
    path: str
    sha256: str


class EvidencePlain(ApiModel):
    """The numbers in the plain-language sentences (PHASE-4-plain-language §5), each copied from the same
    committed sources as the sections. `*_per100` are whole numbers: Ember's rounded down, the parser's
    rounded to nearest (never in Ember's favour)."""

    sealed_motors: int
    sealed_correct: int
    sealed_scored: int
    sealed_per100: int
    sealed_pct: str  # as printed, e.g. "96.1"
    sealed_baseline_pct: str  # the template parser on the same sealed keys
    xv_sheets: int
    xv_printed_per100: int
    xv_baseline_printed_per100: int
    precision_n: int
    precision_real: int
    precision_worth: int
    human_checked: int
    human_agreed: int
    full_run_usd: float
    per_1000_usd: float
    xv_contradictions_found: int
    xv_contradictions_flagged: int
    teco_unread: int


class EvidenceOut(ApiModel):
    """Everything the Evidence screen shows, read from committed files only; `sources` hashes each one."""

    repo_url: str
    plain: EvidencePlain
    sections: list[EvidenceSection]
    sources: list[EvidenceSource]
