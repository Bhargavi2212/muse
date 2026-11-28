# Phase 1 spec: Core agent

Owner: Claude Code builds; Bhargavi approves the plan, runs paid commands, checks flags by hand. Written Nov 28 by the planning session.
Read first: `../../CLAUDE.md` (all), `../07-ENGINEERING-STANDARDS.md` (all), `../04-TRD.md` §1.2–1.3, §2 (all), §5, §7; `../05-BACKEND-SCHEMA.md` §3; `../06-IMPLEMENTATION-PLAN.md` Phase 1 + §1.1; `../GATES.md` "Decisions Nov 28" (all entries).

## 0. How this phase runs
1. **Plan:** Claude Code reads this spec + the docs above, then writes `docs/phases/PHASE-1-plan.md`: for each work unit below, the files it will touch, the tests it will write, and every question or conflict it found. **No code before Bhargavi approves the plan.**
2. **Build:** one work unit at a time, tests first, one commit per unit (CLAUDE.md §5). After each unit: tests green, commit, short report.
3. **Run:** Bhargavi runs the two paid commands (§3). Claude Code never does.
4. **Gate:** the acceptance checks (§4) pass → `eval(dev)` commit → tag the frozen prompt version (`agent-vN`; agent-v4 as of Nov 28) → push. Only then Phase 2.

## 1. Why this phase matters for winning
Everything after this (the paid full run, the sealed eval scored once, every number in the video) is produced by the prompt and code frozen here. A mistake found after Phase 2 can't be fixed without re-running and re-explaining. This is the last cheap place to be wrong.

## 2. Starting state (Nov 28, 10:30 ET)
- Committed: only `40c9059` (eval/SEALS.md).
- Untracked: `backlog/{agent,config,ember,intake,physics,score,tools,__main__}.py` drafted by Claude Code against the **old** build spec (e.g. `PROMPT_VERSION = "v3"`, paths in `config.py` not per TRD §1.3, no DC branch, no motor_type, no tests). `tests/fixtures/dev_drafts.json` exists. `.gitignore` only has the mockup-pages line. `docs/` and `CLAUDE.md` are untracked.
- **First job of the plan:** for each drafted module, list what differs from the current docs (TRD v2, schema v2) and whether it will be kept, changed or rewritten. Nothing drafted is trusted until it has tests.

## 3. Work units (each = one commit, in this order)

