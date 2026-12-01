# Phase 4 spec: Proof + public link

Owner: Claude Code builds; Bhargavi approves the plan, hand-writes the cross-vendor keys, checks the precision sample with the planning chat, checks the public link on her phone. Window: Mon Nov 30 evening → Tue Dec 1 afternoon (shifted; GATES). Submission is Wed Dec 2, 3:00 PM ET.
Read first: `../../CLAUDE.md`; `../07-ENGINEERING-STANDARDS.md`; `../01-PRD.md` §5 (G5, G7), §10; `../02-UIUX.md` §4.3, §4.6, §5; `../03-APP-FLOW.md` §2–§5; `../04-TRD.md` §2.5–§2.6, §3, §6, §7; `../05-BACKEND-SCHEMA.md`; GATES Nov 28–30 entries; the Phase 3 code.

## 0. How this phase runs
Claude Code writes `PHASE-4-plan.md` (per unit: files, layer, tests, estimate, questions) → Bhargavi approves → one unit per commit, tests first, independent review → paid runs by Bhargavi only → done-when → tag `public-link`. **Order matters more than in any earlier phase**: units are ordered so Bhargavi's own work (keys, checks) can run in parallel with the build. Stop and ask if a unit runs 50% over.

## 1. Why this phase matters for winning
Online judging, no Q&A: the material must answer the objections itself. This phase produces every number on the Evidence screen and the write-up (sealed accuracy, cross-vendor per layout, baseline vs agent, flag precision, cost), the two features that answer "how does anyone clear the queue" (pattern action) and "why run continuously" (revisions), and the **public link** judges open.

## 2. Budget
Ledger ≈ $5.27; left ≈ $2.73 before the $8 stop. Paid runs here: cross-vendor run on ~100 sheets (≈ $0.15–0.40; WEG/TECO may open more page images); F12 explanations (≈ $0.10–0.15). Everything else is $0.

## 3. Work units (in this order)

### U1. Deploy the replay site (tonight)  `chore(deploy)`
- GitHub Pages via a GitHub Actions workflow that builds `web/` in replay mode from the committed replay data and publishes it (hash routes already used). If the 64 MB replay or any single file hits a Pages limit, stop and ask (fallback: Vercel static).
- README: the public link at the top.
- Check: the link opens on Bhargavi's phone, plays the replay at 20×, the queue shows CCPX18346T with Page A/B, resolve is disabled. Redeploy at the end of the phase with Evidence.

### U2. Cross-vendor corpus + key templates (tonight, so Bhargavi can key in the morning)  `feat(eval)`
- Corpus `xvendor`: the ~100 real motor sheets from `PHASE0_DIR/cc/extra/` (AutomationDirect template ×66, WEG ×26, TECO ×8 per GATES), listed in a committed manifest with their layout and brand.
- The 49 to key (GATES Nov 28 10:30): all 26 WEG, all 8 TECO, 15 AutomationDirect (3 per brand: Leeson, Marathon, IronHorse, LS, Toshiba), chosen with seed 20261130.
- `backlog xvendor-templates` writes one key file per sheet to `eval/xvendor/keys/<code>.json` with the 15 fields **empty** plus, for each field, the page numbers where its label appears (code search of the packet text, no Ember, no values). Bhargavi fills the values from the PDFs.
- `backlog xvendor-seal`: refuses if any key has an empty field without an explicit "not printed"; writes `eval/xvendor/SEALS.md` (SHA-256 of the concatenated keys); Bhargavi commits it **before** the run.

### U3. Pattern action  `feat(api)` + `feat(web)`
- `POST /patterns/resolve {run, type, cause, action}` resolves every **open** card in that pattern (already-resolved items untouched), one audit row per flag, tagged with a `bulk_id`; `POST /patterns/undo {bulk_id}` restores each flag's previous status and value.
- Review queue: each pattern line gets "Apply Ember's choice to all N" → confirm dialog with the count and 3 example cards → done; the pattern line shows "applied to N · Undo". Disabled in replay.
- 02 §4.3, 03 §2, TRD §3 and **05** (audit gets `bulk_id NULL`; action enum unchanged, one row per flag) updated in the same commit.
- Tests: audit rows = flags; undo restores states exactly; resolved items untouched; a second apply after undo works; replay disabled.

### U4. Revisions  `feat(register)` + `feat(web)`
- `backlog register-load run <run_id>`: the run's accepted values (incl. reviewer resolutions) become register rows, source `"approved in run <id> on <date>"`.
- Register note wording for that source: "Before (approved <date>) → After (new sheet, page N)". Unchanged fields produce nothing (rule 1).
- Demo data, real, **$0**: register from `full-42060e7` (older Common Crawl revisions) → compare against the **existing agent-v4 dev run** of the newer hand-saved PDFs (intake is byte-identical for dev, so no new Ember call) via `backlog register-compare --run <dev_run>` → the 14 motors' changed ratings appear as before → after cards (e.g. ECS101M0H1DC4 service factor). If the existing dev run can't be used, stop and ask (fallback: re-run 14 sheets, ≈ $0.02).
- 05 updated: `register.source` gains `run:<run_id>` (the PK already allows several sources per field); 03 gets the before → after card.
- Tests: register-load run picks accepted/resolved values only; before → after wording; unchanged fields silent.

