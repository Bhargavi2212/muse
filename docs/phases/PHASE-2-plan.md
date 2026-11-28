# Phase 2 plan: Run at scale, rev 2 (APPROVED Nov 28 with `PHASE-2-plan-review.md` §A, §B, §D)

**Rev 2 changes** from `PHASE-2-plan-review.md`. Changed lines below are marked **[A]** (answers Q1–Q12), **[B1]–[B3]** (additions) or **[D]** (answers Q13–Q19 and contradictions):
- [A] Q1–Q12 answered (§1 Decision column). Q1: `eval/eval_codes.json` already copied by the planning session, hash verified. Q2: sealed key shape given. Q3: eval-sealed's diff check also covers `score.py`. R1 runs at concurrency 32.
- [B1] `backlog show` inspection output (U8). [B2] progress lines + `backlog status` from a second terminal (U4, U8). [B3] R2 sanity stop after 200 sheets (U4).
- [D] Q13–Q19 answered; `finish_sheet` pipeline (U4–U6); R1/R2 done-when include events.jsonl; the 06 and 03 contradictions and the dev-only demo sheet fixed by the planning session in the docs.

Written by Claude Code, Nov 28, from `PHASE-2-run-at-scale.md` v2 (14:10 ET). Read for it: CLAUDE.md; 07 (all); 03-APP-FLOW (all); 04-TRD §2.3, §2.5, §2.6, §3, §4, §5, §7; 05-BACKEND-SCHEMA (all); 06 Phase 2; GATES Nov 28 entries; the Phase 1 code (`backlog/`, 2,580 lines, tag `agent-v4` = `ad862d3`).

Checked before writing (free, no API, no sealed key file opened; rev 1):
- Manifests: 3,277 AC + 156 DC-or-unclear = **3,433**, no overlap, **every manifest code has a PDF** in `CORPUS_DIR` (3,976 PDFs).
- The 200 sealed codes (`phase0/eval_codes.json`, SHA-256 matches `eval/SEALS.md`): all 200 in the corpus, 15 of them on the DC list. **14 of the 26 dev motors are in the corpus, none is sealed.**
- `eval/eval_codes.json` is **not in the repo**: it is at `phase0/eval_codes.json` (Q1).
- Ledger: 238 api_call lines, $0.12991 (+ $0.1576 opening) = exactly the rows of the 5 Phase 1 `api_calls.jsonl` files (Q4).
- Phase 1 names the spec uses exist: `ember.session`, `Session.by_sheet` (+ `cost_for`), `Ledger`, `public_trace`, `agent.run_sheet`, `score.page_check`, `intake.load_manifests`, `manifest_motor_type`, `page_texts`.

---

