# Phase 2 spec: Run at scale

Owner: Claude Code builds; Bhargavi approves the plan, runs every paid command, inspects the DC trial sheets. Starts only after the frozen prompt tag (`agent-vN`, agent-v4 as of Nov 28) exists (Phase 1 done).
Read first: `../../CLAUDE.md`; `../07-ENGINEERING-STANDARDS.md` (layers, interfaces, tests, errors); `../03-APP-FLOW.md` (all); `../04-TRD.md` §2.3, §2.5, §2.6, §4, §5, §7; `../05-BACKEND-SCHEMA.md` (all); `../06-IMPLEMENTATION-PLAN.md` Phase 2; `../GATES.md` Nov 28 decisions; `PHASE-1-core-agent.md` (what exists).

## 0. How this phase runs
Same as Phase 1: Claude Code writes `docs/phases/PHASE-2-plan.md` (files, tests, questions per unit) → Bhargavi approves → one unit per commit, tests first → Bhargavi runs the paid runs in order (§4) → done-when (§5) → tags.

## 1. Why this phase matters for winning
This is the only phase that spends real money (~$2.70) and produces the numbers everything else shows: the full-run flags, the sealed accuracy (scored once), the cost per sheet and the cached share. It must be **boringly reliable**: resumable, budget-safe, every call traced. The prompt is frozen (agent-v4 as of Nov 28); this phase changes no agent behaviour.

## 2. Work units (each = one commit, in this order)

### U1. Store  `feat(store)`
- SQLite (WAL) at `DATA_DIR/backlog.sqlite` with exactly the tables of 05 §1 (incl. `motor_type`, `motor_type_source`, flag `cause`, `chosen_page/other_page`, `api_calls.run_id/purpose`). Create on first use; no migrations framework.
- Query helpers the runner, register, exports and (Phase 3) API need.
- Tests: every invariant in 05 §3 (ledger vs api_calls sums; 15 fields per done sheet; flagged ⇔ open queued flag; one audit row per resolve, none for skip; no sealed register rows without the lock).

### U2. Ember → store  `refactor(ember)`
- `on_api_call` writes `api_calls` rows. `eval-dev` now records its run in the store too (run row, corpus=dev). Re-run nothing: a unit test proves eval-dev's report is byte-identical before/after on a fixture.

### U3. Corpus intake  `feat(intake)`
- Corpus `baldor` = every PDF in `CORPUS_DIR` whose catalog is in `CORPUS_MANIFEST` ∪ `DC_MANIFEST` (expect **3,433**). Corpus `dev` = the 26. `--folder <path>` = any PDFs; a PDF with no motor rating words on its first 3 pages (no HP/kW **and** no RPM) → `unsupported` ("not a motor datasheet").
- Duplicates (same sha256 in a run) → `duplicate`.
- `motor_type` fallback from the manifests (TRD §2.3); Ember's value wins later.
- Tests: counts on the real manifests (skip if missing); folder run with a non-motor PDF fixture → unsupported; duplicate detection.

### U4. Runner + events  `feat(runner)`
- Async worker pool (default concurrency 32), one agent per sheet; per-sheet status `queued → running → (retrying) → done | error`; errors retried once at the end of the run.
- Pause (finish current sheets, status=paused) / resume; `--resume <run_id>` after a crash redoes running/retrying/error sheets only.
- Budget: before every call via `ember.py`; at the $8 stop → `paused_budget` (final).
- **Events:** an in-process bus emitting `tool_call`, `sheet_done`, `cost`, `status` (TRD §3 shapes), and every event appended with `t` to `DATA_DIR/runs/<run_id>/events.jsonl` (this file is what replay plays in Phase 3).
- Tests (API mocked): 50 fake sheets with random latencies finish; kill (cancel) mid-run → resume finishes the rest with no duplicate API calls for done sheets; budget stop pauses with status paused_budget; a sheet whose agent raises is retried once then error; events.jsonl ordering.

### U5. Normalise + motor type  `feat(normalise)`
- Units split; HP→kW; enclosure `value_raw` / `value_norm` (family) / `explosion_proof` (TRD §2.5).
- Final motor type = Ember's `motor_type` if not "", else manifest; if both exist and differ → code info flag (judgement, cause other, both values).
- `fields.state` computed per 05 §1.
- Tests: XPFC → family TEFC, explosion_proof true; OPSB → ODP; motor-type disagreement flag; states.

### U6. Register load + compare  `feat(register)`
- `register-load dev | csv <file> | --sealed` exactly TRD §2.6 (`--sealed` refuses without `eval/sealed.lock`).
- Compare rules 1–4 **in order** (TRD §2.5). `register-compare <run_id>` re-runs it on stored results ($0), replacing code-made flags but keeping resolved ones.
- Tests (must exist): **CCPX18346T** enclosure XPFC vs register TEFC → `register_mismatch` queued (never downgraded); OPSB vs ODP → info `enclosure_naming`; speed 1755 on the nameplate vs register 1757 that appears in a "Load Characteristics" Speed row → `expected_variation`; poles 4 vs register 6 where "6" appears elsewhere on the sheet → still `register_mismatch`; `--sealed` without lock → refused.

