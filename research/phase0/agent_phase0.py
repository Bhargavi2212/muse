"""Phase 0, round 6: is Ember reliable as an AGENT (tool calls), and what does it cost? (NOT product code)

Each datasheet gets one small Ember agent with three tools:
  run_physics_check(draft)  - code runs engineering checks on Ember's draft values, returns PASS/FAIL per check
  search_document(query)    - code returns every line of the packet that contains the query, with page numbers
  get_page_image(page)      - code attaches that single PDF page so Ember can look at the page itself
Ember decides when to call them (tool_choice must be "auto" on the Meta API).

Measures: does Ember call the check at all? how many turns/tool calls per sheet? accuracy (strict scorer)?
cost per sheet and share of input tokens served from cache?

Usage (PowerShell, inside phase0):
  python agent_phase0.py check          # free: runs the physics check on the earlier text-run drafts (false-alarm rate)
  python agent_phase0.py 1              # smoke test: 1 sheet (~$0.002)
  python agent_phase0.py                # all 26 dev sheets, effort minimal (~$0.03)
  python agent_phase0.py 26 low         # optional: same at effort low
  python agent_phase0.py 26 minimal agent2 only=CODE1,CODE2   # new prompt version on chosen sheets, saved as variant agent2
Every run writes runs/<code>__agent__<effort>.json (scored by run_phase0.py report)
and a full trace (every request item, response, tool call) to runs/agent_traces/.
"""
import base64, io, json, math, re, sys, time
from pathlib import Path
from pypdf import PdfReader, PdfWriter
from run_phase0 import (load_key, skus, packet_text, post, spent, cost, report, answer_key,
                        FIELDS, SCHEMA, INSTRUCTIONS_V3, DATA, RUNS, MODEL, CAP_USD)

MAX_TURNS = 6
VARIANT = "agent"
TRACES = RUNS / "agent_traces"

AGENT_SCHEMA = {**SCHEMA,
    "required": SCHEMA["required"] + ["flags"],
    "properties": {**SCHEMA["properties"], "flags": {"type": "array", "items": {"type": "string"}}}}

AGENT_INSTRUCTIONS = INSTRUCTIONS_V3 + (
    "\n\nYou are a checking agent, not just a reader. Work like this:\n"
    "1. Read the packet text and draft every field.\n"
    "2. Call run_physics_check with your draft. Always do this before answering.\n"
    "3. For every FAIL or REVIEW, decide whether you misread the sheet or the sheet itself is inconsistent. "
    "Use search_document to find other places the value is printed, or get_page_image to look at the page "
    "when the text layout is unclear (tables, columns, nameplate). Fix values you misread and re-run the check if you changed anything.\n"
    "4. Return the final JSON. flags = short notes for a human reviewer, one per item: every FAIL you could not resolve "
    "('field: printed value fails check X because ...'); every REVIEW and what you decided, citing what on the sheet decided it "
    "('rated_speed_rpm: 1800 = synchronous speed; kept, page 4 nameplate says PERMANENT MAGNET MOTOR'); every value you changed "
    "after a check or after looking at a page ('field: old -> new, why'); every value you could only read from a page image "
    "('field: read from page N image, not in text'); and every place the sheet contradicts itself. "
    "Empty list only if every check passed and nothing above happened. Do not call tools you do not need."
)
PROMPT_VERSION = {"agent": "phase0-agent-v1"}

TOOLS = [
    {"type": "function", "name": "run_physics_check",
     "description": "Run engineering checks on draft motor values: rated speed vs synchronous speed (120*f/poles), "
                    "power balance (output HP vs sqrt(3)*V*I*PF*efficiency), current falls as voltage rises, and valid ranges. "
                    "Pass values as strings, exactly as in your draft (multiple ratings separated by ' / ', frequency groups by ' // ').",
     "parameters": {"type": "object", "additionalProperties": False, "required": FIELDS,
                    "properties": {f: {"type": "string"} for f in FIELDS}}},
    {"type": "function", "name": "search_document",
     "description": "Return every line of this datasheet packet that contains the query text (case-insensitive), with its page number.",
     "parameters": {"type": "object", "additionalProperties": False, "required": ["query"],
                    "properties": {"query": {"type": "string"}}}},
    {"type": "function", "name": "get_page_image",
     "description": "Attach one page of the original PDF so you can look at it directly (tables, nameplate drawings, columns). Pages are numbered from 1.",
     "parameters": {"type": "object", "additionalProperties": False, "required": ["page"],
                    "properties": {"page": {"type": "integer"}}}},
]