## 1. Questions (each has my proposal; nothing is built on a guess)
| # | Topic | What the docs say / leave open | Proposal (rev 1) | Decision (rev 2) |
|---|---|---|---|---|
| Q1 | `eval/eval_codes.json` location | SEALS.md and spec U9 say `eval/eval_codes.json`; 05 §2 lists it as committed; it is only in `phase0/` (CLAUDE.md: nothing under PHASE0_DIR is committed) | It holds codes only, no key values, and its hash is already public. **You** copy it into `eval/` and I commit it as `data(eval): eval_codes.json, the 200 sealed codes (hash matches SEALS.md)` before U3 (trial selection needs it for `--exclude-sealed`). Alternative: an `EVAL_CODES` path in `.env`, nothing committed until the lock. | **[A]** Commit it; already in `eval/` (planning session), hash = SEALS.md. U0 as planned. |
| Q2 | Sealed key file format | eval-sealed and `register-load --sealed` read `SEALED_KEYS`, which I must not open | Tell me its **shape only** (no values): e.g. `{catalog: <Baldor product JSON like the dev keys>}` or a list of `{code, attributes}`. I write the loader and tests against fake keys of that shape. | **[A]** JSON object, 200 entries, catalog → `{code, description, source, retrieved, attributes}`; `attributes` = `[{text, values: [{text}]}]` (dev-key shape + `description`). Phase 0 `answer_key()` logic unchanged. Fakes in `tests/fixtures/keys_fake/` in this shape. |
| Q3 | "Run at the agent-v4 commit" (U8 refusal, U9) | U8: refuse if `PROMPT_VERSION` ≠ the version tagged `agent-v4`; U9: the run must be "at the agent-v4 commit". Phase 2 code makes every run commit differ from `ad862d3`; `agent.py` changes (the `on_tool_call` hook) | `run` refuses unless (a) tag `agent-v4` exists and `PROMPT_VERSION == "agent-v4"` and (b) **`git diff --quiet agent-v4 HEAD -- backlog/prompt.py backlog/tools.py backlog/physics.py backlog/intake.py`** (the files that decide what Ember sees and what the check says; `agent.py` is checked by a unit test instead: request bodies byte-identical to Phase 1 fixtures with the hook set or not). eval-sealed requires `runs.prompt_version == "agent-v4"` and the run's commit passing the same diff. | **[A]** Agree; **eval-sealed's diff also covers `backlog/score.py`**. `run`: prompt/tools/physics/intake; eval-sealed: those + score.py. agent.py request-body test stays. |
| Q4 | `runs.commit` | 05 `runs` has no commit column; `sealed.lock` and Q3 need the run's commit | Add `commit` to `runs` (smallest 05 fix, same commit as U1, said in the message). | **[A]** Agree; 05 fixed in U1. |
| Q5 | Phase 1 spend in the store | 05 §3: `sum(ledger) == 0.1576 + sum(api_calls)`, and api_calls.run_id is an FK to runs | On first store creation, **import the 238 ledger api_call lines** into `api_calls` and create `runs` rows for the 5 Phase 1 run ids (corpus dev, status done, spent from the rows; sheets not imported). Then the invariant holds from day one. A data test checks it on your machine. | **[A]** Agree. |
| Q6 | `sheets.id` and the agent's `sheet_id` | 05: `sheets.id PK`; Phase 1 passes the catalog as `sheet_id` (ledger, traces, logs) | `sheets.id` INTEGER autoincrement; the runner passes `str(id)` to `run_sheet`; eval-dev keeps the catalog (its files and report are keyed by it; U2 byte-identical test). | **[A]** Agree. |
| Q7 | `--corpus` name | Spec: `baldor`; 03-APP-FLOW §1 line 10 still says `baldor-ac` | Use `baldor` and fix that 03 line in U8. Trial runs: `corpus = "baldor"`, run id `trial-<commit>-<n>`; full runs `full-<commit>`. | **[A]** Agree (03 line already fixed by the planning session, [D]). |
| Q8 | `register.source` for sealed rows | 05 §3: "no register row with source "sealed"" without the lock; TRD §2.6 gives only the dev source string | Sealed rows: `source = "sealed"`, exactly (the invariant test greps it). Dev: TRD's `"Baldor product database (saved Nov 26)"`. | **[A]** Agree. |
| Q9 | Maximo `MEASUREUNITID` | TRD §4 lists attributes, not units | RATEDHP→HP, VOLTAGE→V, FLA→A, RPM→RPM, EFF→%, PF→%, FREQ→HZ, SF/POLES/PHASE→(empty); text attributes (FRAME, ENCLOSURE, INSCLASS, NEMADESIGN) no unit. | **[A]** Agree. |
| Q10 | Ctrl+C on Windows | Spec: Ctrl+C = graceful pause, lock released | First Ctrl+C: stop starting sheets, let in-flight sheets finish, status `paused`, lock released. **Second** Ctrl+C: cancel in-flight calls (each recorded as a billed hang, $0.002, per CLAUDE.md §2.3), mark those sheets for redo, still release the lock. `asyncio` signal handlers don't exist on Windows, so a `signal.signal(SIGINT)` handler sets the pause event via `loop.call_soon_threadsafe`. | **[A]** Agree. |
| Q11 | `sheet_done {row}` shape | TRD §3 names the event; the row shape belongs to Phase 3's `GET /runs/{id}/sheets` | A `SheetRow` TypedDict in `models.py` now (id, catalog, status, motor_type, n_flags_queued, n_tool_calls, cost_usd, seconds, error); Phase 3's pydantic model wraps the same fields. | **[A]** Agree. |
| Q12 | `openpyxl` | Needed for register.xlsx (TRD §1.1) | Its own `chore(deps): add openpyxl for register.xlsx` commit before U7 (07 §3). | **[A]** Agree. |
| Q13 | Who stores, normalises and compares during a run | 03 §1: per sheet, agent → normalise → register compare → store → `sheet_done`. Spec U4 builds the runner before U5 (normalise) and U6 (register), and no unit says it wires them in | U4's runner takes a `finish(sheet, result)` step that stores the raw result; **U5 and U6 each add their step to it**, with an integration test that a run's stored sheet has `value_norm`, derived states and register flags. `sheet_done` is emitted after the last step. | **[D]** Agree: U4 builds `finish_sheet(result) -> stored` (agent → normalise → register compare → store), steps start as identity; U5 and U6 plug in theirs, each with a stored-output test; U6 adds an end-to-end test through all steps. |
| Q14 | `retrying` status | 05/03 §7: a hung call → sheet `retrying`. Hang retries happen inside `ember.call`, which the runner can't see | `retrying` = the sheet is in the end-of-run retry pass (spec U4 "errors retried once at the end"). In-call hang retries stay invisible in the status but are in the trace and ledger. Alternative: an `on_retry` callback from `ember.session` (an ember change). | **[D]** Agree. |
| Q15 | Folder runs and scanned PDFs | Spec U3: no HP/kW **and** no RPM in the first 3 pages' text → `unsupported`. 03 §7: no text layer → the agent runs and reads page images | A PDF with **no text layer** is not tested for HP/RPM: it runs (03 §7 wins). The HP/RPM test applies only to PDFs with text. Doesn't touch the Baldor corpus. | **[D]** Agree (03 §1 updated by the planning session). |
| Q16 | Catalog-mismatch "note" | 03 §7 / spec U5: extracted catalog ≠ file name → "logged on the sheet". 05 `sheets` has no notes column | No new column: the note is derived (`catalog_file != catalog_extracted`) wherever it is shown, plus a log line at run time. | **[D]** Agree. |
| Q17 | `fields.register_value` | 05 has the column; no unit fills it | U6's compare writes the register value on every field with a register row (shown in Phase 3's Sheet detail). | **[D]** Agree. |
| Q18 | Sheet columns no unit names | 05 `sheets`: `vendor`, `pages`, `has_text`, `path`; `runs`: `n_found`, `n_sheets`, `est_usd`, `finished_at`; `runs.status = failed` has no defined trigger | U3/U4 fill them (vendor "Baldor" for corpus runs, "" for folder runs; pages/has_text from `intake.info`). `failed` = the run stopped on a run-level error (`ConfigError`, e.g. a rejected key or an unwritable ledger); resumable after the fix. | **[D]** Agree; `failed` = run-level error (rejected key, store error, unrecoverable config). |
| Q19 | Events for replay | Phase 3 replay plays `events.jsonl`; 02/PRD show the full run in replay | R2 is the run the replay records, so R2 must write `events.jsonl` (U4 does this for every run). Noted so R2 isn't re-run later just to record events. | **[D]** Agree; R1 and R2 done-when: events.jsonl exists with one `sheet_done` per done sheet. |
| Q20 | Duplicates vs UNIQUE(run_id, sha256) | 05 sheets has `UNIQUE(run_id, sha256)` and a `duplicate` status; a later copy has the same sha256, so it can't have its own row | **[U3 build, review U3 agreed]** No row for later copies: counted (`n_found` − `n_sheets`), listed by the CLI; 05 §3 and 03 §7 say so; `duplicate` stays in the enum unused. The real corpus has 0 duplicates (checked). | Bhargavi to confirm |