### U7. Exports  `feat(exports)`
- Register CSV + XLSX (openpyxl), Maximo CSV (MOTOR-AC / MOTOR-DC; single numeric → NUMVALUE, multi-rating/text → ALNVALUE; accepted values only by default), queue CSV, `report.md` (summary, cost, cached share, flags by type and cause, pattern counts e.g. "perf-header enclosure: N of M sheets"), public `trace.jsonl` (packet text → `{sha256, pages}`).
- Tests: Maximo CSV round-trips through Python's csv module; a fixture run produces every file; public trace contains no packet text and no `Authorization`.

### U8. CLI  `feat(cli)`
- `backlog run --corpus baldor|dev | --folder <path> [--trial N --seed S --include-dc K --exclude-sealed] [--resume RUN_ID] [--concurrency N]`, `backlog status [RUN_ID]`, `backlog export RUN_ID`, `backlog register-load …`, `backlog register-compare RUN_ID`, `backlog eval-sealed --run RUN_ID`.
- `run` prints the estimate and asks `y/N` before any API call (skip with `--yes`); refuses with uncommitted changes in `backlog/` or if `PROMPT_VERSION` ≠ the frozen tag's.

### U9. eval-sealed  `feat(eval)`
- TRD §7: verify SHA-256 of `SEALED_KEYS` and `eval/eval_codes.json` against `eval/SEALS.md`; the run must be a full run with prompt `agent-v4` containing all 200 codes; score with the Phase 1 scorer; per-sheet `n_key_fields` / `unscored_fields`; write `eval/sealed_results.md` (overall, per field, AC vs DC, unscored list) and `eval/sealed.lock` (run id, commit, hashes, timestamp); refuse if the lock exists.
- After Bhargavi runs it: copy the key file into `eval/` and commit (`eval(sealed): …`) so anyone can verify the hash.
- Tests: wrong hash → refuse; lock present → refuse; run missing codes → refuse; the keys file is not opened by any other module (a test greps the package).

## 3. Trial selection (for R1)
`--trial 100 --seed 20261128 --include-dc 12 --exclude-sealed`: 12 random DC-or-unclear motors + 88 random AC motors, none of the 200 sealed, none of the 26 dev.

## 4. Paid runs (Bhargavi runs; in this order; each after a commit)
| # | Command | Cost | Then |
|---|---|---|---|
| R0 | `uv run backlog register-load dev` (26 dev keys; 14 of those motors are in the corpus, so the full run compares them) | $0 | — |
| R1 | `uv run backlog run --corpus baldor --trial 100 --seed 20261128 --include-dc 12 --exclude-sealed` — **kill it once mid-run, then `--resume`** | ≈ $0.08 | Bhargavi + planning chat inspect **all 12 DC sheets** and 10 random AC sheets against the PDFs (motor_type, DC checks, values, flags). Problems → prompt fix → `agent-v4` → eval-dev → R1 again. |
| R2 | `uv run backlog run --corpus baldor --yes` (3,433) | ≈ $2.61 | `uv run backlog export <id>`; open maximo.csv in Excel |
| R3 | `uv run backlog eval-sealed --run <R2 id>` | $0 | commit results + keys |
| R4 | `uv run backlog register-load --sealed` + `backlog register-compare <R2 id>` | $0 | re-export |

## 5. Done when
1. Tests green, incl. every test named above.
2. R1: resume worked (no duplicate calls for done sheets, verified from api_calls); DC inspection written to GATES with verdict.
3. R2: status done (or every error sheet listed with its trace); **spend for R2 ≤ $3.00**; ledger and Meta's usage agree within a few cents (Bhargavi checks the Usage page).
4. R3: `eval/sealed_results.md` + lock committed; key file committed; numbers reported as they are.
5. Exports open: maximo.csv in Excel, register.xlsx, report.md.
6. Tags: **`full-run`** on the commit R2 used; **`sealed-eval`** on the R3 results commit; push.

## 6. Out of scope here
FastAPI endpoints and the web app (Phase 3), replay export (Phase 3), baseline, cross-vendor, flag-precision sample, Evidence (Phase 4), pumps, computer use.

## 7. Ask Bhargavi (don't decide) if
- R1 shows any DC or AC problem; a prompt change is a new version and needs her go.
- R2 would exceed $3.00 by the estimate, or errors exceed 2% of sheets.
- Sealed results differ from the dev number by more than 3 points (report, don't tune: tuning after the seal is not allowed).
- Anything here contradicts the docs.
