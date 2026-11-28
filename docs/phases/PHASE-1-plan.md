# Phase 1 plan: Core agent, rev 2 (APPROVED Nov 28 with review section E)

Written by Claude Code, Nov 28, from `PHASE-1-core-agent.md` (updated 10:43). Docs read end to end: CLAUDE.md, 01-PRD v3.1, 02-UIUX v2.1, 03-APP-FLOW v2, 04-TRD v2, 05-BACKEND-SCHEMA v2, 06-IMPLEMENTATION-PLAN v2, **07-ENGINEERING-STANDARDS v1**, GATES.md (through "Alignment check Nov 28, 10:45"), `PHASE-1-plan-review.md`.
**Approved** by Bhargavi with `PHASE-1-plan-review.md` §E (items marked **[E1]…[E6]**).

**Rev 2 changes** (from `PHASE-1-plan-review.md`). Every changed line below is marked **[B1]…[B8]** for review section B, or **[A]** where a section-A answer changed the plan:
- [A] Q1–Q13 answered; Q13 moves the prompt into `backlog/prompt.py`.
- [B1] U1 is now "Repo foundation": uv, lock, .python-version, .editorconfig, LICENSE, pre-commit, CI.
- [B2] L0 modules `errors.py`, `models.py`, `logging_setup.py` are created in U1.
- [B3] Tests use the 07 layout: `unit/`, `integration/`, `data/` (marked), `fixtures/`, `conftest.py` with `fake_ember`.
- [B4] `tests/unit/test_layers.py` is added in U1, and every later unit keeps it green.
- [B5] `mypy --strict backlog` is green from U1 on, with public signatures as 07 §2.1.
- [B6] Commands are `uv run …` (PowerShell), and dependencies come through uv.
- [B7] Each unit's definition of done is 07 §11.
- [B8] Commit scopes come from CLAUDE.md §5.
- **[E1]** Q14 closed (competitor detail already moved out of GATES and the PRD). **[E2]** Q15 approved and already in 07 §2.1. **[E3]** gitleaks fallback: CI-only. **[E4]** push at the end of U1. **[E5]** pre-commit excludes `research/`. **[E6]** if not at eval-dev by 7 PM ET, bring options.

Checked before writing (free, no API):
- Each of the 5 prompt edits matches its anchor exactly once in Phase 0 `AGENT_INSTRUCTIONS`.
- The dev keys hold exactly the 15 `KEY_MAP` labels.
- The manifests are 3,277 + 156 with no overlap; 12 of the 26 dev sheets are in neither manifest.
- **[B6]** Installed: uv 0.10.11, Python 3.12.7. Not installed: Go and gitleaks (see the U1 risk note).

---

