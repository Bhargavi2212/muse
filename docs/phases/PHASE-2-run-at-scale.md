# Phase 2 spec v2: Run at scale

Owner: Claude Code builds; Bhargavi approves the plan, runs every paid command, inspects the trial sheets with the planning chat. Starts only after the frozen prompt tag **`agent-v4`** exists (Phase 1 done: variance table committed, tag pushed).
v2 (Nov 28, 14:10 ET) replaces v1: it starts from what Phase 1 actually built, uses agent-v4's measured cost, and closes gaps found in review (§8).

Read first: `../../CLAUDE.md`; `../07-ENGINEERING-STANDARDS.md` (all); `../03-APP-FLOW.md` (all); `../04-TRD.md` §2.3, §2.5, §2.6, §3 (event shapes), §4, §5, §7; `../05-BACKEND-SCHEMA.md` (all); `../06-IMPLEMENTATION-PLAN.md` Phase 2; `../GATES.md` Nov 28 entries; the Phase 1 code (`backlog/`), which is the starting point.

## 0. How this phase runs
Claude Code writes `docs/phases/PHASE-2-plan.md` (per unit: files, layer, tests, questions) → Bhargavi approves → one unit per commit, tests first, 07 §11 definition of done each → Bhargavi runs the paid runs in order (§4), each after a commit → done-when (§5) → tags `full-run`, `sealed-eval`.

## 1. Why this phase matters for winning
It spends the real money (≈ $3.4) and produces the numbers every screen, the video and the write-up show: full-run flags, sealed accuracy (scored once, never re-done), cost per sheet, cached share. It must be **boringly reliable**: resumable, budget-safe, every call traced. **No agent behaviour changes**: the prompt is frozen at agent-v4. Any change would mean a new version, eval-dev × 3 again, and Bhargavi's approval.

## 2. Starting state (from Phase 1)
Built and tested: `config.Settings`, `errors`, `models` (`SheetResult`, `ToolCall`, `ApiCallRow`, …), `logging_setup`, `physics`, `prompt` (agent-v4), `tools`, `intake` (incl. `load_manifests`, `manifest_motor_type`, `page_texts`), `ember` (`session()` context with **one spending process per ledger lock**, `call()`, `Ledger`, `public_trace`, per-sheet cost in `Session.by_sheet`), `agent.run_sheet(pdf, *, run_id, sheet_id, motor_type_fallback) -> SheetResult`, `score`, `evals/eval_dev` (per-sheet JSON files + atomic writes + resume) and `evals/report`, `cli` (eval-dev). Reuse these; don't fork them.

## 3. Work units (each = one commit; layer per 07 §2; tests in 07 §6 folders)

### U1. Store (L2)  `feat(store)`
- `backlog/store.py`: SQLite (WAL) at `DATA_DIR/backlog.sqlite`, exactly the tables of 05 §1, created on first use (no migrations framework). **One writer task**; readers open their own connections (07 §3).
- Typed query helpers for the runner, register, exports, evals and (Phase 3) the API: create run, upsert sheet, write a `SheetResult` (sheet + 15 fields + flags + tool_calls), set states, list queue, resolve flag (+ audit), runs summary.
- Tests (`tests/unit/test_store.py`): every invariant in 05 §3; a resolve writes one audit row; skip writes none; no sealed register row without `eval/sealed.lock`.

### U2. Ember → store; eval-dev on the store (L2/L4)  `refactor(ember)`
- `on_api_call` writes `api_calls` rows (with `run_id`, `purpose`). `eval-dev` creates a run row (corpus=dev) and stores its sheets, while keeping its per-sheet JSON files and resume behaviour.
- Test: on a fixture run, `eval/dev_*.md` is **byte-identical** before and after the change; api_calls sum == the run's ledger lines.

### U3. Corpus intake (L1)  `feat(intake)`
- Corpus `baldor` = PDFs in `CORPUS_DIR` whose catalog is in `CORPUS_MANIFEST` ∪ `DC_MANIFEST` (expect **3,433**; any missing PDF is listed, not fatal). Corpus `dev` = the 26. `--folder <path>` = any PDFs; no HP/kW **and** no RPM in the first 3 pages' text → `unsupported` ("not a motor datasheet").
- Duplicates (same sha256 within a run) → `duplicate`.
- Motor-type fallback via `manifest_motor_type` (None → `unknown`, as in Phase 1).
- **Trial selection** (§4 R1): `select_trial(n, seed, include_dc, exclude: set[str])`, deterministic.
- Tests: unit on temp folders (non-motor PDF → unsupported; duplicates; trial selection is deterministic, respects exclusions and DC count); data test: real corpus count 3,433.

