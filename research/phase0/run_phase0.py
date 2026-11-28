"""Phase 0 measurement for Datasheet Backlog (NOT product code).

Answers, with real numbers, before any doc or build depends on them:
  1. Can we fetch real vendor datasheets + an answer key we didn't write?  (Baldor API)
  2. How many input tokens does a datasheet cost: page 1 vs pages 1-2 vs the full packet?
  3. How accurate is Muse Ember at reasoning effort 'minimal' vs 'low', against the vendor's own spec data?
  4. Real cost per sheet, including reasoning tokens.

Usage (PowerShell, inside this folder):
  python run_phase0.py download     # free: PDFs + answer keys from baldor.com
  python run_phase0.py tokens       # token counts for 3 sheets (count endpoint, no generation)
  python run_phase0.py extract      # ~45 Ember calls, hard-capped at $0.50
  python run_phase0.py report       # rebuilds summary.md from runs/ (free)
"""
import base64, csv, io, json, logging, os, re, sys, time
logging.getLogger("pypdf").setLevel(logging.ERROR)      # silence 'rotated text' warnings on drawing pages
from pathlib import Path
import requests
from pypdf import PdfReader, PdfWriter

HERE = Path(__file__).parent
DATA, RUNS = HERE / "data", HERE / "runs"
BASE = "https://api.meta.ai/v1"
MODEL = "muse-ember-1.0"
CAP_USD = 0.50                       # hard stop for this whole test
PRICE_IN, PRICE_CACHED, PRICE_OUT = 0.10e-6, 0.004e-6, 0.50e-6
UA = {"User-Agent": "Mozilla/5.0 (Datasheet Backlog research; contact: github.com/Bhargavi2212)"}

# answer-key label on baldor.com  ->  our field name
KEY_MAP = {
    "Catalog Number": "catalog_number", "Output @ Frequency": "rated_power_hp",
    "Voltage @ Frequency": "voltage_v", "Frequency": "frequency_hz",
    "Current @ Voltage": "full_load_current_a", "Speed": "rated_speed_rpm",
    "Number of Poles": "number_of_poles", "Frame": "frame", "Enclosure": "enclosure",
    "Efficiency @ 100% Load": "efficiency_full_load_pct", "Insulation Class": "insulation_class",
    "Service Factor": "service_factor", "Power Factor": "power_factor_pct",
    "Phase": "phase", "Design Code": "nema_design_code",
}
FIELDS = list(KEY_MAP.values())
NUMERIC = {"rated_power_hp", "voltage_v", "frequency_hz", "full_load_current_a", "rated_speed_rpm",
           "number_of_poles", "efficiency_full_load_pct", "service_factor", "power_factor_pct", "phase"}

SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": FIELDS + ["source_page"],
    "properties": {**{f: {"type": "string"} for f in FIELDS}, "source_page": {"type": "integer"}},
}
INSTRUCTIONS = (
    "You read electric motor manufacturer datasheets and return the rated nameplate data as JSON. "
    "Copy values exactly as printed, including units where printed. If a motor has several ratings "
    "(e.g. 230/460 V, two speeds, 60/50 Hz), give all of them separated by ' / '. "
    "If a value is not printed anywhere in the document, return an empty string for it. Never guess. "
    "source_page = the page number where most values were found."
)

INSTRUCTIONS_V2 = INSTRUCTIONS + (
    " Field rules: catalog_number = the catalog number printed in the packet header "
    "('CUSTOMER INFORMATION PACKET <catalog number>'), never the motor type code like '3416M'. "
    "rated_speed_rpm = the rated full-load speed (e.g. 1775 rpm), NOT the synchronous speed (e.g. 1800). "
    "full_load_current_a = full-load amps at each rated voltage. "
    "enclosure = the enclosure abbreviation exactly as printed (e.g. TEFC, TENV, TEAO, ODP, XPFC)."
)

