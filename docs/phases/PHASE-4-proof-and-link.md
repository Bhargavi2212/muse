# Phase 4 spec: Proof + public link

Owner: Claude Code builds; Bhargavi approves the plan, settles every disagreement between the two cross-vendor keyers (Claude agents, not Ember) and spot-checks 5 agreed sheets, checks the precision sample with the planning chat, checks the public link on her phone. Window: Mon Nov 30 evening → Tue Dec 1 afternoon (shifted; GATES). Submission is Wed Dec 2, 3:00 PM ET.
Read first: `../../CLAUDE.md`; `../07-ENGINEERING-STANDARDS.md`; `../01-PRD.md` §5 (G5, G7), §10; `../02-UIUX.md` §4.3, §4.6, §5; `../03-APP-FLOW.md` §2–§5; `../04-TRD.md` §2.5–§2.6, §3, §6, §7; `../05-BACKEND-SCHEMA.md`; GATES Nov 28–30 entries; the Phase 3 code.

## 0. How this phase runs
Claude Code writes `PHASE-4-plan.md` (per unit: files, layer, tests, estimate, questions) → Bhargavi approves → one unit per commit, tests first, independent review → paid runs by Bhargavi only → done-when → tag `public-link`. **Order matters more than in any earlier phase**: units are ordered so Bhargavi's own work (keys, checks) can run in parallel with the build. Stop and ask if a unit runs 50% over.

## 1. Why this phase matters for winning
Online judging, no Q&A: the material must answer the objections itself. This phase produces every number on the Evidence screen and the write-up (sealed accuracy, cross-vendor per layout, baseline vs agent, flag precision, cost), the two features that answer "how does anyone clear the queue" (pattern action) and "why run continuously" (revisions), and the **public link** judges open.

## 2. Budget
Ledger ≈ $5.27; left ≈ $2.73 before the $8 stop. Paid runs here: cross-vendor run on 168 sheets (AD cut sheets 68, WEG 27, TECO 52, IronHorse data sheets 19, plus 2 WEG Electric cut sheets; ≈ $0.25–0.55, TECO packets run 12–40 pages; ask above $0.60, the run prints its estimate and Bhargavi decides); F12 explanations (≈ $0.10–0.15); re-run of the 14 hand-saved dev PDFs with agent-v4.1 for revisions (≈ $0.02). Everything else is $0.

## 3. Work units (in this order)

### U1. Deploy the replay site (tonight)  `chore(deploy)`
- GitHub Pages via a GitHub Actions workflow that builds `web/` in replay mode from the committed replay data and publishes it (hash routes already used). `web/public/replay/` is **committed** (07 updated); CI checks every file < 10 MB and the total < 150 MB (no gzip: Pages compresses in transfer). If a Pages limit blocks it, stop and ask (fallback: Vercel static).
- Before: a full-history secret scan (gitleaks over all commits) comes back clean; then Bhargavi makes the repo public.
- README: the public link at the top.
- Check: the link opens on Bhargavi's phone, plays the replay at 20×, the queue shows CCPX18346T with Page A/B, resolve is disabled. Redeploy at the end of the phase with Evidence.