### U4. Events (L2) + runner (L4)  `feat(runner)`
- `backlog/events.py`: event types exactly TRD §3 (`tool_call {sheet_id, catalog, turn, tool, note}`, `sheet_done {row}`, `cost {spent, per_sheet, cached_pct}`, `status {…}`), an in-process bus, and an appender writing every event with `t` (seconds from run start, injectable clock) to `DATA_DIR/runs/<run_id>/events.jsonl` (replay plays this in Phase 3).
- **Agent hook:** add one keyword to `agent.run_sheet`, `on_tool_call: Callable[[ToolCall], None] | None = None`, called after each tool runs (no behaviour change). (07 §2.1 already lists it.)
- `backlog/runner.py`: `run(run_id, sheets, *, concurrency) -> RunSummary` inside **one** `ember.session` (the ledger lock allows one spending process). Async pool, default concurrency 32; per-sheet status `queued → running → (retrying) → done | error`; errors retried once at the end.
- Pause (finish current sheets → `paused`) / resume. **Ctrl+C = graceful pause**: current sheets finish or are marked for redo, the ledger lock is released, status `paused`. `backlog run --resume <run_id>` redoes running/retrying/error sheets only.
- Budget: `BudgetStop` → `paused_budget` (final; resume refused).
- Tests (`tests/integration/`, `fake_ember`): 50 fake sheets with random latencies finish with correct statuses; cancel mid-run → resume finishes the rest with **zero** repeat API calls for done sheets (checked in api_calls); `BudgetStop` → paused_budget and resume refused; a crashing sheet is retried once then error; events.jsonl ordered by `t` with one `sheet_done` per done sheet; after Ctrl+C the lock file is gone.

### U5. Normalise + derived fields (L1 + store write)  `feat(normalise)`
- Units split; HP → kW; enclosure `value_raw` / `value_norm` (family) / `sheets.explosion_proof` (TRD §2.5).
- Final motor type: Ember's if not "", else the fallback; `motor_type_source`; Ember ≠ manifest-AC → code info flag (judgement, cause other, both values).
- Per field: `page_check` (Phase 1 `score.page_check`, page text Ember saw), `from_image` (an image_read flag on the field), `judgement` (a judgement flag), `state` (05 §1). `sheets.catalog_extracted` = Ember's catalog_number normalised; if ≠ `catalog_file`, a note is logged (03 §7).
- Tests: XPFC → TEFC family + explosion_proof; OPSB → ODP; motor-type disagreement flag; page_check/from_image/judgement/state derivations on fixture finals.

### U6. Register load + compare (L4)  `feat(register)`
- `register-load dev | csv <file> | --sealed` exactly TRD §2.6 (`--sealed` refuses without `eval/sealed.lock` → `SealViolation`, exit 5).
- Compare rules 1–4 in order (TRD §2.5); `register-compare <run_id>` re-runs on stored results ($0), replacing code-made flags and keeping resolved ones.
- Tests (must exist): **CCPX18346T** XPFC vs register TEFC → `register_mismatch` queued, never downgraded; OPSB vs ODP → info `enclosure_naming`; speed 1757 found in a "Load Characteristics" Speed row → `expected_variation`; poles 4 vs register 6 with a "6" elsewhere on the sheet → still `register_mismatch`; `--sealed` without lock → refused; re-compare keeps a resolved flag.

### U7. Exports (L4)  `feat(exports)`
- Register CSV + XLSX (openpyxl), Maximo CSV (MOTOR-AC / MOTOR-DC; single numeric → NUMVALUE; multi-rating/text → ALNVALUE; accepted only by default; `unknown` motor type → class MOTOR-AC with a report line counting them), queue CSV, `report.md` (summary, cost, cached share, flags by type and cause, pattern counts like "perf-header enclosure: N of M sheets", a one-line note that the full run is a single run and dev variance is in `eval/dev_variance_agent-v4.md`), public `trace.jsonl` (`ember.public_trace`).
- Tests: Maximo CSV round-trips through `csv`; every file written for a fixture run; public trace has no packet text, no page `file_data`, no `Authorization`.

### U8. CLI (L5)  `feat(cli)`
- `backlog run --corpus baldor|dev | --folder <path> [--trial N --seed S --include-dc K --exclude-sealed --exclude-dev] [--resume RUN_ID] [--concurrency N] [--yes]`, `backlog status [RUN_ID]`, `backlog export RUN_ID`, `backlog register-load …`, `backlog register-compare RUN_ID`, `backlog eval-sealed --run RUN_ID`.
- `run` prints sheets found (AC / DC-or-unclear / duplicates / unsupported / register rows matched), the estimate (`n × EST_USD_PER_SHEET × 1.10`) and budget left, then asks `y/N` (skip with `--yes`). Refuses (`DirtyTree`, exit 6) with uncommitted changes in `backlog/`, or if `PROMPT_VERSION` ≠ the version tagged `agent-v4`.
- **`EST_USD_PER_SHEET = 0.0014`** (agent-v4.1 corpus re-trial measured $0.00139/sheet, rounded up; was 0.00100 at agent-v4; Bhargavi Nov 29).
- Tests: CliRunner for each command's happy path and its refusal path (exit codes per 07 §4).