### Doc contradictions found (rev 1) **[D] fixed in the docs by the planning session, except the log name (code, U2)**
- 06 Phase 2 row: "problems → **agent-v4** + eval-dev again" contradicts spec R1 ("a prompt change = **agent-v5** + eval-dev × 3 + R1 again"). Fix the 06 wording (yours to approve).
- 03 §1 line 10: `--corpus baldor-ac` → `baldor` (Q7); line 13 says motor type comes "from the manifests", but TRD §2.3 says Ember's value first, manifest as fallback → reword to match TRD.
- 07 §5: the log file is `DATA_DIR/logs/<run_id>.jsonl`; Phase 1's eval-dev logs to `logs/eval-dev.jsonl` (fixed name). U2 switches it to the run id.

### Facts that shape the runs (checked on disk)
- **CCPX18346T is in the corpus (AC)**, so done-when 5 (its register_mismatch in the queue) is reachable from R0's dev register.
- 12 dev sheets are in neither manifest, among them CESSWDM3546-5, ECTM3774T-G-AO and EJMM4107T-G: their flags appear in eval-dev only, **not in the full run**. 14 dev sheets are in the full run.
- R1's 100 trial sheets are paid again in R2 (≈ $0.10): R2 stays one consistent run; noted so it isn't read as waste.
- CI status: I can't see GitHub Actions from here (the API showed the repo as private). Done-when 1 needs CI green: please check the Actions tab after the Phase 1 pushes.