# ---------------- the physics check (plain code; Ember decides when to run it) ----------------
NUMX = re.compile(r"\d*\.\d+|\d+")
def _groups(s):
    """'230/460//190/380' -> [[230,460],[190,380]] ; drops '(...)' and anything after '@'."""
    s = re.sub(r"\([^)]*\)", " ", str(s or ""))
    out = []
    for g in s.split("//"):
        vals = []
        for part in re.split(r"[/;]", g):
            vals += [float(x) for x in NUMX.findall(part.split("@")[0].replace(",", ""))]
        if vals: out.append(vals)
    return out
def _first(s):
    g = _groups(s); return g[0][0] if g and g[0] else None

def physics_check(d):
    res = []
    add = lambda name, ok, detail: res.append({"check": name, "result": "PASS" if ok else "FAIL", "detail": detail})
    skip = lambda name, why: res.append({"check": name, "result": "SKIP", "detail": why})
    freqs = [f for g in _groups(d.get("frequency_hz")) for f in g]
    poles_all = [p for g in _groups(d.get("number_of_poles")) for p in g]      # two-speed motors: '4/8'
    poles = poles_all[0] if poles_all else None
    speeds = [s for g in _groups(d.get("rated_speed_rpm")) for s in g]
    # 1. rated speed must sit just below a synchronous speed 120f/p (any of the pole counts)
    if freqs and poles_all and speeds:
        syncs = sorted({120 * f / p for f in freqs for p in poles_all if p})
        for s in speeds:
            if any(abs(s - y) < 0.5 for y in syncs):
                res.append({"check": "rated_speed_vs_synchronous", "result": "REVIEW",
                            "detail": f"{s:g} rpm equals synchronous speed 120*f/poles. Correct for permanent-magnet / synchronous "
                                      f"motors; for an induction motor it usually means the synchronous speed was copied instead of "
                                      f"the rated full-load speed. Decide from the motor type printed on the sheet."})
            elif any(0.80 * y <= s < y for y in syncs):
                y = min(y for y in syncs if 0.80 * y <= s < y); add("rated_speed_vs_synchronous", True, f"{s:g} rpm, slip {100*(y-s)/y:.1f}% below {y:g}")
            else:
                add("rated_speed_vs_synchronous", False, f"{s:g} rpm does not fit {'/'.join(f'{p:g}' for p in poles_all)} poles at "
                    f"{'/'.join(f'{f:g}' for f in freqs)} Hz (synchronous {', '.join(f'{y:g}' for y in syncs)})")
    else: skip("rated_speed_vs_synchronous", "need frequency, poles and speed")
    # 2. power balance, first rating group only (efficiency / PF are given at the main rating)
    hp, V, I = _groups(d.get("rated_power_hp")), _groups(d.get("voltage_v")), _groups(d.get("full_load_current_a"))
    eff, pf, ph = _first(d.get("efficiency_full_load_pct")), _first(d.get("power_factor_pct")), _first(d.get("phase")) or 3
    if hp and V and I and eff and pf:
        eff = eff / 100 if eff > 1 else eff; pf = pf / 100 if pf > 1 else pf
        v0, i0 = V[0], I[0]
        if len(v0) != len(i0):
            skip("power_balance", f"{len(v0)} voltages but {len(i0)} currents; cannot pair them")
        else:
            for v, i in zip(v0, i0):
                pin = (math.sqrt(3) if ph == 3 else 1) * v * i * pf * eff
                ratio = hp[0][0] * 745.7 / pin if pin else 0
                add("power_balance", 0.88 <= ratio <= 1.12,
                    f"{hp[0][0]:g} HP = {hp[0][0]*745.7:.0f} W out vs {'sqrt3*' if ph == 3 else ''}{v:g} V*{i:g} A*PF {pf:.2f}*eff {eff:.3f} = {pin:.0f} W (ratio {ratio:.2f}, expected 0.88-1.12)")
    else: skip("power_balance", "need power, voltage, current, efficiency and power factor")
    # 3. current must fall as voltage rises (same frequency group)
    for v, i in zip(V, I):
        if len(v) == len(i) and len(v) > 1:
            pairs = sorted(zip(v, i))
            add("current_falls_as_voltage_rises", all(b[1] < a[1] for a, b in zip(pairs, pairs[1:])),
                ", ".join(f"{a:g} V -> {b:g} A" for a, b in pairs))
    # 4. ranges
    if eff: add("efficiency_range", 0.5 <= eff <= 0.99, f"{eff*100:.1f}% (expected 50-99%)")
    if pf: add("power_factor_range", 0.3 <= pf <= 1.0, f"{pf*100:.0f}% (expected 30-100%)")
    sf = _first(d.get("service_factor"))
    if sf is not None: add("service_factor_value", 1.0 <= sf <= 1.5, f"{sf:g} (expected 1.0-1.5)")
    ins = str(d.get("insulation_class") or "").strip().upper()
    if ins: add("insulation_class_value", ins in ("A", "B", "F", "H"), f"'{ins}' (expected A, B, F or H)")
    for p in poles_all: add("poles_value", p in (2, 4, 6, 8, 10, 12), f"{p:g} (expected even, 2-12)")
    for f in freqs: add("frequency_value", f in (50, 60), f"{f:g} Hz (expected 50 or 60)")
    return res

