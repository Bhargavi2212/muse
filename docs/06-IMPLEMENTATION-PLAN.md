# Datasheet Backlog: Implementation Plan v2

Doc 6 of 7 · aligned with 01-PRD v3.1, 02-UI/UX v2.1, 03-APP-FLOW v2, 04-TRD v2, 05-BACKEND-SCHEMA v2 · Nov 28, 2026
Phases, what is built in each, and the test that says it's done. Re-planned Nov 28: one day behind. Rules for code: `../CLAUDE.md`.

---

## 1. Phases (build window ends Dec 2, 9:00 PM ET; we submit by 3:00 PM ET)
| Phase | When | Build | Done when (acceptance) | Tag |
|---|---|---|---|---|
| **1 Core agent** | Sat Nov 28 | Seal commit (done: 40c9059); .gitattributes; config + paths; **intake** (dev folder); physics, tools, agent, scorer + page check, ported with tests (false-alarm + planted-error fixtures, 04-TRD §2.2); schema + prompt **agent-v3** (04-TRD §2.3–2.4); ember.py with ledger; `backlog eval-dev` | Tests pass. eval-dev (run by Bhargavi, ~$0.03): strict ≥ 96%; 26/26 sheets call the check; cost ≤ $0.0010/sheet; **queued flags = exactly the expected set below**, each checked by hand | `agent-vN` (agent-v4 as of Nov 28) |
| **2 Run at scale** | Sat PM → Sun AM | Store, runner (async, budget, pause/resume, SSE incl. tool_call), corpus intake with manifests, normalise, register-load dev + compare, exports; trial 100 **including ≥ 10 DC sheets, inspected by hand before the full run** (problems → Bhargavi decides; a prompt change = agent-v5 + eval-dev × 3 + trial again); **full run 3,433** (AC + DC); `eval-sealed` on the full run (all 200); `register-load --sealed` + `register-compare` | Full run ≤ $5.50 (≈ $4.77 expected at agent-v4.1's $0.00139/sheet; Bhargavi Nov 29); resume tested by killing mid-run; Maximo CSV opens in Excel; sealed results written + locked | `full-run`, `sealed-eval` |
| **P0 Pump data hunt** | Sun ($0; done by Claude in the planning chat, not by Claude Code, so it doesn't break "one phase at a time") | Find real pump datasheets + answer keys we didn't write; report count, source, legality, effort | Bhargavi decides go / no-go for the pump build with the results | – |
| **3 The screens** | Sun → Mon Nov 30 midday (Bhargavi, Nov 29: option A) | Build to the approved mockups in docs/mockups/ (README there has the design tokens): Start run, Live run, Review queue (Page A/B), Sheet detail (agent timeline), Export; replay export; **rough demo recording** | All five screens work on the real run DB and match the mockups; rough 3-min video exists | `screens` |
| **4 Proof + public link** | Mon Nov 30 PM (shifted half a day, Nov 29) | **Cross-vendor set** (~100 real motor sheets on disk in 3 layouts: AutomationDirect template ×66, WEG ×26, TECO ×8; agent runs on all ~100; 50 are keyed and scored: all 27 WEG, 8 TECO, 15 AD (3 per brand) — GATES Nov 28 10:30, counts Nov 30; keys written independently by two Claude agents (not Ember); every difference between them formatting, settled by rule (rule (2) also cut WEG 00218ET3EBM56CFL-S to 60 Hz); 5 agreed sheets audited by a third agent, 0 errors (GATES Dec 1), hashed + committed before the run; results per layout); baseline parser runs on all 3 layouts; baseline parser on dev + sealed + cross-vendor (built with Claude Code; Muse Code not used, Nov 30); flag precision sample (30 flags, hand-checked); Evidence screen; **deploy replay site**; **pattern action** (U3), **revisions** (U4), **F12 register explanations** (U9), **multi-run replay** (U6b) — PHASE-4 spec | Cross-vendor and baseline results committed; replay link opens on a phone and plays; Evidence shows real numbers only | `public-link` |
| **P1 Pump build** (if go) | Mon–Tue, after Phase 3 | Pump schema, hydraulic physics (hydraulic power ≤ motor power), keys, screens reuse, one demo scene | Pump dev numbers measured and committed | `pumps` |
| **5 Story** | Tue Dec 1 | **Computer-use clip** (≈15 s, a real loop through ember.py per 04-TRD §8, shown with its trace); final video (own voice, Meta feature names said while shown; includes a ~10 s baseline-vs-agent shot on CCPX18346T and one cross-vendor sheet); write-up 5–7k chars with a visible **Honest limits** section (one main vendor, AC only, register on 226 motors, what physics can't catch); 5+ screenshots | Video ~3 min on YouTube with captions; every likely objection is answered on screen or in the write-up (online judging: no Q&A) | – |
| **6 Ship** | Wed Dec 2 | Buffer; Usage page screenshot (Nov 23–Dec 2, Ember); final README; submit | Submitted by 3:00 PM ET | `submission` |

**Nothing is cut, deferred or narrowed without Bhargavi's explicit OK** (Nov 28). If a phase runs late, propose options with what each costs and what a judge would lose; she decides. Options to propose if late (she decides): F12 register explanations · Evidence polish · pump build · computer-use clip · cross-vendor beyond a stratified subset. Never cut: full run, sealed eval, review queue, replay link, video, **cross-vendor (all 3 layouts) + baseline** (online judging has no Q&A: the "one vendor, a regex could do it" objection must be answered in the material).

### 1.1 Expected queued flags on the dev set (Phase 1 acceptance)
From Phase 0 agent2, each verified in the PDF (GATES round 6). eval-dev passes only if every one of these is queued and every other queued flag is a real, hand-verified contradiction or register mismatch:
Note: CESSWDM3546-5, ECTM3774T-G-AO and EJMM4107T-G are dev-only (not in the 3,433 corpus): their flags appear in dev results, never in the full run or the replay. CCPX18346T, ECS100T2H5EF4, ECS101M0H1DC4, CFSSP5M3615T-E-G, CTM1763T and M1711T are in the corpus.

| Sheet | Field | Type / cause |
|---|---|---|
| AFM3529 | enclosure | contradiction / perf_header_enclosure (TEAO vs TEFC) |
| CCPX18346T | enclosure | contradiction / perf_header_enclosure (XPFC vs TEFC); from Phase 2 also register_mismatch (database TEFC) |
| CESSWDM3546-5 | enclosure | contradiction / perf_header_enclosure (TENV vs TEFC) |
| ECTM3774T-G-AO | enclosure | contradiction / perf_header_enclosure (TEAO vs TEFC) |
| EJMM4107T-G | insulation_class | contradiction / nameplate_vs_spec (F vs H) |
| CTM1763T | efficiency_full_load_pct, power_factor_pct | contradiction / printed_zero |
| M1711T | efficiency_full_load_pct, power_factor_pct | contradiction / printed_zero |
Not queued (info only): the 3 PM-motor judgements (sync_speed), ECS100T2H5EF4 image reads, nameplate vs load-table differences.

### 1.2 Bhargavi's actions outside the code (with deadlines)
| Action | By | Why |
|---|---|---|
| ~~Decide Muse Code for the baseline parser~~ Decided Nov 30 19:45: not used; built with Claude Code, disclosed in README | done | PRD §9, §15 |
| Ask one reliability engineer (Haber network) for a 1–2 sentence quote on datasheet → CMMS data quality | ask **today**, needed Tue | People need days to reply; the write-up's Impact (30%) benefits from a real voice |
| ~~Hand-write the 49 cross-vendor keys~~ Settle the two keyers' disagreements and spot-check 5 sheets (GATES Nov 30) | Mon | Phase 4 |
| Usage page screenshot (Nov 23–Dec 2, filtered to Ember) | Wed | Submission requirement |

## 2. Phase specs
Each phase has a detailed spec in `docs/phases/` (work units = commits, tests, paid commands, done-when, what to ask). Flow per phase: Claude Code writes `PHASE-N-plan.md` from the spec → Bhargavi approves → build → Bhargavi runs paid commands → done-when → tag.
Written: PHASE-1-core-agent.md, PHASE-2-run-at-scale.md (v2), PHASE-3-screens.md, PHASE-4-proof-and-link.md. Phases 5–6 follow before they start; pumps (P0 hunt) only if the buffer is free (Bhargavi, Nov 30).

## 3. Phase gates
A phase starts only when the previous phase's "done when" is met, committed and tagged. If a check fails: fix it, or record the decision in docs/GATES.md before moving on.

## 4. Submission checklist
Public repo · 3-min video · description · prompt/token trace (public trace.jsonl + api_calls export) · Usage screenshot · Muse Code Trajectory JSON if used · disclosure of Claude Code use · seals in the first commit.
