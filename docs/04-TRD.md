# Datasheet Backlog: Technical Requirements (TRD) v2

Doc 4 of 7 · aligned with 01-PRD v3.1, 02-UI/UX v2.1, 03-APP-FLOW v2, 05-BACKEND-SCHEMA v2, 06-IMPLEMENTATION-PLAN v2 · Nov 28, 2026
Architecture, the Ember agent contract, normalisation and register rules, API, replay format, exports, budget and the evaluation harness. Tables: 05-BACKEND-SCHEMA. Rules for code: `../CLAUDE.md`.

---

## 1. Architecture

### 1.1 Stack
| Part | Choice | Why |
|---|---|---|
| Backend | Python 3.12 (uv), FastAPI + pydantic v2, httpx (async), pypdf (text), **pypdfium2** (page renders; pdftoppm isn't installed on Windows), openpyxl (XLSX), Typer (CLI), jsonschema | Phase 0 is Python; async fits fan-out |
| Store | SQLite (WAL mode) | Zero setup; enough for 3,300 sheets; easy to ship to replay |
| Live updates | Server-Sent Events | One-way stream is all the live view needs |
| Frontend | React + Vite + TypeScript, Tailwind | Not Streamlit; static build for replay |
| Page view | **PNG page renders** (served by the API in live mode, static files in replay). No pdf.js: replay doesn't host PDFs | One path for live and replay |
| Replay hosting | Static site (Vercel or GitHub Pages) | $0 per visit, no key exposed |
| CLI | `backlog` (Typer) | Runs, evals, exports without the UI |

### 1.2 Repo layout
The full tree, layer rules (who may import whom), public function signatures, web app structure and conventions are in **07-ENGINEERING-STANDARDS** §1–§8 (one source; not repeated here). CLI commands: `run | status | register-load | register-compare | explain-mismatches | backfill-sheet-info | export | eval-dev | eval-sealed | eval-xvendor | baseline | flag-sample | replay-export | serve`.

### 1.3 Paths outside the repo (never committed; set in `.env`, defaults shown)
| Name | Default | What |
|---|---|---|
| `PHASE0_DIR` | `../phase0` | Phase 0 workspace |
| `BACKLOG_DEV_DIR` | `$PHASE0_DIR/data` | 26 dev PDFs + dev keys (`<catalog>.pdf`, `<catalog>.json`) |
| `CORPUS_DIR` | `$PHASE0_DIR/cc/pdf` | 3,976 Baldor PDFs, named `<catalog>.pdf` |
| `CORPUS_MANIFEST` | `$PHASE0_DIR/cc/manifest_ac_motors.txt` | the 3,277 AC motors (SHA-256 in GATES); in scope |
| `DC_MANIFEST` | `$PHASE0_DIR/cc/manifest_unsupported.txt` (file name kept so its GATES hash still matches) | 156 DC-or-unclear motors; in scope since Nov 28 10:05; a fallback for motor type only (§2.3) |
| `SEALED_KEYS` | `$PHASE0_DIR/eval/eval_keys_200.json` | **SEALED**; read only by eval-sealed and register-load --sealed after the lock; after the lock `baseline` scores on the committed copy `eval/eval_keys_200.json`, read in `eval_sealed.committed_keys_after_lock` |
| `DATA_DIR` | `./data` (git-ignored) | SQLite, traces, page renders, exports, ledger |

## 2. Ember agent contract

### 2.1 Request (every turn)
```
POST https://api.meta.ai/v1/responses
model: "muse-ember-1.0" · store: false · reasoning.effort: "minimal" · max_output_tokens: 8000
prompt_cache_key: "backlog-agent-v4.1"     (shared prefix: instructions + tools)
tools: [run_physics_check, search_document, get_page_image] · tool_choice: "auto"
text.format: json_schema, strict: true, schema = §2.3
input: [user: packet text + "Extract and check the rated data for this motor."] + prior function_call / function_call_output items
```
Loop: if the response has `function_call` items → run each tool → append `{"type":"function_call","call_id","name","arguments"}` then `{"type":"function_call_output","call_id","output"}`; for `get_page_image` also append a user message with the single-page PDF as `input_file`. Repeat. No function calls → parse the final message. Max 6 tool turns, then one "stop using tools and return the final JSON" turn. Phase 0 (agent2) measured: 1.1 tool calls per sheet, max 3; `get_page_image` used on 1 of 26 sheets; `search_document` used 0 times in agent2 (6 times in agent v1), so its behaviour is ported but lightly tested.

### 2.2 Tools (ported from phase0/agent_phase0.py; changes listed below the table)
| Tool | Args | Returns |
|---|---|---|
| `run_physics_check` | the 15 fields + motor_type, as strings | list of {check, result: PASS/FAIL/REVIEW/SKIP, detail}. Checks: rated vs synchronous speed 120·f/poles over every pole count (within 0.5 rpm → REVIEW; 80–100% of a synchronous speed → PASS; else FAIL), power balance HP·745.7 / (√3 or 1)·V·I·PF·η in 0.88–1.12 on the first rating group (SKIP if voltages and currents can't be paired), current falls as voltage rises, efficiency 50–99%, PF 30–100%, SF 1.0–1.5, insulation A/B/F/H, poles even 2–12, frequency 50/60. **DC branch** (motor type DC, §2.3): power balance HP·745.7 / (V·I·η) in 0.88–1.12 when efficiency is printed, else SKIP; no synchronous-speed, PF, poles or frequency checks |
| `search_document` | query | up to 15 lines `pN: line` containing the query (case-insensitive) |
| `get_page_image` | page (1-based) | "Page N of M is attached in the next message." + the page as `input_file` |

Changes from Phase 0 (Phase 1, recorded in GATES Nov 28 U4 note): (1) the physics check always reads efficiency and PF as fractions before the range checks (Phase 0 did so only inside the power-balance block, giving a false "9370.0%" FAIL on any sheet without PF); (2) `run_physics_check` also takes `motor_type`, with one sentence appended to its description: "motor_type: AC or DC as the sheet states it, or empty if it doesn't say." Everything else Ember sees from the tools is unchanged.

Tests (fixtures from tests/fixtures/dev_drafts.json): on the 26 textv3 drafts → 0 FAIL, 3 REVIEW (CFSSP5M3615T-E-G, ECS100T2H5EF4, ECS101M0H1DC4). Planted errors (research/phase0/planted_errors.py, base = the 23 drafts with no FAIL/REVIEW): sync speed copied 23/23 · currents 230/460 swapped 14/16 (only drafts with ≥2 currents) · kW typed as HP (×0.746) 21/23 · efficiency min(99.9, eff+9) 10/23 · current ×10 21/23 · PF/efficiency swapped 0/23.

### 2.3 Output schema (schema "agent-v3")
```
{
  motor_type: { value: enum["AC","DC",""], page: integer },      // as the sheet states it; "" if it doesn't say
  fields: { <field>: { value: string, page: integer } }          // the 15 scored fields:
           (catalog_number, rated_power_hp, voltage_v, frequency_hz, full_load_current_a, rated_speed_rpm,
            number_of_poles, frame, enclosure, efficiency_full_load_pct, insulation_class, service_factor,
            power_factor_pct, phase, nema_design_code); value "" and page 0 when not printed
  flags: [ { type: enum[contradiction, check_fail, judgement, image_read, expected_variation],
             cause: enum[perf_header_enclosure, printed_zero, nameplate_vs_spec, sync_speed, other],
             field: string, detail: string,
             chosen_value: string, chosen_page: integer, other_value: string, other_page: integer } ]
}
```
`register_mismatch` flags and `enclosure_naming` / `register_partial` info flags are created by code (§2.5), never by Ember.
**Motor type used by checks and exports** = Ember's `motor_type`; if "" (or any value other than AC/DC, case-insensitive), the manifest's (AC list → AC; DC/unclear list, or a sheet in neither list → unknown: physics runs the AC checks and turns any AC-only FAIL into SKIP with "motor type unknown"; a REVIEW stays for Ember to decide; Phase 1 plan Q1/Q2). If Ember and the manifest disagree, code adds an info flag (type judgement, cause other, source code) with both.

### 2.4 Instructions (agent-v4 text; PROMPT_VERSION "agent-v4.1" = this text + the hollow-sheet packet fix in `intake.packet_text`, GATES Nov 29), exact text
Built from research/phase0 (`AGENT_INSTRUCTIONS` = `INSTRUCTIONS_V3` + the agent block) with these edits, and nothing else:
1. In the INSTRUCTIONS_V3 part, **delete**: `source_page = the page number where most values were found.`
2. **Replace** `catalog_number = the catalog number printed in the packet header ('CUSTOMER INFORMATION PACKET <catalog number>'), never the motor type code like '3416M'.` **with** `catalog_number = the catalog number printed in the packet header ('CUSTOMER INFORMATION PACKET <catalog number>') or, on other vendors' sheets, the catalog or model number; never the motor type code like '3416M'.`
3. **Append** after the insulation_class sentence: `motor_type = AC or DC as the sheet states it (phase count, VAC, 'DC', armature/field ratings); empty if the sheet does not say. For every field, also give the page number where you read the value (0 if it is not printed).`
4. In step 2, **replace** `Call run_physics_check with your draft.` **with** `Call run_physics_check with your draft, including motor_type.`
5. **Replace step 4 entirely** with:
```
4. Return the final JSON. flags = one entry per finding per field, each with a type and a cause:
- contradiction: two places on the sheet print different values for the same property (not a nameplate value vs a load-table or test value). chosen_value/chosen_page = the value you keep and where; other_value/other_page = the other one. cause = perf_header_enclosure when a performance-data page header shows a different enclosure than the specifications page or nameplate; printed_zero when a rating is printed as 0 where a real value is expected (other_value '0', chosen_value = the value you used instead, e.g. from the 100% load column); nameplate_vs_spec when the nameplate and the specifications page disagree; otherwise other.
- expected_variation: a nameplate/rated value vs a load-table or test value. Keep the nameplate value. cause = other.
- judgement: a REVIEW you resolved by reading the sheet; detail cites the words and page that decided it. cause = sync_speed when the rated speed equals synchronous speed; otherwise other.
- image_read: a value you could only read from a page image; chosen_page = that page. cause = other.
- check_fail: a FAIL you could not resolve from the sheet. cause = other.
A finding that touches two fields is two flags. Empty list only if every check passed and nothing above happened. Do not call tools you do not need.
```
6. (agent-v4, Bhargavi Nov 28; GATES: the agent-v3 dev run queued FDL3501M's load-table S.F. zeros) In the new step 4, **append** after `nameplate_vs_spec when the nameplate and the specifications page disagree; otherwise other.` the sentence `Use printed_zero only when the rated or nameplate value itself is printed as 0; an empty or 0 cell in a load-table column (e.g. the S.F. column) is not a contradiction.`

agent-v3 = edits 1-5 (measured Nov 28, eval/dev_a09ce02.md); agent-v4 = edits 1-6. Steps 1 and 3 are unchanged. Re-measured on the 26 dev sheets before freezing (06 Phase 1); the frozen commit is tagged `agent-v3`.

### 2.7 Register-mismatch explanation (F12, "explain-v1"; Phase 4 U9)
A separate prompt with its own version label `explain-v1` and the SHA-256 of its text recorded in GATES when frozen; §2.4 (agent-v4.1) stays frozen and unchanged. One call per `register_mismatch` flag only, through `ember.py` (effort minimal, strict json_schema): input = the sheet's value with its page text, the register value and its source; output = {likely_reason: sheet_revision | register_entry_error | different_rating_printed | unit_or_format | unclear, explanation (≤ 2 sentences), page}. Code checks the page exists and contains the sheet value (the §7 page check, `score.page_check`); otherwise the explanation is stored as unverified, and a blank sheet value is never verified.
- Code: `backlog/explain_prompt.py` (L1; not prompt.py, which is a frozen file: changing it would refuse every agent run), `agent.explain_mismatch` (L3), `backlog explain-mismatches --run <run_id> [--yes]` (L5). Input: the field, the sheet value and its page, the register value and its source as shown (`run:<id>` → "approved in run <id> on <date>"), then the packet text as the agent saw it (`=== PAGE N ===`). `max_output_tokens` 1000, `prompt_cache_key` `backlog-explain-v1`, `purpose` register_explain in the ledger (the run's `spent_usd` is unchanged: the ledger is the cost record).
- The command explains every register_mismatch of the run not yet explained, any status but `info` (register_partial and enclosure_naming agree with the register: no call; R2: 62 explained, 54 info); prints the count, the estimate ($0.002 a call) and the budget, asks unless `--yes`; refuses if any flag holds another `explain_version`; stops before a call whose worst case would pass $0.25 for the command. A failed call (API error, bad JSON, a reason outside the enum, a missing PDF) leaves that flag unexplained and goes on; two timeouts in a row (a hang) end the command. Exit 0 = all explained, 3 = stopped at $0.25 or at the project's $8.00, 4 = a hang or failed flags (the next command retries them).
- Version `explain-v1:17caf3036f47` (SHA-256 of the instructions + schema: `17caf3036f479652c2ec1b119ef244fb7dd47375759cb1a86551e59618f4230a`).
- Instructions, exactly:

```
A motor datasheet and a plant's parts register disagree on one rated value. You get the field, the value the sheet prints and the page it was read from, the register's value and where the register value comes from, and the sheet's text page by page ('=== PAGE N ==='). Say why they most likely differ, using only that text.
likely_reason:
- sheet_revision: the sheet reads like a different revision of the product data than the register (a changed rating or efficiency, a new design), and nothing on the sheet shows the register's value.
- register_entry_error: the sheet is clear and consistent about its value, and the register's value looks mistyped or copied from another product.
- different_rating_printed: the sheet also prints the register's value, but for another rating, condition or column (another voltage or frequency, a load-table row, a test value).
- unit_or_format: both say the same thing in different units, rounding or notation.
- unclear: the text doesn't show which.
explanation: at most two short sentences, naming what on the sheet shows it. page: the page number (as given) that prints the sheet's value; 0 if none does. Never guess.
```
- Schema (strict, name `register_mismatch_explain_v1`):

```
{
 "type": "object",
 "additionalProperties": false,
 "required": [
  "likely_reason",
  "explanation",
  "page"
 ],
 "properties": {
  "likely_reason": {
   "type": "string",
   "enum": [
    "sheet_revision",
    "register_entry_error",
    "different_rating_printed",
    "unit_or_format",
    "unclear"
   ]
  },
  "explanation": {
   "type": "string"
  },
  "page": {
   "type": "integer"
  }
 }
}
```

### 2.5 Normalise and register compare
- Units stored separately from values: HP (plus kW = HP × 0.7457), V, A, Hz, rpm, %. Multi-rating values keep their order ("230/460", "3.6/1.8"; "//" separates frequency groups).
- **Enclosure:** `value_raw` as printed; `value_norm` = family (TEFC, TENV, TEAO, ODP, …) via the Phase 0 map (XPFC→TEFC, XPNV→TENV, OPSB/OPEN/DP→ODP); `sheets.explosion_proof` = code starts with XP.
- **Register compare,** per field with a register row, rules in this order (first match wins):
  1. Equal (numbers within the strict scorer's tolerances; text exact after case/space normalising) → nothing.
  1b. Every register value matches and the sheet prints more ratings → info flag, cause `register_partial` (Bhargavi, Nov 28; e.g. speed 1755//1465 at 60//50 Hz vs register 1755).
  2. **Enclosure** (never reaches rule 3): same family **and** same explosion-proof status, different code → info flag, cause `enclosure_naming`. Family or explosion-proof differs → `register_mismatch` (queued). CCPX18346T: XPFC (explosion-proof) vs TEFC → queued.
  3. **Load-table value** (only rated_speed_rpm, full_load_current_a, efficiency_full_load_pct, power_factor_pct): the register number appears in a load-characteristics / performance-test table row for the same property (a page whose text has "Load Characteristics" or "Performance", on a line starting with Speed / Line amperes / Efficiency / Power Factor) → `expected_variation`, info. Anywhere else on the sheet does not count.
  4. Otherwise → `register_mismatch` (queued): chosen_value/page = the sheet's value; other_value = register value; other_page 0; detail names the register source.

- **An approved value overrides** (Phase 4 U11, Bhargavi Dec 1): when your records hold a row with source `approved:<date> (<run id>)` for a motor and field (a value a person took or typed in "Check a new datasheet"), the compare uses only the latest such row for that field (a named compare of a run's own values, `--source run:<id>` for revisions, sees every row as stored); the older rows of other sources stay in the table and the change stays in the audit trail (`Store.register_rows`).

### 2.6 Register loading
- `backlog register-load dev` → reads `$BACKLOG_DEV_DIR/<catalog>.json` (Baldor product JSON), maps labels → fields with Phase 0 `KEY_MAP`, joins multiple values with " ; " (same as Phase 0 `answer_key()`), source = "Baldor product database (saved Nov 26)".
- `backlog register-load csv <file>` → columns `catalog,field,value,source` (for a plant's own register).
- `backlog register-load run <run_id>` (Phase 4 U4) → each done sheet's field values as they stand after review (reviewer resolutions included), source `run:<run_id>`; left out: empty values and fields with an open contradiction or check_fail (not accepted yet; an open register_mismatch doesn't count, it is about the register). Shown as "approved in run <id> on <date>" (the run's finish date).
- `backlog register-load --sealed` → refuses unless `eval/sealed.lock` exists; then same as dev from `$SEALED_KEYS`.
- `backlog register-compare <run_id> [--source S]` → re-runs §2.5 on stored results (code only, $0); replaces code-made flags, keeps resolved ones. With `--source`, only that register's rows count and only its own flags are replaced (revisions: `--source run:full-42060e7`; dev, plant and sealed rows, flags and register values are left as they are). `run:` rows are compared only when named with `--source`: never by a run, rederive or a plain register-compare, which also leave the `run:` flags alone.

### 2.8 Check a new datasheet (Phase 4 U11)
`POST /sheets/check` (multipart `file`: one PDF ≤ 20 MB, refused 415/413 before anything is sent; saved to `DATA_DIR/uploads/<sha256[:16]>/`; returns `CheckUploadOut`: file, pages, your records, estimate) · `POST /sheets/check/{upload_id}/run` (COSTS MONEY: a 1-sheet folder run `check-<commit>-<id[:8]>`, refused like `POST /runs`; an upload already checked at this commit returns its run) · `POST /sheets/check/runs/{run_id}/explain` (COSTS MONEY: `explain-mismatches` for that run) · `GET /sheets/check/runs/{run_id}` (`CheckResultOut`: differences = open register_mismatch items with their explanation, same = fields whose register value matches, others = the sheet's own queued items, decided) · `POST /sheets/check/runs/{run_id}/decide` (`keep` = resolve `other`; `take` = resolve `accept` + one register row; `edit` = resolve `edit` + one register row; register source `approved:<date> (<run id>)`; one audit row each). Live only (`backlog/api/routes_check.py`).

## 3. API (FastAPI)
| Method | Path | Purpose |
|---|---|---|
| GET | /corpora | prepared corpora with sheet counts (baldor 3,433; dev 26; xvendor 168, 50 keyed) |
| GET | /register | register sources in the store with row and catalog counts (Start screen) |
| POST | /runs/estimate | {corpus: baldor|dev, or folder: a local path; trial_n?} → run id, found, AC list / DC-or-unclear / in no manifest, not a motor datasheet, duplicates, missing, with/without text, register rows matched, sheets, est $, budget left, over_budget, the formula's `usd_per_sheet` and `margin` (shown on the Start screen), `blocked` (the refusal a start would get now: dirty tree / frozen files / a run or the ledger lock; `POST /runs` checks again): `backlog run`'s formulas; the PDF scan is cached in DATA_DIR/cache/scan.json (the first one of a corpus is slow; Phase 3 plan D18) |
| POST | /runs | start {corpus or folder, concurrency, trial_n?} → 202 + run id; the run runs in the API process on its own thread (one at a time). 409, like `backlog run`: uncommitted backlog/ or frozen files changed, estimate over the budget left, the run exists, another process holds the ledger lock. Every POST needs the header `X-Backlog: 1` and, when the browser sends an Origin, one on this machine (403 otherwise: no other website can start or resume a run). Stopping `backlog serve` pauses, then cancels, its run |
| GET | /runs/{id} | summary: counts by status, $ spent, $/sheet, cached %, flags by type and cause |
| GET | /runs/{id}/events?from=n | SSE tailing the run's events.jsonl; each message's `id` is its line number, and `from` (or the Last-Event-ID header) resumes after that line, nothing lost or repeated (Phase 3 U3: `t` can't mark a resume point, a sheet_done and its cost event share one); `sheet_done` enriched to a FeedRow from the store (values + agent trail, plan D7); heartbeat every 15 s; ends after a final status: `tool_call {sheet_id, catalog, turn, tool, note}`, `sheet_done {row}`, `cost {spent, per_sheet, cached_pct}`, `status {running|paused|paused_budget|done|failed}`, `notice {kind: slow|rate_limited|retrying|recovered, detail, sheet_id}` (03 §7 banners, plan D12) |
| POST | /runs/{id}/pause · /resume | pause: a run started from the screens (409 otherwise; a CLI run pauses with Ctrl+C); resume: the same refusals as `run --resume` (409 for paused_budget) |
| GET | /runs/{id}/sheets?status=&cursor=&limit= | FeedRows, newest finished first, keyset-paged (`next_cursor`); Live table + Errors filter |
| GET | /sheets/{id} | fields, flags, agent timeline (tool_calls), cost; each info flag carries its trail group (`info_category`), and a flag a code filter changed carries `ember_original` (Ember's type, cause, cause label, detail) |
| GET | /sheets/{id}/pages/{n}.png | page render, 1600 px wide (pypdfium2; cached at DATA_DIR/pages/<sha>/<n>.png) |
| GET | /sheets/{id}/pages/{n}/boxes?text= | rectangles (0–1, page-relative, top-left origin) of every match of `text` on that page as a whole token (case-insensitive, spaces collapsed; "F" never boxes the f of "Field", "60" boxes "60HZ" but not "600"); text drawn invisible or white, off the page or on a rotated page gets none; empty if none. Every pdfium call in the API process holds one lock (pdfium is not thread-safe) |
| GET | /sheets/{id}/pdf | the sheet's PDF from this machine (live only; replay links to `sheets.source_url`, Phase 3 plan D15) |
| POST | /register/load | form `source=dev`, or `source=csv` + a file (`catalog,field,value,source`); sealed rows only via the CLI (no HTTP path; a CSV with source "sealed" is refused) |
| GET | /sheets/{id}/trace | the sheet's public trace (packet text hashed) |
| GET | /queue?run=&type=&field=&cause=&vendor= | open queued flags as **items** (one per sheet + field + type + value pair; Page B lists every other page), grouped type → cause with item counts and pattern counts (sheets with the cause / done sheets); each cause carries `applied` (its latest pattern action not undone: bulk_id, n_items, n_flags, undoable; such a cause is listed even with no open card left); each item carries the linked open register_mismatch, the enclosure meanings (normalise) and, for check_fail, the recorded check results (Phase 3 plan D3, D4, D11) |
| POST | /flags/{id}/resolve | {action: accept|other|edit|not_in_doc, value?} → resolves the flag's queue item (every open flag with the same sheet, field, type and value pair, plan D3), one audit row per flag; 409 if not open (Skip is UI-only) |
| POST | /patterns/resolve | {run, type, cause, action: accept\|other\|not_in_doc} → every open card of that pattern (Phase 4 U3), one audit row per flag with a shared `bulk_id`; 409 if none open → {bulk_id, n_items, n_flags} |
| POST | /patterns/undo | {bulk_id} → reopens those flags with their earlier values, one `undo` audit row each; 409 if undone already or one of its fields was touched since (another card on it reviewed, or its value changed) → {bulk_id, n_flags} |
| GET | /exports/{run}/{kind}?include_queued= | register.csv, register.xlsx, maximo.csv, maximo.xlsx, queue.csv, report.md, trace.jsonl; rewritten first when the store changed since they were written; include_queued (Maximo only) serves `maximo_incl_unverified.csv/.xlsx` from `exports/<run>/with-queued/`: queued values too, a REVIEW_STATUS column (accepted / unverified); the default maximo files never change (plan D2; Bhargavi, Nov 29) |
| GET | /runs/{id}/maximo-preview?catalog=&limit=10 | the first rows of the run's maximo.csv (as written, after the same refresh as the download) for one ASSETNUM: the Export preview |
| GET | /budget | spent (ledger), stop, left |
| GET | /evidence | everything 02 §4.6 shows, each number with its source file in the repo: dev (3-run variance), sealed (strict, per field, key SHA-256 + first commit), flags by type, cross-vendor per layout, baseline vs agent (+ CCPX18346T and the WEG sheet per field), flag precision (per flag and per cause, page links), physics-check tests, cost from the ledger (total, $/sheet, per 1,000 sheets, cached share, tokens by type), Phase 0 ablations |

Agent-trail chip text = `tool_calls.note` (the search count is every matching line; Phase 0 counted output lines, so more than 15 hits showed 16): `check: all pass` · `check: 1 not passed [rated_speed_vs_synchronous:REVIEW]` · `search 'FLA' → 3 lines` · `page 4`; then one chip per flag (`⚖ judgement`, `🖼 image`, `⚠ contradiction`).

## 4. Exports
- **Register (CSV/XLSX):** one row per sheet: catalog, vendor, each field (normalised + unit), page per field, state per field, explosion_proof, flags count, source file sha256.
- **Maximo spec CSV:** ASSETNUM (catalog no. until tags are matched), CLASSSTRUCTUREID ("MOTOR-AC" or "MOTOR-DC" by motor type), ASSETATTRID (RATEDHP, VOLTAGE, FLA, RPM, POLES, FRAME, ENCLOSURE, EFF, INSCLASS, SF, PF, PHASE, NEMADESIGN, FREQ), ALNVALUE, NUMVALUE, MEASUREUNITID. Single numeric value → NUMVALUE; multi-rating ("230/460") or text → ALNVALUE. Accepted values only by default. The include-queued option writes separate `maximo_incl_unverified.csv/.xlsx` with queued values too and a 7th column REVIEW_STATUS (accepted / unverified).
- **Queue CSV:** queued flags (open and resolved) with values, pages, actions.
- **Report (MD):** run summary, cost, cached share, flags by type and cause.
- **Public trace (trace.jsonl):** every API request/response with keys removed and the **packet text replaced by `{sha256, pages}`** (GATES Nov 28 §6). Full traces stay in `DATA_DIR/traces/`.

## 5. Budget and reliability
- Prices: input $0.10/M, cached input $0.004/M, output $0.50/M (reasoning counted in output).
- Ledger opens at the Phase 0 spend, $0.1576. **Hard stop $8.00** in `ember.py`; estimate before every run (§3, ×1.10 margin); at the stop the run pauses and can't resume.
- **Spend:** $0.29 by Nov 28 14:00 (Phase 0 + eval-dev runs). **Still planned:** trial 100 $0.10 · full run 3,433 ≈ $4.77 (agent-v4.1 corpus re-trial $0.00139/sheet; limit $5.50, Bhargavi Nov 29) · sealed $0 (scores full-run outputs) · cross-vendor ~100 $0.10 · register explanations (P1) $0.10 · computer-use clip ≈ $0.10 · demo reruns $0.20 · spare $0.30 → **≈ $4.20 + $0.29 = ≈ $4.49; ≈ $3.50 headroom; pumps TBD after the data hunt**. Estimates use `EST_USD_PER_SHEET = 0.0014`.
- 90 s timeout; retry 429/500/503 with Retry-After; two hangs in a row → sheet status=error, retried at the end; every hang recorded as billed at **$0.002** (Phase 0 used $0.001; raised on purpose, agent calls are larger).
- Concurrency 32 (rate limit 3,000 RPM; ~4 s per sheet → ~8 sheets/s → full run ~7 min). Back off on 429s.

## 6. Replay format (`web/public/replay/`)
Committed (Phase 4 U1). Several runs (Phase 4 U6b): `index.json` = `{default: <run_id>, budget (as GET /budget at export), runs: [{id, label, corpus, n_sheets, sheet_ids}]}` (the full run is the default; `sheet_ids` lets /sheet/<id> find its run, ids being unique across runs; U6b). A values-only run (the cross-vendor run, 02 §5) has no pages, boxes, lines or traces and one folder `runs/<run_id>/` per run holding the files below; `evidence.json` sits at the top level. Every file < 10 MB, total < 150 MB (CI checks; no gzip: Pages compresses in transfer).
| File (per run) | Shape |
|---|---|
| `run.json` | same as `GET /runs/{id}` + `replay: {recorded_at, duration_s, budget (as GET /budget at export), pages: {sheet_id: [rendered page numbers]}, lines: [sheet ids with a lines file], traces: [sheet ids with a public trace]}` (Phase 3 U6: the replay site has no API) |
| `events.jsonl` | the SSE events with `t` (seconds from start), in order; `sheet_done` enriched to FeedRows |
| `sheets/<sheet_id>.json` | same as `GET /sheets/{id}` |
| `start.json` | (Phase 4 U12) the Start screen's numbers before the run: `{est_usd, spent_usd, n_found, ac, dc_or_unclear, records: [{source, sheets}]}` from the store and the manifests; the public link opens on Start and plays the chosen run |
| `maximo_preview.json` | `{catalog, rows}`: the Export preview's motor and its maximo.csv rows |
| `exports/` | the run's small export files as written at export time: maximo.xlsx/.csv, maximo_incl_unverified.xlsx/.csv, register.xlsx/.csv, queue.csv, report.md (not the full token trace) |
| `queue.json` | same as `GET /queue?run=` |
| `evidence.json` | same as `GET /evidence` (added in Phase 4) |
| `pages/<sheet_id>/<n>.png` + `pages.txt` | renders for the ~40 demo/evidence sheets only, each with its vendor PDF URL |
| `boxes/<sheet_id>/<n>.json` | precomputed highlight rectangles for those pages (text → rects) |
| `lines/<sheet_id>.json` | for sheets without renders: `{field: [{page, value, line}]}`, the source text line of each queued value on each of its pages (replay fallback, 03 §5; keyed by field so equal values can't collide) |
| `traces/<sheet_id>.jsonl` | public traces (packet text hashed) for the demo sheets |

## 7. Evaluation harness
| Command | Set | Rules |
|---|---|---|
| `backlog eval-dev` | 26 dev sheets | Any number of times. Writes `eval/dev_<commit>.md`: summary table (same columns as Phase 0 summary.md), per-field table, page-check rate, **every queued flag**, cost/cached share. Committed as `eval(dev): …` |
| `backlog eval-sealed --run <full_run_id>` | all 200 sealed | Verifies SHA-256 (eval/SEALS.md); run must have prompt_version = the frozen tag (agent-v4.1 as of Nov 29); scores that run's outputs ($0); reports per sheet how many fields had a key value (so a label the KEY_MAP doesn't know shows up as 'unscored', never silently); writes `eval/sealed_results.md` + `eval/sealed.lock`; refuses if the lock exists. **After the lock, the key file is committed** to `eval/` so anyone can check its SHA-256 against the seal |
| `backlog eval-xvendor --run <id>` | cross-vendor motor sheets (168 run, 50 keyed: GATES) across 4 layouts: AutomationDirect cut sheets, WEG, TECO, IronHorse data sheets (unkeyed) | Keys written independently by two Claude agents (not Ember; fresh context, PDFs only, blind to each other); every difference between them was formatting (750/750 fields equal under the scoring rules; 729/750 with units ignored, 21 notation differences settled by rule; keying rule (2) also cut WEG 00218ET3EBM56CFL-S to its 60 Hz column); 5 agreed sheets audited by a third agent, 0 errors, sealed by `backlog xvendor-seal` (eval/xvendor/SEALS.md) and committed **and pushed before** the run; verifies the SHA-256, writes `eval/xvendor.lock`, refuses if the lock exists (as eval-sealed); results per layout |
| `backlog baseline` | dev + sealed + xvendor | Template parser (Claude Code; no model): regex over Baldor "Label \| value" lines in the packet text, rebuilt from the PDFs with the frozen v4.1 intake (each PDF's SHA-256 must equal the stored sheet's, else stop); same scorer; `--dev-run` (a saved eval-dev run, labelled with its prompt version only if prompt, tools, physics, intake, agent and config hash-match that tag, else "prompt version not verified") and `--sealed-run` (must be the run `eval/sealed.lock` names); `eval/baseline_results.md` + `eval/baseline/<code>.json` per scored sheet |
| `backlog flag-sample --run <id>` | 30 flags drawn (seed 20261128, simple random) from **all** queued flags of the run after the flag filters, **regardless of status** (so resolving items later can't change the draw) | Exports a CSV for hand checking against the PDF; precision per flag and per cause, published with page links. Pool = queued-type flags whose status isn't `info` (filters and register flags that agree with the register are info); the unit is the flag. Recorded once in `eval/flag_sample_draw.json` (pool ids + SHA-256, the 30 ids, commit); `--score` refuses a CSV that doesn't hold exactly those 30; precision with a Wilson 95% interval, per type and type · cause (rows under 10 marked as too few); `real` defined per type in `eval/flag_sample.md` |
**Scorer** = Phase 0 strict scorer (exact value sets; extra-but-printed reported separately). **Page check** (new, reported separately, not part of accuracy): a value's numbers appear in the text of its stated page, or the field is marked from_image.

## 8. Computer use (F17, Phase 5): Ember enters checked values into a real CMMS screen
- **Tool:** Meta's built-in computer tool (`{"type":"computer", …}` in `tools`, per Meta's API docs as read by Claude Code on Nov 28; exact parameters to be confirmed from the docs before coding). Ember returns `computer_call` actions; our driver executes them and sends back `computer_call_output` with a screenshot. Limits per Meta's docs (to confirm): ~29 call/output pairs per stateless replay, screenshots ≤ 25 MiB.
- **Driver:** `backlog/computer.py`, runs on Bhargavi's Windows machine: screenshot → action (click, type, key, scroll) → screenshot, nothing else; stops after N steps or on any dialog it doesn't expect.
- **Target:** a **real** CMMS running locally with a test database (candidates: an open-source CMMS such as openMAINT or Atlas CMMS; chosen with Bhargavi in Phase 5). Never a fake page made to look like Maximo.
- **Task:** open one asset (a clean, fully accepted sheet picked from the full run after R2, so it is in the replay), fill the spec fields from the register export, save. Values come only from accepted fields.
- **Every call goes through `ember.py`** (budget + ledger), every step is in the public trace (screenshots kept locally, hashed in the public trace). Budget ≈ $0.10.