# ---------------- the other two tools ----------------
def search_document(code, query):
    q, hits, page = query.lower().strip(), [], 0
    for line in packet_text(code).splitlines():
        m = re.match(r"=== PAGE (\d+) ===", line)
        if m: page = int(m.group(1)); continue
        if q and q in line.lower(): hits.append(f"p{page}: {line[:200]}")
    return "\n".join(hits[:15]) + (f"\n... {len(hits)-15} more" if len(hits) > 15 else "") if hits else "no lines contain that text"

def page_pdf(code, page):
    reader = PdfReader(str(DATA / f"{code}.pdf"))
    if not 1 <= page <= len(reader.pages): return None, len(reader.pages)
    w = PdfWriter(); w.add_page(reader.pages[page - 1]); buf = io.BytesIO(); w.write(buf)
    return base64.b64encode(buf.getvalue()).decode(), len(reader.pages)

# ---------------- the agent loop ----------------
def request_body(inp, effort, final_only=False):
    return {"model": MODEL, "instructions": AGENT_INSTRUCTIONS, "store": False,
            "reasoning": {"effort": effort}, "max_output_tokens": 8000,
            "prompt_cache_key": f"phase0-{VARIANT}",
            "tools": TOOLS, "tool_choice": "auto",
            "text": {"format": {"type": "json_schema", "name": "motor_datasheet_checked", "schema": AGENT_SCHEMA, "strict": True}},
            "input": inp}