INSTRUCTIONS_V3 = INSTRUCTIONS_V2 + (
    " When the document shows both a nameplate/rated value and a performance-test or load-table value "
    "(e.g. speed 1775 rpm on the nameplate and 1770 rpm in a test table), always give the NAMEPLATE / rated value. "
    "insulation_class is a single letter (A, B, F or H), usually printed as 'Insulation Class' or 'INS CL'."
)

def load_key():
    """.env in this folder wins over any MODEL_API_KEY already set in Windows (could be an old key)."""
    k, src, env = None, None, HERE / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            if line.strip().startswith("MODEL_API_KEY="):
                k, src = line.split("=", 1)[1].strip().strip('"').strip("'"), ".env"
    if not k and os.environ.get("MODEL_API_KEY"):
        k, src = os.environ["MODEL_API_KEY"].strip(), "Windows environment variable"
    if not k:
        sys.exit("No key. Create phase0\\.env with one line: MODEL_API_KEY=your_key")
    other = os.environ.get("MODEL_API_KEY", "").strip()
    note = "  (a DIFFERENT MODEL_API_KEY is also set in Windows; ignored)" if src == ".env" and other and other != k else ""
    print(f"Using key from {src}, ending ...{k[-4:]}{note}")
    return k

def skus(require_data=False):
    rows = [l.split("|") for l in (HERE / "skus.txt").read_text().splitlines() if l.strip()]
    if require_data:
        rows = [r for r in rows if (DATA / f"{r[1]}.pdf").exists() and (DATA / f"{r[1]}.json").exists()]
        if not rows: sys.exit("No datasheets in data/ yet (need <code>.pdf and <code>.json).")
    return rows

# ---------- 1. download ----------
def download():
    # --- DISCLOSURE (added Nov 28, GATES Nov 28 §10) ---
    # This function was run once against baldor.com with an identifying User-Agent
    # ("Datasheet Backlog research; contact: github..."). Baldor blocked it. All 226 answer keys and the
    # 26 dev PDFs were then saved by hand in a browser. Kept unchanged as disclosed research; not product code.
    # --- END DISCLOSURE ---
    DATA.mkdir(exist_ok=True)
    for cat, code, desc in skus():
        pdf, key = DATA / f"{code}.pdf", DATA / f"{code}.json"
        if not key.exists():
            r = requests.get(f"https://www.baldor.com/api/products/{code}", headers=UA, timeout=60)
            r.raise_for_status(); key.write_text(r.text, encoding="utf-8")
        if not pdf.exists():
            r = requests.get(f"https://www.baldor.com/api/products/{code}/infopacket", headers=UA, timeout=120)
            r.raise_for_status()
            if not r.content.startswith(b"%PDF"):
                print(f"  {code}: not a PDF, skipped"); continue
            pdf.write_bytes(r.content)
        n = len(PdfReader(str(pdf)).pages)
        print(f"  {code:20s} {cat:18s} pages={n:2d} pdf={pdf.stat().st_size//1024:5d} KB")
        time.sleep(1)

def answer_key(code):
    j = json.loads((DATA / f"{code}.json").read_text(encoding="utf-8"))
    out = {}
    for a in j.get("attributes", []):
        f = KEY_MAP.get(a.get("text"))
        if f:
            out[f] = " ; ".join(v.get("text", "") for v in a.get("values", []) if v.get("text"))
    return out

SPEC_WORDS = ["Full Load", "Efficiency", "Power Factor", "Service Factor", "Poles", "Insulation",
              "Voltage", "Frame", "Enclosure", "Design Code", "Speed", "Output"]

def spec_pages(code, n):
    """Code (no model) picks the n pages with the most spec words; returns 0-based indexes in page order."""
    reader = PdfReader(str(DATA / f"{code}.pdf"))
    scored = [(sum(w in (pg.extract_text() or "") for w in SPEC_WORDS), -i, i) for i, pg in enumerate(reader.pages)]
    return sorted(i for _, _, i in sorted(scored, reverse=True)[:n])