### U2. Cross-vendor corpus + key templates (tonight, so Bhargavi can key in the morning)  `feat(eval)`
- Corpus `xvendor`: the real motor sheets in `PHASE0_DIR/cc/extra/`, found by a **written rule** (Nov 30 scan: AutomationDirect cut-sheet motors 68 (Leeson 24, LS Electric servo 15, IronHorse 14, Marathon 12, Toshiba 3) + 2 WEG Electric cut sheets, WEG data sheets 27, TECO submittals 52 (data page headed "NAMEPLATE INFORMATION" or "TYPICAL PERFORMANCE", up to 8 pages read; the 2 PERF sheets that repeat a submittal's page 2 are dropped), IronHorse data sheets 19 as a 4th layout = 168; Toshiba "typical motor performance data" sheets (5) found, not a motor datasheet layout, not run) (layout fingerprint + motor test), listed in a committed manifest with layout, brand and vendor URL. The list is committed (and shown to Bhargavi) **before** keying; stop and ask if any AD brand has fewer than 3.
- Vendor URL: each sheet's URL is looked up in the Common Crawl index we fetched from. A sheet with no URL gets no page render (and is never the WEG demo card).
- The Start screen shows the cross-vendor corpus card (TRD §3 /corpora: 168, 50 keyed).
- Keyed (GATES Nov 28 10:30, counts updated Nov 30): all WEG (27), 8 TECO drawn **from the sheets the frozen intake reads**, 15 AutomationDirect (3 per brand: Leeson, Marathon, IronHorse, LS Electric, Toshiba) = 50; seed 20261130, one draw per group. The frozen intake reads 43/52 TECO (all 9 failures are XP submittals, a pypdf error): they are run (error sheets), never keyed; both numbers are reported (agent accuracy on readable TECO; "frozen intake reads 43/52 TECO" under honest limits and on Evidence). IronHorse data sheets and the 2 WEG Electric cut sheets are run unkeyed.
- Results: accuracy **only on the keyed sheets, per layout**; LS Electric (servo) is its own row, never blended into the AD accuracy (servo motors are outside the induction physics check: write-up note); unkeyed sheets add only count, cost, page images and flags by type, in a separate table (IronHorse data sheets: "no keys, so no accuracy").
- Licensing (Bhargavi, Nov 30): **no cross-vendor page renders** are published (AutomationDirect's terms and WEG's sheet notice forbid reproduction); cross-vendor cards show values, page numbers and a link to the vendor URL.
- `backlog xvendor-templates` writes one key file per sheet to `eval/xvendor/keys/<layout>__<code>.json` with the 15 fields **empty** plus, for each field, the page numbers where its label appears (code search of the packet text, no Ember, no values). Bhargavi fills the values from the PDFs.
- `backlog xvendor-seal`: refuses if any key has an empty field without an explicit "not printed"; writes `eval/xvendor/SEALS.md` (SHA-256 of the concatenated keys); Bhargavi commits **and pushes** the 50 key files **and** SEALS.md **before** the run (CLAUDE.md §2.4/§2.5: public keys before the run cost nothing, Ember never reads the repo, and they are the strongest proof).

### U3. Pattern action  `feat(api)` + `feat(web)`
- `POST /patterns/resolve {run, type, cause, action}` resolves every **open** card in that pattern (already-resolved items untouched), one audit row per flag, tagged with a `bulk_id`; `POST /patterns/undo {bulk_id}` restores each flag's previous status and value and writes one `undo` audit row per flag reverted (before/after filled, same bulk_id): every status change stays logged.
- Review queue: each pattern line gets "Apply Ember's choice to all N" → confirm dialog with the count and 3 example cards → done; the pattern line shows "applied to N · Undo". Disabled in replay.
- 02 §4.3, 03 §2, TRD §3 updated in the same commit; **05** already has the `undo` action and `bulk_id NULL` (review decision, Nov 30).
- Tests: audit rows = flags; undo restores states exactly and writes one undo row per flag with the bulk_id; resolved items untouched; a second apply after undo works; replay disabled.

### U4. Revisions  `feat(register)` + `feat(web)`
- `backlog register-load run <run_id>`: the run's accepted values (incl. reviewer resolutions) become register rows. Stored source: `run:<run_id>` (joins runs for the date); the UI shows "approved in run <id> on <date>". One stored form, one displayed form.
- Register note wording for that source: "Before (approved <date>) → After (new sheet, page N)". Unchanged fields produce nothing (rule 1).
- Demo data, real: register from `full-42060e7` (older Common Crawl revisions) → compare against a **new agent-v4.1 run of the 14 hand-saved dev PDFs** (paid, ≈ $0.02, Bhargavi runs it; same prompt as R2, so before and after differ only in the PDF) via `backlog register-compare <run_id>` → the 14 motors' changed ratings appear as before → after cards (e.g. ECS101M0H1DC4 service factor).
- 05 already documents `run:<run_id>` (review decision); TRD §2.6 gets `register-load run`; 03 gets the before → after card.
- Tests: register-load run picks accepted/resolved values only; before → after wording; unchanged fields silent.

### U5. Baseline parser  `feat(baseline)`
- `baseline/template_parser.py`: regex over the packet text's "Label | value" lines with Baldor's labels (the same KEY_MAP labels), no model. Same 15 fields, same strict scorer.
- `backlog baseline`: scores it on dev (26), sealed (200, sealed keys are public now) and cross-vendor (49, after U2's keys). Packets are rebuilt from the PDFs with the frozen v4.1 intake ($0); each PDF's SHA-256 must equal the stored sheet's (if any differs, stop and ask). Also reports what the baseline **can't** do by design: contradictions found (0), image-only fields (0), judgements (0).
- Writes `eval/baseline/<code>.json` for every scored sheet (fields found, values, scorer verdicts), so Evidence can show CCPX18346T and the WEG sheet side by side with the agent (demo scene 6).
- Output `eval/baseline_results.md`. $0.
- Muse Code: not used (Bhargavi, Nov 30 19:45); built with Claude Code, disclosed in the README.

### U6. Cross-vendor run + eval (Tue morning, after Bhargavi seals the keys)
- The run is exported into the replay (`corpus xvendor`) so demo scene 6 (02 §7) can show the WEG demo card's Page A/B **values, page numbers and vendor link** (no renders) beside CCPX18346T; the card was picked in U2 before the run.
- Paid: `backlog run --corpus xvendor` (all ~100) then `backlog eval-xvendor --run <id>` → `eval/xvendor_results.md`: strict accuracy **per layout** (AD template / WEG / TECO) with n, cost, page images per sheet, flags by type. TECO n=8 is stated as small. `eval-xvendor` verifies the SEALS.md SHA-256, writes `eval/xvendor.lock` and refuses a second score (as eval-sealed).

### U6b. Multi-run replay  `feat(replay)` + `feat(web)`
- TRD §6: `index.json` + `runs/<run_id>/` per run; the header gets a run switch; the full run is the default. The replay holds R2 and the cross-vendor run (and the revisions run if used in the demo).
- Renders stay within 02 §5 (≤ 75 listed sheets, vendor URL on each).
- Tests: the switch loads the other run's files only; deep links carry the run; Playwright opens both runs.

### U7. Flag-precision sample  `feat(eval)`
- `backlog flag-sample --run full-42060e7` (TRD §7: 30, seed **20261128**, simple random, no stratifying): 30 **flags** drawn from **all** queued flags of the run after the filters, **regardless of status** (resolving items in the demo can't change the draw), written to `eval/flag_sample.csv` (TRD) and rendered as `eval/flag_sample.md` with sheet, field, values, pages, Ember's text, the recorded check result and a "real? (y/n) · note" column, plus the page renders (those sheets count toward 02 §5's ≤ 75).
- Bhargavi + planning chat mark each against the PDF; `backlog flag-sample --score` computes precision per flag (overall) and per cause; committed.

### U8. Evidence screen + evidence.json  `feat(web)` + `feat(replay)`
- 02 §4.6, all of it: dev (96.9%, 3-run variance), sealed (96.1% strict + what the 26 XP-drop "wrong" fields are; **SHA-256 of the key file + link to the first commit containing it**), flags by type, cross-vendor per layout, baseline vs agent (incl. the 0s it can't do), flag precision with page links, **baseline vs agent per field on CCPX18346T and the WEG sheet**, cross-vendor per layout, physics-check tests (planted errors incl. 0/23), cost **from the ledger** (total, per sheet, **per 1,000 sheets**, cached share, tokens by type; the Usage-page screenshot is added in Phase 6 with the claim PRD G6 allows), **Phase 0 ablations as-is** (PRD §6: page 1 / picked pages / full PDF / text / agent; copied from `research/phase0` into `eval/ablations.md` with source note), honest limits.
- Reached from the run summary when a run finishes (02 §4.6), not the home screen; the replay's run summary links to it too. Every number links to its source file in the repo. No number without a source.
- `evidence.json` in the replay; `/evidence` route; redeploy U1.

### U9. F12: Ember explains each register mismatch  `feat(agent)` + `feat(web)`
- PRD F12 (P1). For each `register_mismatch` flag only: one extra Ember call (same model, effort minimal, strict json_schema), given the sheet's value with its page text, the register value and its source. Returns {likely_reason (enum: sheet_revision | register_entry_error | different_rating_printed | unit_or_format | unclear), explanation (max 2 sentences), page}.
- The explanation must cite a page. Code checks that the page exists and contains the sheet value; if not, the explanation is marked "unverified".
- Stored on the flag. Shown on the register card under the two values: "Why they differ: … (page N)". The recorded check result stays beside it, as on the other cards.
- Paid, run by me only: `backlog explain-mismatches --run full-42060e7` on the 62 mismatches (≈ $0.10–0.15; hard stop $0.25), then on the revisions compare. Re-export into the replay.
- Prompt: TRD **§2.7 "explain-v1"** (own version label + text hash; §2.4 agent-v4.1 stays frozen). In the same commit, update 01 F12, 02 §4.3, 04 (§2.7 text + CLI table) and 05 (flag columns).
- Tests: only register_mismatch flags get a call; a bad page gives "unverified"; the enum is enforced; replay shows the stored text and makes no calls.

## 4. Done when
Public link works on a phone and shows Evidence · every Evidence number traces to a committed file · cross-vendor keys sealed before their run · baseline and precision results committed · pattern action, revisions and F12 explanations work live and are disabled/visible in replay · CI green · tag `public-link` (only after `screens`).

## 5. Ask Bhargavi (don't decide) if
A Pages limit blocks deploy · the cross-vendor run looks like it will pass $0.60 · the 50 keys aren't settled by Tue noon (options, not cuts) · any number would go on screen without a source file.

## 6. Review fixes (Nov 30, 19:50, planning chat)
1. Flag sample: TRD §7 governs (seed 20261128, simple random, CSV). My stratified version was dropped.
2. Evidence: added key SHA + first-commit link, tokens by type, Usage screenshot, Phase 0 ablations, entry from the run summary (02 §4.6, PRD §6).
3. Demo scene 6 needs a WEG sheet in Page A/B: cross-vendor run goes into the replay (U6).
4. Schema: pattern action and revisions now update 05, not only 02/03/TRD.
5. Revisions reuse the existing dev run ($0) instead of a new paid run.
6. **Decided (Bhargavi, Nov 30 19:36): add as U9.** PRD F12 (P1: Ember explains each register mismatch, one extra call per mismatch) is in no phase spec and was never built. 62 register_mismatch flags on R2 → ≈ $0.10–0.15, ~1.5 h. Options: (a) add as U9 after U8; (b) record in GATES as not built. Not decided here.

## 7. Review decisions (Bhargavi, Nov 30, on Claude Code's Phase 4 spec review)
Undo writes `undo` audit rows (05) · register source stored `run:<run_id>`, shown "approved in run <id> on <date>" · F12 prompt = TRD §2.7 explain-v1, §2.4 frozen · flag sample = 30 flags from all queued flags after filters, any status · cross-vendor keys + SEALS.md committed and pushed before the run; eval-xvendor seal check + lock (CLAUDE.md §2.4/§2.5) · replay committed (< 10 MB per file, < 150 MB total, no gzip) and multi-run (U6b) · cost from the ledger, Usage screenshot in Phase 6, PRD G6 reworded · baseline per sheet + side-by-side · cost per 1,000 sheets (per plant only with a sourced count) · cross-vendor Start card · vendor URLs from the CC index · baseline packets rebuilt and hash-checked · renders ≤ 75 listed sheets · revisions: re-run the 14 hand-saved dev PDFs with agent-v4.1 (≈ $0.02) · Muse Code not used · `public-link` after `screens` · no unattended overnight runs; checkpoint Tue 6 PM ET.
