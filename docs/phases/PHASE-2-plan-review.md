# Phase 2 plan review (planning session, Nov 28 ~14:35 ET)

Reviewed `PHASE-2-plan.md` rev 1 against spec v2, docs 01–07 and the Phase 1 code. The plan is sound; answers and three additions below. Bhargavi's approval is final.

## A. Answers
| Q | Answer |
|---|---|
| Q1 | **Commit it.** Already copied to `eval/eval_codes.json` by the planning session; SHA-256 = `8eb8e9a1…66a3b`, matching SEALS.md. Do U0 as planned (`data(eval)` commit + `test_seals.py`). |
| Q2 | **Shape (no values read):** a JSON object with **200 entries, catalog code → object** `{code, description, source, retrieved, attributes}`; `attributes` = list of `{text, values: [{text}]}`. Same as a dev key file plus a `description` string. Phase 0's `answer_key()` logic (KEY_MAP over `attributes[].text`, values joined with " ; ") applies unchanged. Build `tests/fixtures/keys_fake/` in exactly this shape. |
| Q3 | Agree, with one addition: **eval-sealed's diff check also covers `backlog/score.py`** (the scorer must be the one frozen at `agent-v4`, or the sealed number could be moved by a scorer change). `run` checks prompt/tools/physics/intake; eval-sealed checks those + score.py. The agent.py request-body test stays. |
| Q4 | Agree: `runs.commit`; fix 05 in the U1 commit. |
| Q5 | Agree: import the 238 ledger lines + 5 Phase 1 run rows on first store creation. |
| Q6 | Agree. |
| Q7 | Agree: `baldor`; fix the 03 line in U8. |
| Q8 | Agree: `source = "sealed"` exactly for sealed rows. |
| Q9 | Agree. |
| Q10 | Agree (first Ctrl+C graceful, second cancels in-flight as billed hangs). |
| Q11 | Agree. |
| Q12 | Agree. |
| Risk: R1 at concurrency 32 | Agree: R1 runs at 32, so R2 uses no untested setting. |
| U2/U5 order | Keep the spec's order (your note is right). |

## B. Additions
1. **Inspection output for R1 (needed for its done-when).** Bhargavi and the planning chat must check 12 DC + 10 AC trial sheets against the PDFs. Add to U8: `backlog show <run_id> [--motor-type DC|AC|unknown] [--sample N --seed S] [--out file.md]` writing, per sheet: catalog, motor type + source, the 15 fields (value, page, state, marks), every flag (type, cause, values, pages, detail), the tool calls with notes, cost. Read-only, $0. Tests: CliRunner on a fixture run. (Phase 3's Sheet detail reads the same store data.)
2. **Progress during R2.** `run` logs one progress line every 50 sheets (done / total, errors, spent, $/sheet, cached %, ETA), and `backlog status <run_id>` works from a second terminal while the run is going (read-only connection, no ledger lock).
3. **R2 sanity stop.** If after the first 200 sheets of R2 the error rate is > 5% or $/sheet > $0.0015, pause automatically and report (status `paused`, resumable). Spend is never wasted, and Bhargavi decides whether to continue. Test with fake_ember.

## C. Not changing
Units, order, tests, paid-run table, budget figures.

Update `PHASE-2-plan.md` with A and B (mark changes), then stop for Bhargavi's approval.

## D. Answers to Q13–Q19 and the contradictions (planning session, ~14:40 ET)
| Q | Answer |
|---|---|
| Q13 | **Agree, important.** U4 builds the runner with an explicit `finish_sheet(result) -> stored` pipeline (agent → normalise → register compare → store) whose steps start as identity; U5 and U6 each plug in their step in their own commit, each with a test that a stored sheet carries its output (normalised values / register flags). A final integration test in U6 runs a fake sheet end to end through all steps. |
| Q14 | Agree: `retrying` = the sheet is in the end-of-run retry pass. In-call retries stay inside `ember.call` (logged). |
| Q15 | Agree: the motor-word test applies only to PDFs with a text layer; scans are never rejected. 03 §1 updated by the planning session. |
| Q16 | Agree: derived from `catalog_file` vs `catalog_extracted` wherever shown; no new column. |
| Q17 | Agree: register compare writes `fields.register_value`. |
| Q18 | Agree: name the unit that fills each 05 column in the plan; `failed` = a run-level error (rejected key, store error, unrecoverable config). |
| Q19 | **Agree, important.** R1 and R2 must write `events.jsonl` (U4 does it for every run). Add to R2's done-when: events.jsonl exists with one `sheet_done` per done sheet. |
| 06 vs spec | Fixed in 06 by the planning session: a prompt change = agent-v5 + eval-dev × 3 + trial again, Bhargavi decides. |
| 03 §1 | Fixed by the planning session: `baldor`; manifest = fallback, Ember's motor_type decides. |
| 07 §5 vs eval-dev log name | Agree: fix the code in U2 (logs named by run id). |
| Dev-only sheets | Noted in 06 §1.1. Demo/computer-use sheet CEWDM4419T is dev-only, so TRD §8 and UIUX §7 now say "a clean sheet picked from the full run after R2". |
| Trial sheets paid again in R2 | Agree: accept (~$0.10) to keep the full run one consistent run. |
| CI visibility | Bhargavi checks the GitHub Actions tab; Claude Code can also run `gh run list` if gh is installed and authenticated. |