FIELD_WORDS = {"power": ["HP", "Output"], "volts": ["Voltage"], "amps": ["Full Load", "Current"],
               "speed": ["Speed", "RPM", "rpm"], "poles": ["Poles"], "eff": ["Efficiency"], "pf": ["Power Factor"],
               "sf": ["Service Factor", "S.F."], "ins": ["Insulation", "INS"], "design": ["Design"],
               "encl": ["Enclosure", "ENCL"], "frame": ["Frame"]}

def cover_pages(code, max_pages=3):
    """Code (no model): greedily pick the fewest pages that mention every field at least once."""
    texts = [(pg.extract_text() or "") for pg in PdfReader(str(DATA / f"{code}.pdf")).pages]
    has = [{f for f, ws in FIELD_WORDS.items() if any(w in t for w in ws)} for t in texts]
    need, chosen = set(FIELD_WORDS), []
    while need and len(chosen) < max_pages:
        i = max(range(len(texts)), key=lambda k: (len(has[k] & need), -k))
        if not has[i] & need: break
        chosen.append(i); need -= has[i]
    return sorted(chosen)

def pdf_variant(code, variant):
    src = DATA / f"{code}.pdf"
    if variant == "full":
        return src.read_bytes()
    reader, w = PdfReader(str(src)), PdfWriter()
    pages = cover_pages(code) if variant == "coverv3" else \
        spec_pages(code, {"spec": 1, "spec2": 2, "spec2v2": 2}[variant]) if variant.startswith("spec") \
        else range({"p1": 1, "p12": 2}[variant])
    for i in pages:
        if i < len(reader.pages): w.add_page(reader.pages[i])
    buf = io.BytesIO(); w.write(buf); return buf.getvalue()

def packet_text(code):
    """Code (no model): text of EVERY page, layout mode so table columns stay aligned."""
    out = []
    for i, pg in enumerate(PdfReader(str(DATA / f"{code}.pdf")).pages, 1):
        try: t = pg.extract_text(extraction_mode="layout")
        except Exception: t = pg.extract_text() or ""
        t = "\n".join(re.sub(r" {3,}", " | ", l.strip()) for l in (t or "").splitlines() if l.strip())
        out.append(f"=== PAGE {i} ===\n{t}")
    return "\n".join(out)

def body(code, variant, effort):
    if variant == "textv3":
        return {
            "model": MODEL, "instructions": INSTRUCTIONS_V3, "store": False,
            "reasoning": {"effort": effort}, "max_output_tokens": 6000,
            "prompt_cache_key": "phase0-motor-text-v3",
            "text": {"format": {"type": "json_schema", "name": "motor_datasheet", "schema": SCHEMA, "strict": True}},
            "input": [{"role": "user", "content": [
                {"type": "input_text", "text": "Datasheet text extracted from the PDF (all pages, layout preserved):\n\n" + packet_text(code)},
                {"type": "input_text", "text": "Extract the rated data for this motor."}]}],
        }
    b64 = base64.b64encode(pdf_variant(code, variant)).decode()
    return {
        "model": MODEL, "instructions": INSTRUCTIONS_V3 if variant.endswith("v3") else INSTRUCTIONS_V2 if variant.endswith("v2") else INSTRUCTIONS, "store": False,
        "reasoning": {"effort": effort}, "max_output_tokens": 6000,
        "prompt_cache_key": "phase0-motor-v1",
        "text": {"format": {"type": "json_schema", "name": "motor_datasheet", "schema": SCHEMA, "strict": True}},
        "input": [{"role": "user", "content": [
            {"type": "input_file", "filename": f"{code}.pdf", "file_data": f"data:application/pdf;base64,{b64}"},
            {"type": "input_text", "text": "Extract the rated data for this motor."}]}],
    }

