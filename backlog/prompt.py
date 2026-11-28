"""Agent instructions agent-v4 (04-TRD §2.4): Phase 0's AGENT_INSTRUCTIONS with exactly six edits (v3 = 1-5).

PHASE0_AGENT_INSTRUCTIONS is the agent2 text (GATES Nov 28 §8), copied from research/phase0 piece by piece;
tests/unit/test_prompt.py checks it equals the research copy and that each edit is the TRD §2.4 text.
Changing anything here changes measured behaviour: new PROMPT_VERSION + eval-dev (CLAUDE.md §2.6).
"""

# --- Phase 0, verbatim: run_phase0 INSTRUCTIONS -> _V2 -> _V3, then the agent_phase0 block ---
_INSTRUCTIONS = (
    "You read electric motor manufacturer datasheets and return the rated nameplate data as JSON. "
    "Copy values exactly as printed, including units where printed. If a motor has several ratings "
    "(e.g. 230/460 V, two speeds, 60/50 Hz), give all of them separated by ' / '. "
    "If a value is not printed anywhere in the document, return an empty string for it. Never guess. "
    "source_page = the page number where most values were found."
)
_INSTRUCTIONS_V2 = _INSTRUCTIONS + (
    " Field rules: catalog_number = the catalog number printed in the packet header "
    "('CUSTOMER INFORMATION PACKET <catalog number>'), never the motor type code like '3416M'. "
    "rated_speed_rpm = the rated full-load speed (e.g. 1775 rpm), NOT the synchronous speed (e.g. 1800). "
    "full_load_current_a = full-load amps at each rated voltage. "
    "enclosure = the enclosure abbreviation exactly as printed (e.g. TEFC, TENV, TEAO, ODP, XPFC)."
)
_INSTRUCTIONS_V3 = _INSTRUCTIONS_V2 + (
    " When the document shows both a nameplate/rated value and a performance-test or load-table value "
    "(e.g. speed 1775 rpm on the nameplate and 1770 rpm in a test table), "
    "always give the NAMEPLATE / rated value. "
    "insulation_class is a single letter (A, B, F or H), usually printed as 'Insulation Class' or 'INS CL'."
)
PHASE0_AGENT_INSTRUCTIONS = _INSTRUCTIONS_V3 + (
    "\n\nYou are a checking agent, not just a reader. Work like this:\n"
    "1. Read the packet text and draft every field.\n"
    "2. Call run_physics_check with your draft. Always do this before answering.\n"
    "3. For every FAIL or REVIEW, decide whether you misread the sheet or the sheet itself is inconsistent. "
    "Use search_document to find other places the value is printed, or get_page_image to look at the page "
    "when the text layout is unclear (tables, columns, nameplate). "
    "Fix values you misread and re-run the check if you changed anything.\n"
    "4. Return the final JSON. flags = short notes for a human reviewer, one per item: "
    "every FAIL you could not resolve "
    "('field: printed value fails check X because ...'); "
    "every REVIEW and what you decided, citing what on the sheet decided it "
    "('rated_speed_rpm: 1800 = synchronous speed; kept, page 4 nameplate says PERMANENT MAGNET MOTOR'); "
    "every value you changed "
    "after a check or after looking at a page ('field: old -> new, why'); "
    "every value you could only read from a page image "
    "('field: read from page N image, not in text'); and every place the sheet contradicts itself. "
    "Empty list only if every check passed and nothing above happened. Do not call tools you do not need."
)

# --- The five agent-v3 edits (TRD §2.4). Edit 1 deletes the sentence with its leading space (Q11).
_INSULATION = (
    "insulation_class is a single letter (A, B, F or H), usually printed as 'Insulation Class' or 'INS CL'."
)
_STEP4_START = "4. Return the final JSON. flags = short notes for a human reviewer"