def run_sheet(code, effort, key):
    trace = {"code": code, "effort": effort, "turns": []}
    inp = [{"role": "user", "content": [
        {"type": "input_text", "text": "Datasheet text extracted from the PDF (all pages, layout preserved):\n\n" + packet_text(code)},
        {"type": "input_text", "text": "Extract and check the rated data for this motor."}]}]
    tot = {"input_tokens": 0, "output_tokens": 0, "cached": 0, "reasoning": 0, "cost": 0.0}
    calls, final, t0 = [], None, time.time()
    for turn in range(MAX_TURNS + 1):
        if turn == MAX_TURNS:
            inp.append({"role": "user", "content": [{"type": "input_text", "text": "Stop using tools now and return the final JSON."}]})
        r = post("/responses", request_body(inp, effort), key)
        if not r.ok:
            trace["turns"].append({"error": r.status_code, "body": r.text[:2000]})
            with open(RUNS / "agent_errors.log", "a") as f: f.write(f"{code} turn {turn}: HTTP {r.status_code} {r.text[:1000]}\n")
            print(f"    turn {turn}: HTTP {r.status_code} {r.text[:300]}")
            tot["cost"] += 0.001; break
        j = r.json(); u = j.get("usage", {})
        c = cost(u); tot["cost"] += c
        tot["input_tokens"] += u.get("input_tokens", 0); tot["output_tokens"] += u.get("output_tokens", 0)
        tot["cached"] += (u.get("input_tokens_details") or {}).get("cached_tokens", 0) or 0
        tot["reasoning"] += (u.get("output_tokens_details") or {}).get("reasoning_tokens", 0) or 0
        out_items = j.get("output", [])
        trace["turns"].append({"usage": u, "cost_usd": c, "output": out_items})
        fcalls = [it for it in out_items if it.get("type") == "function_call"]
        if not fcalls:
            final = "".join(p.get("text", "") for it in out_items if it.get("type") == "message"
                            for p in it.get("content", []) if p.get("type") == "output_text")
            break
        images = []
        for fc in fcalls:               # send the call back in a portable shape, then its result
            inp.append({"type": "function_call", "call_id": fc["call_id"], "name": fc["name"], "arguments": fc.get("arguments", "{}")})
            try: args = json.loads(fc.get("arguments") or "{}")
            except Exception: args = {}
            if fc["name"] == "run_physics_check":
                res = physics_check(args); out = json.dumps(res)
                fails = [x["check"] + ":" + x["result"] for x in res if x["result"] in ("FAIL", "REVIEW")]
                note = f"{len(fails)} not passed {fails}" if fails else "all pass"
            elif fc["name"] == "search_document":
                out = search_document(code, str(args.get("query", ""))); note = f"'{args.get('query')}' -> {out.count(chr(10)) + 1 if 'no lines' not in out else 0} lines"
            elif fc["name"] == "get_page_image":
                b64, n = page_pdf(code, int(args.get("page", 0) or 0))
                if b64: images.append((args["page"], b64)); out = f"Page {args['page']} of {n} is attached in the next message."
                else: out = f"No such page. The packet has {n} pages."
                note = f"page {args.get('page')}"
            else:
                out, note = "unknown tool", "unknown tool"
            inp.append({"type": "function_call_output", "call_id": fc["call_id"], "output": out})
            calls.append({"turn": turn, "tool": fc["name"], "args": args, "note": note})
            print(f"    turn {turn}: {fc['name']}  {note}")
        for pg, b64 in images:
            inp.append({"role": "user", "content": [
                {"type": "input_file", "filename": f"{code}_page{pg}.pdf", "file_data": f"data:application/pdf;base64,{b64}"}]})
    trace["tool_calls"] = calls
    TRACES.mkdir(parents=True, exist_ok=True)
    (TRACES / f"{code}__{VARIANT}__{effort}.json").write_text(json.dumps(trace, indent=1))
    return final, tot, calls, round(time.time() - t0, 1)