## 1. Questions and answers
| # | Topic | Decision |
|---|---|---|
| Q1 | `unknown` motor type | **[A]** Follow U4: AC checks run; any AC-only FAIL becomes SKIP ("motor type unknown"); a REVIEW stays. TRD §2.3's sentence is fixed in the U4 commit. |
| Q2 | Not in either manifest | **[A]** `None` → `unknown`. |
| Q3 | Chip strings | **[A]** The TRD §3 literal strings. |
| Q4 | Non-hang HTTP errors | **[A]** $0.001, assumed billed. |
| Q5 | Public trace | **[A]** Also replace each `input_file.file_data` with `{sha256, page}`. |
| Q6 | `ember.call` | **[A]** `async`. |
| Q7 | `jsonschema` | **[A]** Runtime dependency (+ `types-jsonschema` as a dev dependency for mypy, **[B5]**). |
| Q8 | Page check for text values | **[A]** Values with numbers: all numbers on the stated page. Otherwise: the normalised value on the page. Blank: NULL. Page text = the layout text Ember saw. |
| Q9 | Unscored | **[A]** Report both `unscored_fields` (of our 15, no key value) and `unknown_key_labels`. |
| Q10 | Lenient scoring | **[A]** Copy the lenient script + `summary_lenient_nov26.md` to `research/phase0/lenient_nov26/`, not the CSV. |
| Q11 | Double space | **[A]** Delete the `source_page` sentence with its leading space. |
| Q12 | Scorer argument | **[A]** Keep `key_voltage` as an argument (signature as 07 §2.1); proven by the 369/381 regression. |
| Q13 | Prompt location | **[A]** **`backlog/prompt.py`** (L1, pure) holds the Phase 0 text as a constant and `build_instructions()`. A data test checks the constant equals `research/phase0/agent_phase0.py`. |
| Q14 | GATES Step 7 names competitors | **[E1] Closed:** already moved out of GATES and the PRD by the planning session; docs are committed as they are. |
| Q15 | 07 §2.1 vs TRD §4 / 05 §2 | **[E2] Approved:** `sheet_sha: str \| None = None` on `ember.call`; already applied to 07 §2.1 by the planning session (U7 doesn't edit 07). |

## 2. Drafted modules: keep, change or rewrite
| File | Differs from the docs | Action |
|---|---|---|
| `config.py` | Old version, ledger in the repo root, no `.env`, untyped | **Rewrite** (U3) as a typed `Settings` **[B5]** |
| `ember.py` | `respond()` not `call(…)`; own exception classes; no callback; trace path; no public trace; `print` | **Change** (U7): keep the reserve/retry/hang logic; exceptions from `errors.py` **[B2]**; `logging`, not `print` (07 §5) |
| `intake.py` | No manifest lookup, no `page_texts`, `info()` lacks sha256 (07 §2.1) | **Change** (U6) |
| `physics.py` | No motor_type, DC or unknown handling; returns plain dicts | **Change** (U4): AC body untouched; returns `CheckResult` TypedDicts **[B2]**; thresholds as named constants (07 §3) |
| `tools.py` | No motor_type; Phase 0 notes | **Change** (U5) |
| `agent.py` | Old schema and prompt; signature not 07 §2.1 | **Rewrite** (U8). The prompt moves to `prompt.py` **[A]**; `run_sheet(pdf, *, run_id, sheet_id, motor_type_fallback) -> SheetResult` **[B5]** |
| `score.py` | No page check/unscored; untyped | **Change** (U9) |
| `__main__.py` | – | Keep |
| `cli.py`, `prompt.py`, `errors.py`, `models.py`, `logging_setup.py` | Don't exist | **New** (U1 **[B2]**, U8, U10) |
| `tests/fixtures/dev_drafts.json` | – | Keep; moves under `tests/fixtures/` per 07 (already there) **[B3]** |

## 3. Work units (one commit each, in order; tests first; each unit done = 07 §11 **[B7]**)
**Every unit's definition of done [B7]:**
- Its named tests exist and pass.
- `uv run ruff check`, `uv run ruff format --check` and `uv run mypy --strict backlog` are green.
- `test_layers` is green **[B4]**.
- Docstrings name the doc section they implement.
- No new dependency without its own `chore(deps)` commit.
- One Conventional Commit; a short report.

### U1. Repo foundation **[B1]**
1. **Docs first** (as they are; Claude Code doesn't rewrite them). **[E1]** Q14 closed, so this starts immediately.
   - `docs(docs): add planning docs 01–07, GATES, phase specs`
   - `docs(docs): add approved UI mockups` (HTML + README; `pages/` ignored)
   - `docs(docs): add CLAUDE.md`
2. **Repo** **[B1][B6]:**
   - `pyproject.toml`: package; console script `backlog = backlog.cli:app`; Python ≥3.12.
     - Runtime deps: httpx, pypdf, pypdfium2, typer (current, resolved by uv), python-dotenv, jsonschema.
     - Dev deps: pytest, pytest-asyncio, ruff, mypy, types-jsonschema, pre-commit.
     - ruff config (E, F, I, B, UP, SIM, ASYNC, PTH, RUF; line 110), mypy strict for `backlog`, pytest markers `data`.
   - `uv.lock`, `.python-version` (3.12), `.editorconfig`, `LICENSE` (MIT), `.env.example` (TRD §1.3 names, no values).
   - `.gitignore` (the spec's list incl. `.venv/`, `.mypy_cache/`); `.gitattributes` (`eval/** -text`).
   - `.pre-commit-config.yaml`:
     - ruff + ruff-format; mypy as a **local hook** via `uv run mypy` (so it sees the project's deps).
     - gitleaks; check-added-large-files (500 kB); a local hook forbidding `*.pdf`, `.env`, `*.sqlite*`; end-of-file and trailing whitespace. **[E5]** Every hook excludes `research/` (like ruff/mypy).
   - `.github/workflows/ci.yml` (backend): `uv sync` → ruff → mypy → `pytest -m "not data"`, plus a gitleaks job.
   - Commits: `chore(repo): project foundation (uv, ruff, mypy, pre-commit)` · `chore(ci): backend CI workflow`
3. **L0 modules** **[B2]:**
   - `backlog/errors.py`: `BacklogError` › `ConfigError`, `BudgetStop`, `EmberError` › `EmberHang`, `SchemaError`, `SealViolation`, `DirtyTree`, with exit codes 2/3/4/5/6 as class attributes (07 §4).
   - `backlog/models.py`: frozen dataclasses / TypedDicts `CheckResult, FieldValue, Flag, ToolCall, SheetResult, ApiCallRow, PdfInfo, SheetScore` (only what Phase 1 uses).
   - `backlog/logging_setup.py`: console line + JSON lines to `DATA_DIR/logs/<run_id>.jsonl`; a redaction filter that drops `Authorization`/key-like strings (07 §5).
   - Commit: `feat(cli): L0 errors, models, logging` *(scope per CLAUDE §5 **[B8]**; there's no `core` scope, so `cli` is the closest. Tell me if you'd rather add one.)*
4. **Tests layout** **[B3][B4]:**
   - `tests/conftest.py`: a `settings` override pointing every path at `tmp_path`; `fake_ember` (replays responses keyed by (sheet, turn); any real `httpx` send fails the test); a tiny PDF generator (pypdf) for unit tests.
   - `tests/unit/test_layers.py`: parses `backlog/*.py` imports with `ast` and fails on any upward import per 07 §2.
   - `tests/unit/test_repo_hygiene.py`: `git check-ignore` on `.env`, `data/x.sqlite`, `a.pdf`, `ledger.jsonl`, `docs/mockups/pages/x.png` → ignored; `tests/fixtures/dev_drafts.json` → not ignored.
   - `tests/unit/test_errors.py`: hierarchy and exit codes.
   - Done also requires `uv run pytest -q` green and `uv run pre-commit run --all-files` clean.
- **Risk (U1):** no Go or gitleaks binary here. pre-commit bootstraps Go for the gitleaks hook on first run. **[E3]** If that fails on Windows, secret scanning runs in CI only (CI still blocks); the local hook is added later. That isn't a cut.

### U2. Research copy + seal wording
- `research/phase0/{run_phase0.py, agent_phase0.py, planted_errors.py, cc_collect.py, summary.md}` + `lenient_nov26/{run_phase0.backup_before_strict.py, summary_lenient_nov26.md}` **[A Q10]**. In `download()`, only the GATES Nov 28 §10 comment.
- `eval/SEALS.md`: `eval_sealed.py` → `backlog eval-sealed`, plus "after the lock, the key file is committed here" (a new commit; `40c9059` untouched).
- Research files are excluded from ruff/mypy; read-only research isn't refactored.
- Test: `tests/data/test_research_copy.py` (`@pytest.mark.data`) **[B3]**: every file equals its `$PHASE0_DIR` original, except the one comment block.
- Commits: `chore(research): add Phase 0 scripts as disclosed research` · `docs(eval): fix seal-rule wording and key publication note` **[B8]**

### U3. Config
- `backlog/config.py` **[B5]:**
  - A typed `Settings` (frozen dataclass) loaded once by `get_settings()`: `.env` at the repo root via python-dotenv; the environment overrides; TRD §1.3 names and defaults resolved from the repo root; `pathlib` only.
  - Constants: `PROMPT_VERSION="agent-v3"`, `CACHE_KEY="backlog-agent-v3"`; prices; stop $8.00; opening $0.1576; hang $0.002; other error $0.001; concurrency 32 (eval-dev 8); timeout 90 s; 6 tool turns; $0.00076/sheet; estimate margin 1.10; ledger `DATA_DIR/ledger.jsonl`.
  - A missing required path raises `ConfigError` when used, never at import.
- Tests (`tests/unit/test_config.py`): defaults resolve under the repo; a temp `.env` overrides; the environment overrides `.env`; importing config and building `Settings` never opens `SEALED_KEYS` (`builtins.open` spy).
- Commit: `feat(cli): settings with paths from .env per TRD 1.3`

### U4. Physics (+ DC branch)
- `backlog/physics.py` **[B5]:** `physics_check(fields: dict[str, str], motor_type: Literal["AC","DC","unknown"]) -> list[CheckResult]`.
  - AC body ported unchanged, with thresholds as named constants (`POWER_BALANCE_RANGE=(0.88, 1.12)`, `SYNC_TOLERANCE_RPM=0.5`, …).
  - DC branch per TRD §2.2; unknown handling per Q1.
- Tests **[B3]:**
  - `tests/unit/test_physics.py`: 26 drafts as AC → 0 FAIL, exactly the 3 REVIEW codes. DC: ratio 1.00 PASS; 20 A FAIL; no efficiency SKIP; 1800 rpm never REVIEW. Unknown: an AC-only FAIL becomes SKIP and a REVIEW stays.
  - `tests/unit/test_planted_errors.py`: 23/23, 14/16, 21/23, 10/23, 21/23, 0/23 exactly (same mutations as research).
- Commit: `feat(physics): port Phase 0 check, add DC and unknown branches` + the TRD §2.3 sentence fix (Q1) **[A]**. The dev-drafts fixture is committed here.

### U5. Tools
- `backlog/tools.py` (L3): the three definitions; `run_physics_check` takes 15 fields + `motor_type` (strict); `""` → fallback (Q2); notes per TRD §3 (Q3); typed returns **[B5]**.
- Tests (`tests/unit/test_tools.py`): search lines, tail and "no lines" message; page out of range; note strings; definitions validate as JSON Schema; fallback mapping.
- Commit: `feat(tools): physics/search/page tools with motor_type`

### U6. Intake
- `backlog/intake.py` (L1) **[B5]:** `sha256`, `dedupe`, `info(pdf) -> PdfInfo` (pages, has_text, sha256), `packet_text` (unchanged), `page_texts`, `page_pdf_b64`, `manifest_motor_type`.
- Tests **[B3]:**
  - `tests/unit/test_intake.py` (generated PDFs): dedupe, info, page_texts, page out of range, manifest parsing on small temp files.
  - `tests/data/test_intake_data.py` (marked): `packet_text` equals Phase 0's byte for byte on 3 dev PDFs; real manifest counts 3,277 / 156; a DC code → unknown; a dev-only code → None.
- Commit: `feat(intake): hashing, dedupe, packet text, manifest motor type`

### U7. Ember client + budget
- `backlog/ember.py` (L2) **[B5]:**
  - `async call(payload, *, purpose, run_id=None, sheet_id=None, turn=None, sheet_sha=None) -> dict` (Q15), using one `httpx.AsyncClient` per run via `async with ember.session(run_id)` (internal; 07 §3).
  - Budget: before every attempt (retries too) reserve its worst case (all 8,000 output tokens + a high input estimate), then `BudgetStop` if it could pass $8.00 (review of U7: one fixed $0.002 reserve per call could overshoot). Retries on 429/500/503. Hang → $0.002, then `EmberHang` on the second. Other errors → $0.001 + `EmberError`.
  - One ledger line, then `on_api_call(row: ApiCallRow)`; the opening line is written once.
  - Full trace with no `Authorization`; `public_trace()` hashes the packet text and page `file_data` (Q5).
  - Key from `.env`, then the environment; only the last 4 chars go to the CLI's output.
- Tests (`tests/unit/test_ember.py`, `httpx.MockTransport`, no network): refusal at the stop makes 0 requests; the reserve stops two parallel calls overshooting; hang $0.002; two hangs → `EmberHang`; 429 retry (sleep patched); ledger sum == 0.1576 + Σ; no Authorization/key in traces or logs; the public trace has no packet text and no base64 page.
- Commit: `feat(ember): single API path with budget stop, ledger, traces` (07 is already updated, **[E2]**).

### U8. Prompt + agent
- `backlog/prompt.py` (L1) **[A Q13]:** `PHASE0_AGENT_INSTRUCTIONS` constant + `build_instructions() -> str` (5 edits, Q11).
- `backlog/agent.py` (L3) **[B5]:**
  - `SCHEMA` (TRD §2.3). `async run_sheet(pdf, *, run_id, sheet_id, motor_type_fallback) -> SheetResult`.
  - Request per TRD §2.1. Loop and turn limit as before. An invalid final → `SchemaError` is recorded, and the sheet's `status=error` keeps its trace.
- Tests **[B3]:**
  - `tests/unit/test_prompt.py`: `build_instructions()` differs from the constant by exactly the 5 edits.
  - `tests/data/test_prompt_matches_research.py` (marked): the constant == `research/phase0` `AGENT_INSTRUCTIONS`.
  - `tests/unit/test_schema.py`: strict-compliant; a valid final passes; a bad enum or missing page fails.
  - `tests/unit/test_agent.py` (`fake_ember`): no tools; physics then final; image request ordering and base64; turn limit → stop turn; invalid final → error with trace.
- Commits: `feat(agent): agent-v3 prompt builder` · `feat(agent): schema and tool loop`

### U9. Scorer + page check
- `backlog/score.py` (L1) **[B5]:** signatures as 07 §2.1; `score_sheet -> SheetScore` with `n_key_fields`, `unscored_fields`, `unknown_key_labels` (Q9); `page_check` (Q8).
- Tests **[B3]:**
  - `tests/unit/test_score.py`: match cases (ok/extra/missing/wrong/percent/current-at-rated-volts/"-"); page-check cases.
  - `tests/data/test_score_regression.py` (marked): Phase 0 agent2 re-score = **369/381, 2 doc≠DB, 4 extra-but-printed**.
- Commit: `feat(score): strict scorer port and page check`

### U10. eval-dev
- `backlog/evals/eval_dev.py` + `backlog/evals/report.py` (L4) and `backlog/cli.py` (L5) **[B1 layout per 07 §1.1]:**
  - `uv run backlog eval-dev [--limit N] [--dry-run]` **[B6]**.
  - `DirtyTree` (exit 6) if `git status --porcelain backlog/` is non-empty; prints the commit hash.
  - Estimate + budget left; `--dry-run` stops there.
  - Concurrency 8; writes `DATA_DIR/runs/eval-dev-<hash>/` + `eval/dev_<hash>.md` with the spec's 5 sections. Resumes per sheet.
  - Exit codes from `errors.py` (07 §4).
- Tests:
  - `tests/integration/test_eval_dev.py` (Typer `CliRunner` + `fake_ember` + generated PDFs/keys) **[B3]**: dry run → 0 HTTP calls; a fake run → report with all 5 sections incl. a MISSING and an EXTRA row; dirty tree → exit 6; resume skips a done sheet.
  - `tests/unit/test_report.py`: section builders.
- Commit: `feat(cli): eval-dev with report and expected-flag check`

## 4. Paid commands (you run them in PowerShell; I state the commit hash first) **[B6]**
| Step | Command | Cost |
|---|---|---|
| 0 | `uv run backlog eval-dev --dry-run` | $0 |
| Smoke | `uv run backlog eval-dev --limit 1` | ≈ $0.001 |
| Full | `uv run backlog eval-dev` | ≈ $0.03 |
Then: an `eval(dev): …` commit with the report and the ledger total; you mark every EXTRA flag; if spec §5 holds, tag `agent-v3` and push.
**[B1][E4] GitHub remote:** Bhargavi creates it now (public, empty); I push at the end of U1 and at every tag.

## 5. Risks
- **Time.** U1 alone is now a larger unit (pre-commit, CI, L0, test harness). I estimate about 6–7 h of build before eval-dev, and Phase 2 is also planned for today. If it runs long, I'll come to you with options, not cuts. **[E6]** I report after each unit; if Phase 1 isn't at eval-dev by 7 PM ET, I bring options (not cuts).
- **mypy --strict from U1 [B5].** pypdf and pypdfium2 typing gaps may need narrow `# type: ignore[...]` lines, each with a reason; never blanket ignores.
- **gitleaks on Windows** (see U1). It's a one-time setup risk, not a build risk.
- **Output-shape change** (motor_type, per-field page, typed flags) may move cost or flag behaviour; eval-dev measures it, and any miss goes to you.
- **No DC sheet in dev;** DC is covered only by hand cases until trial 100 (Phase 2).