## 2. Phase 1 code: what changes
| Module | Change | Why |
|---|---|---|
| `agent.py` | `run_sheet(..., on_tool_call=None)`, called after each tool runs | Spec U4; 07 §2.1. No change to requests (tested) |
| `ember.py` | none to logic; `on_api_call` gets the store writer from the runner/eval-dev | Spec U2 |
| `models.py` | `FlagType` += `register_mismatch`; `FlagCause` += `enclosure_naming`; new `StoredFlag` (Flag + source + status), `SheetRef`, `SheetRow`, `RunSummary`, `RegisterRow` | 05 §1 enums; 07 §2.1 signatures. Ember's schema enums stay as TRD §2.3 (code-made types never go to Ember) |
| `config.py` | `EST_USD_PER_SHEET = 0.00100`; `CONCURRENCY` 32 (already); new paths: `store_path`, `exports_dir` | Spec U8; 05 §2 |
| `evals/eval_dev.py` | creates a run row + stores sheets; files and resume unchanged | Spec U2 |
| `cli.py` | new commands | Spec U8 |

## 3. Work units (one commit each, in order; tests first; each = 07 §11; review by an independent agent before each commit, as in Phase 1)

### U0. Sealed codes file · `data(eval)`
**[A]** Already copied to `eval\` by the planning session; I check its hash against SEALS.md and commit it. Test: `tests/unit/test_seals.py` hashes `eval/eval_codes.json` against the SEALS.md value.

### U1. Store (L2) · `feat(store)`
- `backlog/store.py`: stdlib `sqlite3`, WAL, the 05 §1 tables (+ `runs.commit`, Q4), `CHECK` constraints for every enum, created on first use. A `Store` with one **writer task** (an `asyncio.Queue` drained by one task; sync helpers for CLI/tests) and read helpers on their own connections.
- Helpers: `create_run`, `set_run_status`, `upsert_sheet`, `write_result(sheet_id, SheetResult, normalised)` (sheet + 15 fields + flags + tool_calls in one transaction), `add_flags`/`replace_code_flags`, `queue(run, filters)`, `resolve_flag(flag_id, action, value)` (+ one audit row), `run_summary`, `add_api_call`, `import_ledger` (Q5).
- Tests `tests/unit/test_store.py`: each 05 §3 invariant (done ⇒ 15 fields; flagged ⇔ open queued flag, before and after a resolve; resolve ⇒ exactly 1 audit row, skip ⇒ 0; sealed register row refused without `eval/sealed.lock`; `runs.spent_usd == sum(api_calls)`; ledger import keeps `sum(ledger) == 0.1576 + sum(api_calls)`); enums rejected by CHECK; WAL on. Data test: the import on your real ledger.
- 05 fix in the same commit: `runs.commit`.

### U2. Ember → store; eval-dev on the store (L2/L4) · `refactor(ember)`
- eval-dev opens the store, creates/reuses run `eval-dev-<commit>` (corpus `dev`), writes each finished sheet (normalise from U5 is not used here: eval-dev stores raw values + flags; `value_norm` filled once U5 lands, by re-deriving) and every api_call row via `on_api_call`. JSON files, resume, report unchanged.
- Order note: U2 stores fields with `value_norm = value_raw` until U5; U5 adds the derivation and a test that eval-dev rows get it. (Alternative: swap U2 and U5. I'd keep the spec's order.)
- Tests: golden report: a fixture run's `eval/dev_*.md` captured **before** the change (committed under `tests/fixtures/golden/`) is byte-identical after; api_calls sum == the run's ledger lines; re-run resumes with zero calls for done sheets.

### U3. Corpus intake (L1) · `feat(intake)`
- **[U3 build]** in a new L1 module **`backlog/corpus.py`** (not intake.py: Q3 freezes intake.py at `agent-v4`; corpus.py reuses intake's catalog rule): `baldor_corpus` / `dev_corpus` / `folder_corpus` (`baldor` = manifest union, missing PDFs listed, two files for one catalog refused; `dev` = the 26), `is_motor_datasheet` with the motor test (no HP/kW **and** no RPM in the first 3 pages → `unsupported`), duplicates by sha256 → `duplicate`, motor-type fallback via `manifest_motor_type`.
- `select_trial(refs, n, seed, include_dc, exclude) -> list[SheetRef]`: sorted pools, `random.Random(seed)`, exactly `include_dc` from the DC list, rest AC; raises if a pool is too small.
- Tests: temp folders (non-motor PDF → unsupported; duplicate; missing PDF listed); trial determinism, exclusions honoured, DC count exact. Data test: real corpus = 3,433, 0 missing; trial R1 contains no sealed and no dev code.

### U4. Events + runner (L2 + L4) · `feat(runner)`
- `backlog/events.py`: `ToolCallEvent`, `SheetDoneEvent`, `CostEvent`, `StatusEvent` (TRD §3 shapes), `Bus` (in-process subscribers), `EventLog` appending `{t, type, ...}` to `DATA_DIR/runs/<run_id>/events.jsonl` with an injectable clock.
- `agent.run_sheet` hook (`on_tool_call`), behaviour unchanged.
- **[D]** `finish_sheet(result) -> stored` pipeline: agent → normalise → register compare → store; normalise and compare start as identity (U5/U6 plug in), then `sheet_done`.
- `backlog/runner.py`: `run(run_id, sheets, *, concurrency) -> RunSummary` in one `ember.session`; semaphore pool; statuses queued → running → (retrying) → done | error; error sheets retried once at the end; `pause()` / resume; Ctrl+C per Q10; `BudgetStop` → `paused_budget` (final; `resume` refuses with exit 3); `cost` event after each sheet; `retrying` = in the end-of-run retry pass ([D] Q14); `failed` on a run-level error ([D] Q18).
- **[B2]** One progress log line every 50 sheets: done/total, errors, spent, $/sheet, cached %, ETA.
- **[B3]** Sanity stop: after the first 200 sheets of a run, if errors > 5% or $/sheet > $0.0015 → pause automatically (status `paused`, resumable) and report the numbers. Constants named in `runner.py` with this plan's reference.
- Tests (integration, `fake_ember`): 50 fake sheets with random latencies (seeded) → right statuses; cancel mid-run → resume → **zero** repeat calls for done sheets (api_calls); BudgetStop → paused_budget + resume refused; crashing sheet retried once then error; events.jsonl ordered by `t`, one `sheet_done` per done sheet; lock file gone after Ctrl+C (simulated SIGINT); agent request bodies identical with and without `on_tool_call`; **[B2]** a progress line every 50 sheets; **[B3]** the sanity stop pauses at 200 sheets on 6% errors and on $0.0016/sheet, not on 4% / $0.0014, and the run then resumes.

### U5. Normalise + derived fields (L1 + store write) · `feat(normalise)`
- `backlog/normalise.py` (pure): `split_unit`, `hp_to_kw`, `enclosure_family` (Phase 0 map XPFC→TEFC, XPNV→TENV, OPSB/OPEN/DP→ODP), `explosion_proof`, `resolve_motor_type(ember, fallback) -> (type, source)`, `derive_fields(final, page_texts) -> list[FieldRow]` (page_check via `score.page_check`, from_image, judgement, state).
- Code flags: motor-type disagreement (judgement, cause other, source code, status info). `catalog_extracted` normalised (upper-case, no spaces); ≠ `catalog_file` → logged + a sheet note.
- **[D]** Plugs its step into `finish_sheet`; test: a stored sheet from a run carries `value_norm`, derived states and the motor-type flag.
- **[U1 review]** `store.resolve_flag` re-derives `value_norm` (and unit) from the resolved value with `normalise` (until U5 it copies the raw value); test: accepting XPFC stores value_norm TEFC.
- Tests: XPFC → TEFC + explosion_proof; OPSB → ODP; motor-type disagreement flag; page_check/from_image/judgement/state on fixture finals; catalog mismatch logged.

### U6. Register load + compare (L4) · `feat(register)`
- `register.load_dev`, `load_csv`, `load_sealed` (refuses without `eval/sealed.lock` → `SealViolation`, exit 5); join multiple values with " ; " (Phase 0 `answer_key()`).
- `register.compare(sheet, rows, page_texts) -> list[Flag]`: TRD §2.5 rules 1–4 in order; numbers within the strict scorer's tolerances (`score.match`); `register-compare <run_id>` replaces code-made flags, keeps resolved ones.
- **[D]** Plugs its step into `finish_sheet` and writes `fields.register_value` (Q17); end-to-end test: one fake sheet through agent → normalise → compare → store → `sheet_done`.
- Tests (named in the spec): CCPX18346T XPFC vs TEFC → queued `register_mismatch`, never downgraded; OPSB vs ODP → info `enclosure_naming`; speed 1757 in a "Load Characteristics" Speed row → `expected_variation`; poles 4 vs 6 with a "6" elsewhere → `register_mismatch`; `--sealed` without lock → refused; re-compare keeps a resolved flag.

### U7. Exports (L4) · `chore(deps)` then `feat(exports)`
- `exports.write_all(run_id, out_dir, *, include_queued=False)`: register.csv/.xlsx, maximo.csv (MOTOR-AC/DC; `unknown` → MOTOR-AC + a report count; NUMVALUE vs ALNVALUE; accepted only by default; units per Q9), queue.csv, report.md (summary, cost, cached share, flags by type/cause, pattern counts, the single-run note pointing at `eval/dev_variance_agent-v4.md`), trace.jsonl via `ember.public_trace`.
- Tests: Maximo CSV round-trips through `csv`; every file written for a fixture run; public trace has no packet text, no `file_data`, no `Authorization`.

### U8. CLI (L5) · `feat(cli)`
- `run`, `status`, `export`, `register-load`, `register-compare`, `eval-sealed` (U9) per spec; `run` prints counts (AC / DC-or-unclear / duplicates / unsupported / register rows matched), estimate (`n × 0.00100 × 1.10`), budget left, asks `y/N` unless `--yes`; refusals: `DirtyTree` (exit 6) for a dirty `backlog/` or the Q3 check; estimate > left (exit 3).
- **[B1]** `backlog show <run_id> [--motor-type DC|AC|unknown] [--sample N --seed S] [--out file.md]`: per sheet catalog, motor type + source, the 15 fields (value, page, state, marks), every flag (type, cause, values, pages, detail), tool calls with notes, cost. Read-only, $0.
- **[B2]** `backlog status <run_id>` works from a second terminal during a run (read-only connection, no ledger lock).
- `EST_USD_PER_SHEET = 0.00100`. ([D] the 03 §1 `baldor-ac` line is already fixed in the docs.)
- Tests: CliRunner happy path + refusal path for each command, exit codes per 07 §4; **[B1]** `show` on a fixture run (filters, sample determinism, `--out`); **[B2]** `status` while another connection holds the writer.

### U9. eval-sealed (L4) · `feat(eval)`
- Verify both SHA-256 against SEALS.md (`SealViolation`); refuse if `eval/sealed.lock` exists; run must be `full-*` on corpus baldor, prompt agent-v4, commit passing Q3 **[A] plus `backlog/score.py` unchanged since `agent-v4`**, containing all 200 codes. Key loader for the Q2 shape. Error sheets scored as all-missing and listed.
- `eval/sealed_results.md`: overall strict (+ enclosure mapping), per field, AC vs DC, per-sheet `n_key_fields` / `unscored_fields` / `unknown_key_labels`, error sheets, agent stats on the 200. Then `eval/sealed.lock` (run id, commit, hashes, timestamp).
- Tests: wrong hash → refuse; lock present → refuse; missing codes → refuse; error sheet counts as missing; a grep test: only `evals/eval_sealed.py` and `register.py` mention `sealed_keys`. All with fake keys in `tests/fixtures/keys_fake/`.

## 4. Paid runs (you run them; each after a commit; I state the hash first)
| # | Command | Cost | Then |
|---|---|---|---|
| R0 | `uv run backlog register-load dev` | $0 | 26 dev keys loaded (14 of their motors are in the corpus) |
| R1 | `uv run backlog run --corpus baldor --trial 100 --seed 20261128 --include-dc 12 --exclude-sealed --exclude-dev` (concurrency 32, [A]); Ctrl+C once mid-run; then `uv run backlog run --resume <id>` | ≈ $0.10 | **[B1]** `uv run backlog show <id> --motor-type DC --out r1_dc.md` and `uv run backlog show <id> --motor-type AC --sample 10 --seed 20261128 --out r1_ac.md`; you + planning chat inspect them against the PDFs; I check api_calls for zero repeats and **[D]** events.jsonl (one `sheet_done` per done sheet); verdict in GATES |
| R2 | `uv run backlog run --corpus baldor --yes` | ≈ $3.30 (estimate ≈ $3.78) | **[B2]** watch with `uv run backlog status <id>` in a second terminal; **[B3]** auto-pause after 200 sheets if errors > 5% or $/sheet > $0.0015 (you decide, then `--resume`); **[D]** events.jsonl with one `sheet_done` per done sheet; `uv run backlog export <id>`; open maximo.csv in Excel, register.xlsx, report.md |
| R3 | `uv run backlog eval-sealed --run <R2 id>` | $0 | commit results + lock + key file; push |
| R4 | `uv run backlog register-load --sealed` then `uv run backlog register-compare <R2 id>` | $0 | re-export; queue has the register mismatches on the 200 |

Budget: ledger $0.2875 now; R1 + R2 ≈ $3.40 → ≈ $3.69 after Phase 2, $4.31 left before the $8 stop. Tags: `full-run` (R2's commit), `sealed-eval` (R3 results commit).

## 5. Risks
- **Time:** 9 units + deps + R0–R4. Spec slot: Sat PM → Sun AM. If U4 (runner + Ctrl+C on Windows) runs long, I'll stop and bring options, not cut.
- **R2 at concurrency 32:** Phase 1 ran at 8. A burst of 429s is handled (Retry-After); **[A] R1 runs at 32**, so R2 uses no untested setting.
- **Ctrl+C mid-call** costs $0.002 per in-flight call on the second press only (Q10); the first press costs nothing extra.
- ~~Sealed format unknown~~ **[A]** shape given (Q2).
