"""cost-summary (Phase 4 U8): eval/cost.md totals from the ledger; $/sheet counts the agent's calls only."""

from backlog.evals import cost_summary as cs

USAGE = {
    "input_tokens": 100,
    "input_tokens_details": {"cached_tokens": 60},
    "output_tokens": 10,
    "output_tokens_details": {"reasoning_tokens": 4},
}
ROWS = [
    {"kind": "opening_balance", "cost_usd": 0.1576},
    {"kind": "api_call", "cost_usd": 0.002, "usage": USAGE, "purpose": "agent", "run_id": "full-x"},
    {
        "kind": "api_call",
        "cost_usd": 0.002,
        "usage": {},
        "purpose": "agent",
        "run_id": "full-x",
        "assumed_billed": True,
    },
    {
        "kind": "api_call",
        "cost_usd": 0.001,
        "usage": USAGE,
        "purpose": "register_explain",
        "run_id": "full-x",
    },
]


def test_totals_per_run_and_purpose() -> None:
    s = cs.summarise(ROWS)
    assert (s["calls"], s["assumed"], round(s["spend"], 4), s["tokens"]) == (3, 1, 0.005, [200, 120, 20, 8])
    assert s["runs"][("full-x", "agent")]["usd"] == 0.004 and ("full-x", "register_explain") in s["runs"]


def test_markdown_per_sheet_uses_the_agent_calls_only() -> None:
    out = cs.markdown(cs.summarise(ROWS), "full-x", 2)
    assert (
        "**Project total: $0.1626**" in out
        and "3 Ember attempts, 1 of them assumed billed, of which 0 were HTTP 401" in out
    )
    assert "$0.0040 for 2 sheets = $0.00200/sheet = $2.00 per 1,000 sheets" in out  # not the explain call
    assert "cached share of input tokens 60.0%" in out