EDIT_1_DELETE = "source_page = the page number where most values were found."
EDIT_2_OLD = (
    "catalog_number = the catalog number printed in the packet header "
    "('CUSTOMER INFORMATION PACKET <catalog number>'), never the motor type code like '3416M'."
)
EDIT_2_NEW = (
    "catalog_number = the catalog number printed in the packet header "
    "('CUSTOMER INFORMATION PACKET <catalog number>') or, on other vendors' sheets, "
    "the catalog or model number; "
    "never the motor type code like '3416M'."
)
EDIT_3_APPEND = (
    "motor_type = AC or DC as the sheet states it (phase count, VAC, 'DC', armature/field ratings); "
    "empty if the sheet does not say. "
    "For every field, also give the page number where you read the value (0 if it is not printed)."
)
EDIT_4_OLD = "Call run_physics_check with your draft."
EDIT_4_NEW = "Call run_physics_check with your draft, including motor_type."
EDIT_5_STEP4 = (
    "4. Return the final JSON. flags = one entry per finding per field, each with a type and a cause:\n"
    "- contradiction: two places on the sheet print different values for the same property "
    "(not a nameplate value vs a load-table or test value). "
    "chosen_value/chosen_page = the value you keep and where; other_value/other_page = the other one. "
    "cause = perf_header_enclosure when a performance-data page header shows a different enclosure than the "
    "specifications page or nameplate; "
    "printed_zero when a rating is printed as 0 where a real value is expected "
    "(other_value '0', chosen_value = the value you used instead, e.g. from the 100% load column); "
    "nameplate_vs_spec when the nameplate and the specifications page disagree; otherwise other.\n"
    "- expected_variation: a nameplate/rated value vs a load-table or test value. Keep the nameplate value. "
    "cause = other.\n"
    "- judgement: a REVIEW you resolved by reading the sheet; "
    "detail cites the words and page that decided it. "
    "cause = sync_speed when the rated speed equals synchronous speed; otherwise other.\n"
    "- image_read: a value you could only read from a page image; chosen_page = that page. cause = other.\n"
    "- check_fail: a FAIL you could not resolve from the sheet. cause = other.\n"
    "A finding that touches two fields is two flags. "
    "Empty list only if every check passed and nothing above happened. Do not call tools you do not need."
)
# agent-v4 (Bhargavi, Nov 28; GATES): agent-v3 queued FDL3501M's load-table S.F. zeros as printed_zero.
EDIT_6_ANCHOR = "nameplate_vs_spec when the nameplate and the specifications page disagree; otherwise other."
EDIT_6_APPEND = (
    "Use printed_zero only when the rated or nameplate value itself is printed as 0; an empty or 0 cell "
    "in a load-table column (e.g. the S.F. column) is not a contradiction."
)


def _replace_once(text: str, old: str, new: str) -> str:
    count = text.count(old)
    if count != 1:
        raise ValueError(f"prompt edit target found {count} times, expected exactly once: {old[:60]!r}")
    return text.replace(old, new)


def build_instructions() -> str:
    """agent-v4 = Phase 0 AGENT_INSTRUCTIONS with the six TRD §2.4 edits, and nothing else."""
    text = _replace_once(PHASE0_AGENT_INSTRUCTIONS, " " + EDIT_1_DELETE, "")
    text = _replace_once(text, EDIT_2_OLD, EDIT_2_NEW)
    text = _replace_once(text, _INSULATION, _INSULATION + " " + EDIT_3_APPEND)
    text = _replace_once(text, EDIT_4_OLD, EDIT_4_NEW)
    step4 = text[text.index(_STEP4_START) :]
    if not step4.endswith("Do not call tools you do not need."):
        raise ValueError("step 4 is not the end of the Phase 0 instructions")
    text = _replace_once(text, step4, EDIT_5_STEP4)
    return _replace_once(text, EDIT_6_ANCHOR, EDIT_6_ANCHOR + " " + EDIT_6_APPEND)