def main():
    args = [a for a in sys.argv[1:]]
    if args and args[0] == "check": return check_false_alarms()
    n = int(args[0]) if args and args[0].isdigit() else 26
    effort = args[1] if len(args) > 1 else "minimal"
    global VARIANT; VARIANT = args[2] if len(args) > 2 else "agent"
    only = [a.split("=",1)[1] for a in sys.argv if a.startswith("only=")]
    key = load_key(); RUNS.mkdir(exist_ok=True)
    todo = [c for _, c, _ in skus(True)][:n]
    if only: todo = [c for c in todo if c in only[0].split(",")]
    for code in todo:
        outf = RUNS / f"{code}__{VARIANT}__{effort}.json"
        if outf.exists(): continue
        if spent() > CAP_USD - 0.03: print(f"STOP: spent ${spent():.4f}, cap ${CAP_USD}"); break
        print(f"  {code}")
        final, tot, calls, secs = run_sheet(code, effort, key)
        flags = []
        try: flags = json.loads(final or "{}").get("flags", [])
        except Exception: pass
        usage = {"input_tokens": tot["input_tokens"], "output_tokens": tot["output_tokens"],
                 "input_tokens_details": {"cached_tokens": tot["cached"]}, "output_tokens_details": {"reasoning_tokens": tot["reasoning"]}}
        outf.write_text(json.dumps({"code": code, "variant": VARIANT, "effort": effort, "seconds": secs, "usage": usage,
                                    "cost_usd": tot["cost"], "text": final or "", "status": "completed" if final else "no_final",
                                    "turns": len({c["turn"] for c in calls}) + 1, "tool_calls": calls, "flags": flags}, indent=1))
        with open(RUNS / "ledger.jsonl", "a") as f:
            f.write(json.dumps({"call": outf.name, "cost_usd": tot["cost"], "usage": usage}) + "\n")
        print(f"    => {len(calls)} tool calls, in={tot['input_tokens']} (cached {tot['cached']}) out={tot['output_tokens']} "
              f"${tot['cost']:.5f} {secs}s flags={len(flags)}  total ${spent():.4f}")
    report(); agent_summary(effort, VARIANT)

def agent_summary(effort, variant="agent"):
    rs = [json.loads(f.read_text()) for f in RUNS.glob(f"*__{variant}__{effort}.json")]
    if not rs: return
    avg = lambda xs: sum(xs) / max(len(xs), 1)
    called = [r for r in rs if any(c["tool"] == "run_physics_check" for c in r["tool_calls"])]
    by_tool = {}
    for r in rs:
        for c in r["tool_calls"]: by_tool[c["tool"]] = by_tool.get(c["tool"], 0) + 1
    inp = sum(r["usage"]["input_tokens"] for r in rs); cached = sum(r["usage"]["input_tokens_details"]["cached_tokens"] for r in rs)
    lines = ["", f"## Agent run {variant} ({effort}) - {len(rs)} sheets", "",
             f"- sheets that called run_physics_check: {len(called)}/{len(rs)}",
             f"- sheets with a final answer: {sum(1 for r in rs if r['status'] == 'completed')}/{len(rs)}",
             f"- tool calls per sheet: avg {avg([len(r['tool_calls']) for r in rs]):.1f}, max {max(len(r['tool_calls']) for r in rs)}; by tool: {by_tool}",
             f"- cost per sheet: avg ${avg([r['cost_usd'] for r in rs]):.5f}, max ${max(r['cost_usd'] for r in rs):.5f}",
             f"- input tokens served from cache: {cached}/{inp} = {cached/max(inp,1):.0%}",
             f"- seconds per sheet: avg {avg([r['seconds'] for r in rs]):.1f}",
             f"- sheets with flags: {sum(1 for r in rs if r['flags'])}/{len(rs)}", ""]
    for r in rs:
        for fl in r["flags"]: lines.append(f"  - {r['code']}: {fl}")
    txt = "\n".join(lines); print(txt)
    with open(RUNS.parent / "summary.md", "a", encoding="utf-8") as f: f.write("\n" + txt + "\n")

def check_false_alarms():
    """Free: run the physics check on the answer keys' own values and on the earlier text-run drafts.
    Any FAIL on a correct sheet is a false alarm the agent would chase."""
    fa = 0; total = 0
    for _, code, _ in skus(True):
        f = RUNS / f"{code}__textv3__minimal.json"
        if not f.exists(): continue
        try: d = json.loads(json.loads(f.read_text())["text"])
        except Exception: continue
        res = physics_check(d); total += 1
        fails = [x for x in res if x["result"] in ("FAIL", "REVIEW")]
        skips = [x["check"] for x in res if x["result"] == "SKIP"]
        if fails: fa += 1
        print(f"{code:16s} {'FAIL' if fails else 'pass'}  {'; '.join(x['check'] + ': ' + x['detail'] for x in fails)}  {('skipped: ' + ','.join(skips)) if skips else ''}")
    print(f"\nsheets with at least one FAIL: {fa}/{total}")

if __name__ == "__main__":
    main()