### U9. eval-sealed (L4)  `feat(eval)`
- TRD §7: verify SHA-256 of `SEALED_KEYS` and `eval/eval_codes.json` against `eval/SEALS.md` (mismatch → `SealViolation`); the run must be a full baldor run at the agent-v4 commit and contain all 200 codes. **Error sheets are scored, not skipped:** every key field counts as missing, and they're listed.
- Output `eval/sealed_results.md`: overall strict accuracy (+ enclosure mapping), per field, **AC vs DC**, per-sheet `n_key_fields` / `unscored_fields` / `unknown_key_labels` (DC labels the KEY_MAP misses show up here), error sheets, agent stats on the 200 (flags by type, tool calls, cost). Then `eval/sealed.lock` (run id, commit, hashes, timestamp). Refuse if the lock exists.
- After Bhargavi runs it: copy the key file into `eval/`, commit `eval(sealed): …`, push.
- Tests: wrong hash → refuse; lock present → refuse; run missing codes → refuse; an error sheet counts as missing; a test greps the package so only `eval_sealed.py` and `register.py` (`--sealed` path) reference `sealed_keys`.

## 4. Paid runs (Bhargavi runs; in this order; each after a commit; commit hash stated first)
| # | Command | Cost | Then |
|---|---|---|---|
| R0 | `uv run backlog register-load dev` | $0 | 26 dev keys loaded (14 of those motors are in the corpus, so the full run compares them) |
| R1 | `uv run backlog run --corpus baldor --trial 100 --seed 20261128 --include-dc 12 --exclude-sealed --exclude-dev`; **press Ctrl+C once mid-run, then `--resume`** | ≈ $0.10 | Bhargavi + planning chat inspect **all 12 DC sheets** and 10 random AC sheets against the PDFs (motor_type, DC checks, values, flags), and check resume made no repeat calls. Any problem → Bhargavi decides (a prompt change = agent-v5 + eval-dev × 3 + R1 again). |
| R2 | `uv run backlog run --corpus baldor --yes` (3,433) | ≈ $3.30 (estimate ≈ $3.78) | `uv run backlog export <id>`; open maximo.csv in Excel, register.xlsx, report.md |
| R3 | `uv run backlog eval-sealed --run <R2 id>` | $0 | commit results + lock + key file; push |
| R4 | `uv run backlog register-load --sealed` then `uv run backlog register-compare <R2 id>` | $0 | re-export; the queue now has register mismatches on the 200 |

## 5. Done when
1. 07 §11 for every unit; CI green on push; every test named above exists.
2. R1: resume made zero repeat calls for done sheets (api_calls); DC + AC inspection verdict written to GATES.
3. R2: status done (or every error sheet listed with its trace, errors ≤ 2%); **R2 spend ≤ $5.50** (Bhargavi, Nov 29; projected ≈ $4.77); ledger total matches Meta's Usage page within a few cents (Bhargavi checks).
4. R3: `eval/sealed_results.md`, `eval/sealed.lock` and the key file committed; numbers reported as they are.
5. R4: register compare done; CCPX18346T's register_mismatch is in the queue.
6. Exports open: maximo.csv in Excel, register.xlsx, report.md.
7. Tags: `full-run` on the commit R2 used; `sealed-eval` on the R3 results commit; pushed.

## 6. Out of scope here
FastAPI endpoints and the web app (Phase 3; the store's query helpers are built to serve them), replay export (Phase 3), baseline, cross-vendor, flag-precision sample, Evidence (Phase 4), pumps, computer use.

## 7. Ask Bhargavi (don't decide) if
- R1 shows any DC or AC problem (a prompt change is a new version and needs her go).
- R2's estimate exceeds $5.50, or errors exceed 2% of sheets.
- Sealed accuracy differs from dev (96.9%) by more than 3 points: report it; **tuning after the seal is not allowed**.
- Anything here contradicts the docs or the Phase 1 code.

## 8. What changed from v1 (review, Nov 28 14:10)
Cost and limits from agent-v4 ($0.00096 → estimate constant $0.00100; R2 ≈ $3.30, limit $4.00, was $2.61/$3.00) · starting state = Phase 1 code (reuse ember.session's ledger lock: the runner runs in one spending process) · `on_tool_call` hook in `agent.run_sheet` for live tool_call events (07 §2.1 updated) · Ctrl+C = graceful pause that releases the lock · `--exclude-dev` (v1's §3 excluded dev but no flag did) · U5 now also derives `page_check`, `from_image`, `judgement`, `catalog_extracted` (05 columns v1 left unfilled) · eval-sealed scores error sheets as missing instead of refusing, and reports AC vs DC · Maximo class for `unknown` motor type · layer per unit and test folders per 07.
