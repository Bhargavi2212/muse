"""F12 register-mismatch explanation, prompt "explain-v1" (04-TRD §2.7; Phase 4 U9).

Its own module, not prompt.py: prompt.py is a frozen file (commands.FROZEN_FILES, agent-v4.1), and a change
there would refuse every later agent run. Changing anything here changes measured behaviour: new
EXPLAIN_VERSION, and an explain run made with another text can't be resumed (its hash is stored per flag).
"""

import hashlib
import json

EXPLAIN_VERSION = "explain-v1"
EXPLAIN_REASONS = (
    "sheet_revision",
    "register_entry_error",
    "different_rating_printed",
    "unit_or_format",
    "unclear",
)
EXPLAIN_INSTRUCTIONS = (
    "A motor datasheet and a plant's parts register disagree on one rated value. You get the field, the "
    "value the sheet prints and the page it was read from, the register's value and where the register "
    "value comes from, and the sheet's text page by page ('=== PAGE N ==='). Say why they most likely "
    "differ, using only that text.\n"
    "likely_reason:\n"
    "- sheet_revision: the sheet reads like a different revision of the product data than the register "
    "(a changed rating or efficiency, a new design), and nothing on the sheet shows the register's value.\n"
    "- register_entry_error: the sheet is clear and consistent about its value, and the register's value "
    "looks mistyped or copied from another product.\n"
    "- different_rating_printed: the sheet also prints the register's value, but for another rating, "
    "condition or column (another voltage or frequency, a load-table row, a test value).\n"
    "- unit_or_format: both say the same thing in different units, rounding or notation.\n"
    "- unclear: the text doesn't show which.\n"
    "explanation: at most two short sentences, naming what on the sheet shows it. "
    "page: the page number (as given) that prints the sheet's value; 0 if none does. Never guess."
)


def _closed(properties: dict[str, object]) -> dict[str, object]:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": list(properties),
        "properties": properties,
    }


EXPLAIN_SCHEMA_NAME = "register_mismatch_explain_v1"
EXPLAIN_SCHEMA: dict[str, object] = _closed({
    "likely_reason": {"type": "string", "enum": list(EXPLAIN_REASONS)},
    "explanation": {"type": "string"},
    "page": {"type": "integer"},
})  # fmt: skip


def explain_sha() -> str:
    """SHA-256 of what decides the answer: the instructions and the schema (recorded in GATES when frozen)."""
    text = EXPLAIN_INSTRUCTIONS + "\n" + json.dumps(EXPLAIN_SCHEMA, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def explain_version_tag() -> str:
    """What each explained flag stores: `explain-v1:<first 12 of the sha>` (resume refuses another one)."""
    return f"{EXPLAIN_VERSION}:{explain_sha()[:12]}"


def explain_input(
    *, field: str, sheet_value: str, sheet_page: int, register_value: str, register_source: str, packet: str
) -> str:
    """The user message: the two values with their sources, then the sheet's packet text as Ember saw it."""
    where = f"page {sheet_page}" if sheet_page > 0 else "no page given"
    return (
        f"Field: {field}\n"
        f"Sheet value: {sheet_value or '(blank)'} ({where})\n"
        f"Register value: {register_value or '(blank)'} (source: {register_source})\n\n"
        f"Sheet text:\n{packet}"
    )
