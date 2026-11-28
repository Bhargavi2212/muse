"""The agent's three tools and their JSON definitions (04-TRD §2.2), plus the chip notes (TRD §3).

Ported from research/phase0/agent_phase0.py. Changes for agent-v3 (TRD §2.2-2.4): run_physics_check also
takes `motor_type` (one sentence added to its description); notes use the TRD §3 chip strings. The text
returned to Ember is unchanged from Phase 0.
"""

import json
import logging
from pathlib import Path
from typing import Any, Literal

from backlog.intake import PAGE_HEADER, page_pdf_b64
from backlog.models import MotorType
from backlog.physics import physics_check

log = logging.getLogger(__name__)

FIELDS = [
    "catalog_number", "rated_power_hp", "voltage_v", "frequency_hz", "full_load_current_a", "rated_speed_rpm",
    "number_of_poles", "frame", "enclosure", "efficiency_full_load_pct", "insulation_class", "service_factor",
    "power_factor_pct", "phase", "nema_design_code",
]  # fmt: skip
SEARCH_MAX_LINES = 15
SEARCH_LINE_CHARS = 200
NO_HITS = "no lines contain that text"
MOTOR_TYPE_SENTENCE = "motor_type: AC or DC as the sheet states it, or empty if it doesn't say."

ToolDef = dict[str, Any]
TOOLS: list[ToolDef] = [
    {
        "type": "function",
        "name": "run_physics_check",
        "description": "Run engineering checks on draft motor values: "
        "rated speed vs synchronous speed (120*f/poles), "
        "power balance (output HP vs sqrt(3)*V*I*PF*efficiency), "
        "current falls as voltage rises, and valid ranges. "
        "Pass values as strings, exactly as in your draft (multiple ratings separated by ' / ', "
        "frequency groups by ' // '). " + MOTOR_TYPE_SENTENCE,
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "required": [*FIELDS, "motor_type"],
            "properties": {f: {"type": "string"} for f in [*FIELDS, "motor_type"]},
        },
    },
    {
        "type": "function",
        "name": "search_document",
        "description": "Return every line of this datasheet packet that contains the query text "
        "(case-insensitive), with its page number.",
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "required": ["query"],
            "properties": {"query": {"type": "string"}},
        },
    },
    {
        "type": "function",
        "name": "get_page_image",
        "description": "Attach one page of the original PDF so you can look at it directly "
        "(tables, nameplate drawings, columns). Pages are numbered from 1.",
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "required": ["page"],
            "properties": {"page": {"type": "integer"}},
        },
    },
]

PageImage = tuple[int, str]  # (page number, base64 single-page PDF)
ToolOutput = tuple[str, str, PageImage | None]  # (text for Ember, chip note, image to attach)


def resolve_motor_type(given: str, fallback: Literal["AC", "unknown"] | None) -> MotorType:
    """Ember's motor_type wins if AC or DC; else the manifest fallback; no entry → unknown (TRD §2.3, Q2)."""
    value = given.strip().upper()
    if value in ("AC", "DC"):
        return "AC" if value == "AC" else "DC"
    return fallback or "unknown"


def search_document(packet: str, query: str) -> str:
    """Packet lines containing the query (case-insensitive) as `pN: line`, at most 15 (Phase 0, unchanged)."""
    q, hits, page = query.lower().strip(), [], 0
    for line in packet.splitlines():
        m = PAGE_HEADER.match(line)
        if m:
            page = int(m.group(1))
            continue
        if q and q in line.lower():
            hits.append(f"p{page}: {line[:SEARCH_LINE_CHARS]}")
    if not hits:
        return NO_HITS
    more = f"\n... {len(hits) - SEARCH_MAX_LINES} more" if len(hits) > SEARCH_MAX_LINES else ""
    return "\n".join(hits[:SEARCH_MAX_LINES]) + more


def _hit_count(packet: str, query: str) -> int:
    """All matching lines for the chip (TRD §3); Phase 0 counted output lines, so >15 hits showed 16."""
    q = query.lower().strip()
    return sum(1 for ln in packet.splitlines() if q and not ln.startswith("=== PAGE ") and q in ln.lower())


def run_tool(
    name: str,
    args: dict[str, Any],
    *,
    packet: str,
    pdf: Path,
    motor_type_fallback: Literal["AC", "unknown"] | None,
) -> ToolOutput:
    """Run one function call from Ember. Unknown tools get 'unknown tool' (Phase 0 behaviour)."""
    if name == "run_physics_check":
        motor_type = resolve_motor_type(str(args.get("motor_type", "")), motor_type_fallback)
        results = physics_check(args, motor_type)
        not_passed = [f"{r['check']}:{r['result']}" for r in results if r["result"] in ("FAIL", "REVIEW")]
        note = (
            f"check: {len(not_passed)} not passed [{', '.join(not_passed)}]"
            if not_passed
            else "check: all pass"
        )
        return json.dumps(results), note, None
    if name == "search_document":
        query = str(args.get("query", ""))
        return search_document(packet, query), f"search '{query}' → {_hit_count(packet, query)} lines", None
    if name == "get_page_image":
        raw_page = args.get("page")  # chip shows the argument as given, like Phase 0
        try:
            page = int(args.get("page", 0) or 0)
        except (TypeError, ValueError):
            log.warning("get_page_image got a non-integer page: %r", args.get("page"))
            page = 0
        b64, n = page_pdf_b64(pdf, page)
        if b64 is None:
            return f"No such page. The packet has {n} pages.", f"page {raw_page}", None
        return f"Page {page} of {n} is attached in the next message.", f"page {raw_page}", (page, b64)
    log.warning("Ember called an unknown tool: %s", name)
    return "unknown tool", "unknown tool", None
