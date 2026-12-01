"""`backlog cost-summary`: eval/cost.md from the ledger (DATA_DIR/ledger.jsonl, never committed). $0.

The ledger has one line per billed or assumed-billed Ember attempt (backlog/ember.py, CLAUDE.md §2.3) plus the
opening balance (Phase 0 spend). This writes its totals so Evidence can cite a committed file: the project
total, per run (attempts, $, tokens by type, cached share), and for the full run $/sheet and per 1,000 sheets
(sheets from the store). Nothing here reads a key or calls the API.
"""

import json
from pathlib import Path
from typing import Any

from backlog import config
from backlog.errors import ConfigError
from backlog.store import Store

OUT = "eval/cost.md"


def read_ledger(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _tokens(usage: dict[str, Any]) -> tuple[int, int, int, int]:
    """(input, cached input, output, reasoning) from one Responses-API usage block."""
    return (
        int(usage.get("input_tokens") or 0),
        int((usage.get("input_tokens_details") or {}).get("cached_tokens") or 0),
        int(usage.get("output_tokens") or 0),
        int((usage.get("output_tokens_details") or {}).get("reasoning_tokens") or 0),
    )


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    opening = sum(float(r["cost_usd"]) for r in rows if r.get("kind") == "opening_balance")
    calls = [r for r in rows if r.get("kind") == "api_call"]
    runs: dict[tuple[str, str], dict[str, Any]] = {}
    for r in calls:  # one row per run and purpose (agent sheets vs F12 explanations)
        key = (str(r.get("run_id") or "(no run)"), str(r.get("purpose") or "?"))
        run = runs.setdefault(key, {"calls": 0, "usd": 0.0, "assumed": 0, "tok": [0, 0, 0, 0]})
        run["calls"] += 1
        run["usd"] += float(r["cost_usd"])
        run["assumed"] += bool(r.get("assumed_billed"))
        run["tok"] = [a + b for a, b in zip(run["tok"], _tokens(r.get("usage") or {}), strict=True)]
    total_tok = [sum(r["tok"][i] for r in runs.values()) for i in range(4)]
    return {
        "opening": opening,
        "calls": len(calls),
        "assumed": sum(bool(r.get("assumed_billed")) for r in calls),
        "assumed_401": sum(bool(r.get("assumed_billed")) and r.get("http_status") == 401 for r in calls),
        "spend": sum(float(r["cost_usd"]) for r in calls),
        "runs": runs,
        "tokens": total_tok,
    }


def _share(cached: int, total: int) -> str:
    return f"{cached / total:.1%}" if total else "-"


def markdown(s: dict[str, Any], full_run: str, full_sheets: int) -> str:
    inp, cached, out, reasoning = s["tokens"]
    total = s["opening"] + s["spend"]
    full = s["runs"].get((full_run, "agent"))
    lines = [
        "# Cost, from the ledger",
        "",
        "Every Ember call goes through backlog/ember.py, which writes one ledger line per billed or"
        " assumed-billed attempt (any failed attempt counts as billed, CLAUDE.md §2.3). The ledger itself"
        " (DATA_DIR/ledger.jsonl) is not committed; this file is written from it by `backlog cost-summary`.",
        "",
        f"**Project total: ${total:.4f}** (Phase 0 opening balance ${s['opening']:.4f} +"
        f" ${s['spend']:.4f} over {s['calls']:,} Ember attempts, {s['assumed']} of them assumed billed, of"
        f" which {s['assumed_401']} were HTTP 401 key errors that were probably never charged: the total is"
        " conservative)."
        " Hard stop $8.00.",
        "",
    ]
    if full is not None and full_sheets:
        per = full["usd"] / full_sheets
        f_inp, f_cached, f_out, f_reason = full["tok"]
        lines += [
            f"**Full run `{full_run}` (the agent's calls): ${full['usd']:.4f} for {full_sheets:,} sheets ="
            f" ${per:.5f}/sheet ="
            f" ${per * 1000:.2f} per 1,000 sheets**; cached share of input tokens {_share(f_cached, f_inp)}.",
            "",
            f"Full-run tokens: input {f_inp:,} (cached {f_cached:,}), output {f_out:,} (reasoning"
            f" {f_reason:,}).",
            "",
        ]
    lines += [
        f"All tokens: input {inp:,} (cached {cached:,}, {_share(cached, inp)}), output {out:,} (reasoning"
        f" {reasoning:,}).",
        "",
        "## Per run",
        "| run | purpose | attempts | assumed billed | $ | input tokens | cached | cached share | output |"
        " reasoning |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for (run_id, purpose), r in sorted(s["runs"].items(), key=lambda kv: -kv[1]["usd"]):
        i, c, o, rs = r["tok"]
        lines.append(f"| {run_id} | {purpose} | {r['calls']:,} | {r['assumed']} |"
                     f" ${r['usd']:.4f} | {i:,} | {c:,} | {_share(c, i)} | {o:,} | {rs:,} |")  # fmt: skip
    return "\n".join(lines) + "\n"


def write(settings: config.Settings, full_run: str) -> Path:
    rows = read_ledger(settings.ledger_path)
    store = Store.open(settings.store_path, readonly=True)
    try:
        run = store.run(full_run)
        if run is None:
            raise ConfigError(f"no run {full_run} in the store")
        sheets = int(run["n_sheets"])
    finally:
        store.close()
    out = settings.repo_root / OUT
    out.write_text(markdown(summarise(rows), full_run, sheets), encoding="utf-8")
    return out