class Timeout:                       # stands in for a response when Meta never answers
    ok, status_code, text, headers = False, "timeout", "no response within 90 s", {}

def post(path, payload, key):
    r = Timeout()
    for attempt in range(4):
        try:
            r = requests.post(f"{BASE}{path}", json=payload, timeout=90,
                              headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        except requests.RequestException as e:
            print(f"    {type(e).__name__} on attempt {attempt + 1}")
            with open(RUNS / "timeouts.log", "a") as f:
                f.write(f"{time.strftime('%H:%M:%S')} {path} {type(e).__name__}\n")
            if attempt >= 1: return Timeout()          # 2 hangs in a row: give up on this item, keep going
            continue
        if r.status_code in (429, 500, 503):
            time.sleep(int(r.headers.get("Retry-After", 5 * (attempt + 1)))); continue
        return r
    return r

# ---------- 2. token counts ----------
def tokens():
    key = load_key(); RUNS.mkdir(exist_ok=True); rows = []
    for cat, code, desc in skus(True)[:3]:
        for v in ("p1", "p12", "full"):
            r = post("/responses/input_tokens", body(code, v, "minimal"), key)
            n = r.json().get("input_tokens") if r.ok else f"HTTP {r.status_code}: {r.text[:200]}"
            rows.append((code, v, n)); print(f"  {code:20s} {v:5s} input_tokens={n}")
    (RUNS / "token_counts.json").write_text(json.dumps(rows, indent=1))

# ---------- 3. extraction ----------
def spent():
    led = RUNS / "ledger.jsonl"
    return sum(json.loads(l)["cost_usd"] for l in led.read_text().splitlines()) if led.exists() else 0.0

def cost(u):
    cached = (u.get("input_tokens_details") or {}).get("cached_tokens", 0) or 0
    out = max(u.get("output_tokens", 0), (u.get("output_tokens_details") or {}).get("reasoning_tokens", 0))
    return (u.get("input_tokens", 0) - cached) * PRICE_IN + cached * PRICE_CACHED + out * PRICE_OUT

def extract():
    key = load_key(); RUNS.mkdir(exist_ok=True)
    if len(sys.argv) > 2 and sys.argv[2] == "text":                            # round 5: whole packet as text only
        plan = [(c, "textv3", "minimal") for _, c, _ in skus(True)]
    elif len(sys.argv) > 2 and sys.argv[2] == "v3":                              # round 4: field-cover pages + prompt v3
        plan = [(c, "coverv3", "minimal") for _, c, _ in skus(True)]
    elif len(sys.argv) > 2 and sys.argv[2] == "v2":                              # round 3: 2 spec pages + prompt v2
        plan = [(c, "spec2v2", "minimal") for _, c, _ in skus(True)]
    elif len(sys.argv) > 2 and sys.argv[2] == "spec":                            # round 2: code picks the spec page(s)
        plan = [(c, v, "minimal") for v in ("spec", "spec2") for _, c, _ in skus(True)]
    else:
        plan = [(c, "p1", "minimal") for _, c, _ in skus(True)]                 # round 1: page 1, minimal
        for _, c, _ in skus(True)[:5]:                                          # ablations on 5 sheets
            plan += [(c, "p12", "minimal"), (c, "full", "minimal"), (c, "p1", "low")]
    for code, v, eff in plan:
        out = RUNS / f"{code}__{v}__{eff}.json"
        if out.exists(): continue
        if spent() > CAP_USD - 0.02:
            print(f"STOP: spent ${spent():.4f}, cap ${CAP_USD}"); break
        t0 = time.time(); r = post("/responses", body(code, v, eff), key); dt = time.time() - t0
        if not r.ok:
            print(f"  {code} {v} {eff}: HTTP {r.status_code} {r.text[:300]}")
            with open(RUNS / "ledger.jsonl", "a") as f:   # unknown billing on failure: assume a small charge
                f.write(json.dumps({"call": out.name, "cost_usd": 0.001, "error": r.status_code}) + "\n")
            continue
        j = r.json(); u = j.get("usage", {}); c = cost(u)
        text = "".join(p.get("text", "") for it in j.get("output", []) if it.get("type") == "message"
                       for p in it.get("content", []) if p.get("type") == "output_text")
        out.write_text(json.dumps({"code": code, "variant": v, "effort": eff, "seconds": round(dt, 1),
                                   "usage": u, "cost_usd": c, "text": text, "status": j.get("status")}, indent=1))
        with open(RUNS / "ledger.jsonl", "a") as f:
            f.write(json.dumps({"call": out.name, "cost_usd": c, "usage": u}) + "\n")
        print(f"  {code:20s} {v:5s} {eff:7s} in={u.get('input_tokens')} out={u.get('output_tokens')} "
              f"reason={(u.get('output_tokens_details') or {}).get('reasoning_tokens')} ${c:.5f} {dt:.1f}s  total ${spent():.4f}")
    report()

# ---------- 4. scoring ----------
KEY_CTX = {}
NUM = re.compile(r"\d*\.\d+|\d+")
def nums(s, before_at=False):
    parts = [p.split("@")[0] if before_at else p for p in re.split(r";|/", s)]
    return [float(x) for p in parts for x in NUM.findall(p.replace(",", ""))]
def norm(s): return re.sub(r"[^a-z0-9]", "", s.lower())

ENCLOSURE_MAP = {"XPFC": "TEFC", "XP": "TEFC", "XPNV": "TENV", "OPSB": "ODP", "OPEN": "ODP", "DP": "ODP"}

def _clean(s): return re.sub(r"\([^)]*\)", " ", s)          # drop '(3.7 kW)'-style alternate units

def match(field, truth, pred, normalise=False):
    """STRICT scorer (Nov 27). ok = same set of values as the answer key, nothing missing, nothing extra.
    'extra' = every key value present but Ember also gave more values (report() checks if those are printed)."""
    if not truth.strip(): return None                      # no answer key for this field
    if truth.strip() in ("-", "--"):                       # vendor DB says 'not applicable'
        return "ok" if pred.strip() in ("", "-", "--", "N/A", "NA") else "wrong"
    if not pred.strip(): return "missing"
    if normalise and field == "enclosure":
        pred = ENCLOSURE_MAP.get(norm(pred).upper(), pred)
    full_truth = truth
    if field == "full_load_current_a":                     # only REQUIRE currents at the rated voltages
        volts = {round(v) for v in nums(KEY_CTX.get("voltage_v", ""), before_at=True)}
        parts = [x for x in truth.split(";") if not volts or any(round(v) in volts for v in nums(x.split("@")[-1]))]
        truth = " ; ".join(parts) or truth
    if field in NUMERIC:
        t, p = nums(_clean(truth), before_at=True), nums(_clean(pred), before_at=True)
        allowed = nums(_clean(full_truth), before_at=True)
        if field == "phase": t = allowed = [x for x in t if x in (1, 3)] or t
        pct = field in ("efficiency_full_load_pct", "power_factor_pct")
        if pct: p = [x * 100 if x <= 1 else x for x in p]  # 0.78 == 78 %
        tol = 0.02 if field in ("full_load_current_a",) else 0.005 if pct else 0.001
        close = lambda a, b: abs(a - b) <= max(tol * abs(a), 0.005)
        if not t or not all(any(close(a, b) for b in p) for a in t): return "wrong"
        return "ok" if all(any(close(b, a) for a in allowed) for b in p) else "extra"
    tv = {norm(x) for x in re.split(r";|/", truth) if norm(x)}
    pv = {norm(x) for x in re.split(r";|/", pred) if norm(x)}
    if not tv <= pv: return "wrong"
    return "ok" if pv == tv else "extra"

_TXT = {}
def in_document(code, value):
    """True if every number Ember gave is printed somewhere in the PDF (so the DB, not Ember, disagrees)."""
    if code not in _TXT:
        _TXT[code] = " ".join((pg.extract_text() or "") for pg in PdfReader(str(DATA / f"{code}.pdf")).pages)
    ns = NUM.findall(value)
    return bool(ns) and all(re.search(r"(?<![\d.])" + re.escape(n) + r"(?!\d)", _TXT[code]) for n in ns)

def report():
    rows, by = [], {}
    for f in sorted(RUNS.glob("*__*__*.json")):
        j = json.loads(f.read_text()); key = answer_key(j["code"]); KEY_CTX.clear(); KEY_CTX.update(key)
        try: pred = json.loads(j["text"])
        except Exception: pred = {}
        for fld in FIELDS:
            m = match(fld, key.get(fld, ""), str(pred.get(fld, "")))
            if m is None: continue
            by.setdefault((j["variant"], j["effort"], "norm"), []).append(match(fld, key.get(fld, ""), str(pred.get(fld, "")), True))
            if m == "extra": m = "extra_in_doc" if in_document(j["code"], str(pred.get(fld, ""))) else "wrong"
            if m == "wrong" and in_document(j["code"], str(pred.get(fld, ""))): m = "doc_vs_db"
            rows.append([j["code"], j["variant"], j["effort"], fld, key.get(fld, ""), pred.get(fld, ""), m])
            by.setdefault((j["variant"], j["effort"]), []).append(m)
    with open(HERE / "results.csv", "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows([["code", "variant", "effort", "field", "answer_key", "ember", "result"]] + rows)
    calls = [json.loads(f.read_text()) for f in RUNS.glob("*__*__*.json")]
    lines = ["# Phase 0 results (STRICT scorer: exact value sets, no substring matches)", "", f"Total spend (ledger): ${spent():.4f}", "",
             "| variant | effort | calls | fields scored | correct | missing | wrong | accuracy | +name mapping | avg $/sheet | avg input tok | avg reasoning tok | avg s |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (v, e, *rest), ms in sorted(by.items(), key=lambda kv: kv[0]):
        if rest: continue
        nm = by.get((v, e, "norm"), [])
        cs = [c for c in calls if c["variant"] == v and c["effort"] == e]
        avg = lambda xs: sum(xs) / max(len(xs), 1)
        lines.append(f"| {v} | {e} | {len(cs)} | {len(ms)} | {ms.count('ok')} | {ms.count('missing')} | {ms.count('wrong')} "
                     f"| {ms.count('ok')/len(ms):.1%} (+{ms.count('doc_vs_db')} doc≠DB, +{ms.count('extra_in_doc')} extra-but-printed) | {nm.count('ok')/max(len(nm),1):.1%} | {avg([c['cost_usd'] for c in cs]):.5f} "
                     f"| {avg([c['usage'].get('input_tokens',0) for c in cs]):.0f} "
                     f"| {avg([(c['usage'].get('output_tokens_details') or {}).get('reasoning_tokens',0) for c in cs]):.0f} "
                     f"| {avg([c['seconds'] for c in cs]):.1f} |")
    best = next((v for v in ("agent", "textv3", "spec2v2", "spec2") if any(r[1] == v for r in rows)), "spec2")
    lines += ["", f"Per-field accuracy ({best}, minimal):", ""]
    for fld in FIELDS:
        ms = [r[6] for r in rows if r[1] == best and r[2] == "minimal" and r[3] == fld]
        if ms: lines.append(f"- {fld}: {ms.count('ok')}/{len(ms)}  (missing {ms.count('missing')}, wrong {ms.count('wrong')}, doc≠DB {ms.count('doc_vs_db')}, extra-but-printed {ms.count('extra_in_doc')})")
    (HERE / "summary.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))

if __name__ == "__main__":
    {"download": download, "tokens": tokens, "extract": extract, "report": report}[sys.argv[1] if len(sys.argv) > 1 else "report"]()