### U1. Repo foundation  `docs(docs)` ×2, `chore(repo)`, `chore(ci)`
- First, commit docs + mockups, then CLAUDE.md, as **separate** `docs(docs)` commits (as they are now; Claude Code doesn't rewrite them).
- Per 07 §1, §3, §9, §10: `pyproject.toml` (package, console script `backlog = backlog.cli:app`, ruff + mypy + pytest config, markers `data`), `uv.lock`, `.python-version` (3.12), `.editorconfig`, `LICENSE` (MIT), `.env.example` (TRD §1.3, no values), `.pre-commit-config.yaml` (ruff, ruff-format, mypy, gitleaks, large files, forbid pdf/.env/sqlite), `.github/workflows/ci.yml` (backend jobs now; web jobs added in Phase 3).
- `.gitignore`: `.env`, `.venv/`, `data/`, `runs/`, `traces/`, `ledger.jsonl`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/`, `.mypy_cache/`, `node_modules/`, `dist/`, `*.sqlite*`, `*.pdf`, `docs/mockups/pages/`. `.gitattributes`: `eval/** -text`.
- L0 modules: `config.py` (U3), `errors.py` (07 §4), `models.py` (shared types used by this phase), `logging_setup.py` (07 §5).
- `tests/` layout per 07 §1.1 (`unit/`, `integration/`, `data/`, `fixtures/`, `conftest.py` with `fake_ember` and settings override) and **`tests/unit/test_layers.py`** (07 §2: fails on any upward import).
- Tests: `git check-ignore` on `.env`, `data/x.sqlite`, `a.pdf`; layer test passes; `uv run pytest -q` green on an empty suite; pre-commit runs clean on the repo.

### U2. Research copy + seal wording  `docs(eval)` + `chore(research)`
- Copy from `$PHASE0_DIR`: `run_phase0.py`, `agent_phase0.py`, `planted_errors.py`, `cc_collect.py`, `summary.md` → `research/phase0/`. No data, no runs, no PDFs, no `.env`.
- At the top of `research/phase0/run_phase0.py` `download()`: a comment stating it was tried once with an identifying User-Agent, Baldor blocked it, and the keys were saved by hand (GATES Nov 28 §10). No other edits to research files.
- `eval/SEALS.md`: a **new commit** fixing the wording `eval_sealed.py` → `backlog eval-sealed`, and adding "after the lock, the key file is committed here". Never touch `40c9059`.

### U3. Config  `feat(cli)`
- `backlog/config.py` per TRD §1.3: every external path from `.env` with the documented defaults (`PHASE0_DIR`, `BACKLOG_DEV_DIR`, `CORPUS_DIR`, `CORPUS_MANIFEST`, `DC_MANIFEST`, `SEALED_KEYS`, `DATA_DIR`). `PROMPT_VERSION = "agent-v3"`. Prices, budget ($8.00 stop, $0.1576 opening, $0.002 hang), concurrency 32, timeout 90 s, max tool turns 6, `EST_USD_PER_SHEET = 0.00076`.
- Remove the stale "03-BUILD-SPEC" references in docstrings.
- Test: defaults resolve relative to the repo; `.env` overrides; `SEALED_KEYS` is never opened by importing config.

### U4. Physics  `feat(physics)`
- Port `physics_check` from `research/phase0/agent_phase0.py` **unchanged for AC**. New signature: `physics_check(d: dict, motor_type: str) -> list[dict]` where `motor_type ∈ {"AC","DC","unknown"}`.
- **DC branch** (TRD §2.2): power balance `HP·745.7 / (V·I·η)` in 0.88–1.12 when efficiency is printed, else SKIP; no synchronous-speed, PF, poles or frequency checks; efficiency/SF/insulation ranges still apply.
- **unknown:** run the AC checks; any AC-only check that FAILs becomes SKIP with detail "motor type unknown".
- Tests (all must pass):
  - The 26 dev drafts (`tests/fixtures/dev_drafts.json`), motor_type AC → **0 FAIL, exactly 3 REVIEW** (CFSSP5M3615T-E-G, ECS100T2H5EF4, ECS101M0H1DC4).
  - `tests/test_planted_errors.py` reproduces **exactly**: sync speed 23/23 · currents swapped 14/16 · kW-as-HP 21/23 · efficiency min(99.9, eff+9) 10/23 · current ×10 21/23 · PF/eff swap 0/23 (mutations as in `research/phase0/planted_errors.py`).
  - DC: hand-made cases. 1 HP, 90 V, 10 A, 82.9% → PASS (ratio 1.00); same with 20 A → FAIL; no efficiency → SKIP; a 1800 rpm DC draft never gets a REVIEW.

### U5. Tools  `feat(tools)`
- `run_physics_check` (args: 15 fields + `motor_type`, all strings, strict), `search_document`, `get_page_image`, as TRD §2.2. JSON definitions exported for the request (flat `{"type":"function","name","description","parameters"}`).
- `run_physics_check` maps motor_type "" → the fallback (TRD §2.3) before calling physics.
- `note` strings exactly as TRD §3 (agent-trail chips): `check: all pass`, `check: 1 not passed [rated_speed_vs_synchronous:REVIEW]`, `search 'FLA' → 3 lines`, `page 4`.
- Tests: search returns ≤15 lines with `pN:` prefixes and the "no lines" message; page out of range → "No such page. The packet has N pages."; definitions validate as JSON Schema.

### U6. Intake  `feat(intake)`
- `sha256`, `dedupe`, `info` (pages, has_text), `packet_text` (**must equal** Phase 0's `packet_text` byte for byte), `page_pdf_b64(path, page)`, `load_manifests(ac, dc) -> Manifests` + `manifest_motor_type(catalog, manifests) -> "AC" | "unknown" | None` (manifests passed in so intake stays pure, L1).
- Tests: `packet_text` equals Phase 0's on 3 dev PDFs (skipped with a clear message if `BACKLOG_DEV_DIR` is missing); dedupe on two copies of a file; manifests load and the counts are 3,277 and 156 (skip if missing).

### U7. Ember client + budget  `feat(ember)`
- One function `call(payload, *, purpose, run_id=None, sheet_id=None, turn=None) -> dict`. Before: refuse if `ledger.spent + reserve > $8.00` (raise `BudgetStop`). After: one ledger line (`ts, cost_usd, usage, purpose, run_id, sheet_id, turn, http_status, assumed_billed`) and a callback `on_api_call(row)` (Phase 1: appends to the eval run's `api_calls.jsonl`; Phase 2 plugs SQLite).
- Ledger opens at $0.1576 (first line, written once if the ledger file is new).
- 90 s timeout; retry 429/500/503 with Retry-After; 2 hangs → raise `EmberHang`; every hang = $0.002 billed.
- Trace: request + response per turn to `DATA_DIR/traces/<run_id>/<sheet_sha>.jsonl`, `Authorization` removed. A public-trace writer that replaces the packet text with `{sha256, pages}` (TRD §4).
- Key from `.env` first, then the environment variable; print only the last 4 chars.
- Tests (httpx mocked, **no network**): budget refusal at the stop; reserve prevents two parallel calls overshooting; hang recorded at $0.002; ledger sum == $0.1576 + Σ calls; trace has no `Authorization`; public trace has no packet text.

### U8. Prompt + agent  `feat(agent)`
- Request and loop exactly TRD §2.1 (store false, effort minimal, `prompt_cache_key "backlog-agent-v3"`, tools, `tool_choice "auto"`, strict schema §2.3). Function calls echoed as `{"type":"function_call","call_id","name","arguments"}` then `function_call_output`; `get_page_image` also appends a user message with the single-page PDF as `input_file`. Max 6 tool turns, then one "Stop using tools now and return the final JSON." turn.
- **Prompt:** `backlog/prompt.py` `build_instructions()` produces agent-v3 from the `research/phase0` text with exactly the 5 edits in TRD §2.4 (L1, pure).
- Output: parsed final JSON (schema §2.3), tool-call records (turn, tool, args, result, note, ms), usage totals, cost, seconds.
- Tests: **prompt diff test**: the agent-v3 text equals the Phase 0 `AGENT_INSTRUCTIONS` with exactly those 5 edits and no other difference. Mocked-API tests: a sheet with no tool calls; one physics call then final; image request (user message with `input_file` appended after the outputs); turn limit → stop turn; invalid final JSON → sheet error kept with its trace; schema validation of a final with flags.

### U9. Scorer + page check  `feat(score)`
- Port the **strict** scorer from `research/phase0/run_phase0.py` (`match`, `_clean`, `nums`, `ENCLOSURE_MAP`, `in_document`), unchanged.
- `page_check(field_value, page, page_texts, from_image) -> bool` (TRD §7).
- Per-sheet result also reports `n_key_fields` and `unscored_fields` (fields the answer key has but KEY_MAP couldn't map), so missing labels are visible.
- Tests: re-score Phase 0's saved agent2 outputs for the 26 dev sheets (from `$PHASE0_DIR/runs`, skipped if missing) → **369 correct of 381 = 96.9%**, 2 doc≠DB, 4 extra-but-printed (the published numbers). Page check on synthetic cases.

### U10. eval-dev  `feat(cli)`
- `backlog eval-dev [--limit N] [--dry-run]`: runs the agent on the dev PDFs, concurrency 8, all calls through `ember.py`; writes `DATA_DIR/runs/eval-dev-<commit>/` (per-sheet JSON, `api_calls.jsonl`) and **`eval/dev_<commit>.md`** containing:
  1. Summary table: same columns as Phase 0 `summary.md` (+ page-check rate, cached share, tool calls per sheet, sheets that called the check).
  2. Per-field table.
  3. **Expected-flags table** (06 §1.1): for each expected flag, FOUND / MISSING; then every other queued flag as EXTRA, each with sheet, field, type, cause, chosen/other values and pages. Register-mismatch rows are out of scope until Phase 2.
  4. Info flags by type and cause.
  5. Cost: total, per sheet, max sheet; ledger total after the run.
- `--dry-run`: prints sheets found and the estimate, makes no API call.
- Refuses to run with uncommitted changes in `backlog/` (results must tie to a commit).
- Tests: dry-run makes zero API calls; report builder on a fixture run produces all 5 sections.

## 4. Commands Bhargavi runs (paid)
| Step | Command | Cost |
|---|---|---|
| Smoke | `uv run backlog eval-dev --limit 1` | ≈ $0.001 |
| Full | `uv run backlog eval-dev` | ≈ $0.03 |
Before each: Claude Code confirms everything is committed and states the commit hash.

## 5. Done when (all must hold; any miss → Bhargavi decides the fix, nothing is lowered silently)
1. 07 §11 definition of done for every unit: `uv run pytest -q`, `ruff check`, `mypy --strict backlog` green; pre-commit clean; CI green on push; every test listed above exists.
2. eval-dev (26 dev sheets, agent-v3): **strict accuracy ≥ 96.0%**.
3. **26/26** sheets call `run_physics_check`; **26/26** return a valid final answer.
4. **Cost ≤ $0.0010 per sheet** (average); no sheet > $0.003.
5. **Expected flags:** all 9 in 06 §1.1 FOUND as queued (`contradiction` with the listed cause). Every EXTRA queued flag checked by Bhargavi against the PDF and marked real or false in the report; any false one → prompt fix → `agent-v4` → eval-dev again.
6. Info flags: the 3 PM motors are `judgement / sync_speed`; ECS100T2H5EF4 has `image_read` flags.
7. `eval(dev)` commit with the report and the ledger total; tag **the frozen prompt version (`agent-vN`; agent-v4 as of Nov 28)** on the code commit the report used; push.

## 6. Out of scope here (later phases; don't start them)
SQLite store, runner, register compare, exports, API, web, replay, baseline, cross-vendor, pumps, computer use.

## 7. Ask Bhargavi (don't decide) if
- The prompt diff test can't pass without a sixth edit.
- Accuracy lands between 95% and 96%, or any done-when check misses.
- A dependency won't install on her Windows machine.
- Anything in this spec contradicts the docs.