### U5. Baseline parser  `feat(baseline)`
- `baseline/template_parser.py`: regex over the packet text's "Label | value" lines with Baldor's labels (the same KEY_MAP labels), no model. Same 15 fields, same strict scorer.
- `backlog baseline`: scores it on dev (26), sealed (200, scored from the stored packets, sealed keys are public now) and cross-vendor (49, after U2's keys). Also reports what the baseline **can't** do by design: contradictions found (0), image-only fields (0), judgements (0).
- Output `eval/baseline_results.md`. $0.
- Muse Code for this unit is Bhargavi's open decision (PRD §15); default: Claude Code, disclosed as such.

### U6. Cross-vendor run + eval (Tue morning, after Bhargavi seals the keys)
- The run is exported into the replay (`corpus xvendor`) so demo scene 6 (02 §7) can show Page A/B on **one WEG sheet** beside CCPX18346T; pick the WEG card in this unit.
- Paid: `backlog run --corpus xvendor` (all ~100) then `backlog eval-xvendor --run <id>` → `eval/xvendor_results.md`: strict accuracy **per layout** (AD template / WEG / TECO) with n, cost, page images per sheet, flags by type. TECO n=8 is stated as small.

### U7. Flag-precision sample  `feat(eval)`
- `backlog flag-sample --run full-42060e7` (TRD §7: 30, seed **20261128**, simple random, no stratifying): 30 random **open queue cards** (after filters), written to `eval/flag_sample.csv` (TRD) and rendered as `eval/flag_sample.md` with sheet, field, values, pages, Ember's text, the recorded check result and a "real? (y/n) · note" column, plus the page renders.
- Bhargavi + planning chat mark each against the PDF; `backlog flag-sample --score` computes precision overall and per cause; committed.

### U8. Evidence screen + evidence.json  `feat(web)` + `feat(replay)`
- 02 §4.6, all of it: dev (96.9%, 3-run variance), sealed (96.1% strict + what the 26 XP-drop "wrong" fields are; **SHA-256 of the key file + link to the first commit containing it**), flags by type, cross-vendor per layout, baseline vs agent (incl. the 0s it can't do), flag precision with page links, physics-check tests (planted errors incl. 0/23), cost (total, per sheet, cached share, **tokens by type, Usage-page screenshot**), **Phase 0 ablations as-is** (PRD §6: page 1 / picked pages / full PDF / text / agent; copied from `research/phase0` into `eval/ablations.md` with source note), honest limits.
- Reached from the run summary when a run finishes (02 §4.6), not the home screen; the replay's run summary links to it too. Every number links to its source file in the repo. No number without a source.
- `evidence.json` in the replay; `/evidence` route; redeploy U1.

### U9. F12: Ember explains each register mismatch  `feat(agent)` + `feat(web)`
- PRD F12 (P1). For each `register_mismatch` flag only: one extra Ember call (same model, effort minimal, strict json_schema), given the sheet's value with its page text, the register value and its source. Returns {likely_reason (enum: sheet_revision | register_entry_error | different_rating_printed | unit_or_format | unclear), explanation (max 2 sentences), page}.
- The explanation must cite a page. Code checks that the page exists and contains the sheet value; if not, the explanation is marked "unverified".
- Stored on the flag. Shown on the register card under the two values: "Why they differ: … (page N)". The recorded check result stays beside it, as on the other cards.
- Paid, run by me only: `backlog explain-mismatches --run full-42060e7` on the 62 mismatches (≈ $0.10–0.15; hard stop $0.25), then on the revisions compare. Re-export into the replay.
- In the same commit, update 01 F12, 02 §4.3, 04 (prompt §2.4 + CLI table) and 05 (flag columns).
- Tests: only register_mismatch flags get a call; a bad page gives "unverified"; the enum is enforced; replay shows the stored text and makes no calls.

## 4. Done when
Public link works on a phone and shows Evidence · every Evidence number traces to a committed file · cross-vendor keys sealed before their run · baseline and precision results committed · pattern action, revisions and F12 explanations work live and are disabled/visible in replay · CI green · tag `public-link`.

## 5. Ask Bhargavi (don't decide) if
A Pages limit blocks deploy · the cross-vendor run looks like it will pass $0.60 · keying all 49 isn't finished by Tue noon (options, not cuts) · any number would go on screen without a source file.

## 6. Review fixes (Nov 30, 19:50, planning chat)
1. Flag sample: TRD §7 governs (seed 20261128, simple random, CSV). My stratified version was dropped.
2. Evidence: added key SHA + first-commit link, tokens by type, Usage screenshot, Phase 0 ablations, entry from the run summary (02 §4.6, PRD §6).
3. Demo scene 6 needs a WEG sheet in Page A/B: cross-vendor run goes into the replay (U6).
4. Schema: pattern action and revisions now update 05, not only 02/03/TRD.
5. Revisions reuse the existing dev run ($0) instead of a new paid run.
6. **Decided (Bhargavi, Nov 30 19:36): add as U9.** PRD F12 (P1: Ember explains each register mismatch, one extra call per mismatch) is in no phase spec and was never built. 62 register_mismatch flags on R2 → ≈ $0.10–0.15, ~1.5 h. Options: (a) add as U9 after U8; (b) record in GATES as not built. Not decided here.
