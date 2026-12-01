# Datasheet Backlog: Product Requirements Document (PRD) v3.1

Doc 1 of 7 · Muse Ember Hackathon (Meta × Cerebral Valley) · Solo · Owner: Bhargavi Nallapuneni
Status: v3.1, Nov 28, 2026 (v3 Nov 27: Ember as an agent; v3.1: two doc reviews + scope restored by Bhargavi) · Due Dec 2, 2026, 9:00 PM ET
Doc set: 01 PRD (this) → 02 UI/UX → 03 App Flow → 04 TRD → 05 Backend Schema → 06 Implementation Plan → 07 Engineering Standards · rules for code: ../CLAUDE.md
Evidence: `GATES.md` (this folder: gates v7 run, every Phase 0 table, every decision), `../research/phase0/` (scripts, summary). v3.1 (Nov 28) applies two doc reviews: AC-only corpus rule, sealed eval scored from the full run, register only where it exists.
Legend: [MEASURED] our own runs · [VERIFIED] checked against a source · [ASSUMPTION] still to prove. Every number in this doc is one of these.

---

## 1. One line
Datasheet Backlog sends a Muse Ember agent to every equipment datasheet in a catalog. It reads the sheet, checks it with engineering physics, looks at the page itself when the text isn't enough, and flags where the vendor contradicts itself or your register, for **under a tenth of a cent per sheet** [MEASURED: $0.00096, agent-v4, 3 dev runs].

## 2. The problem
- A plant's maintenance system (IBM Maximo, SAP PM) keeps one record per equipment tag (e.g. motor `M-204`). Its specs (HP, volts, full-load amps, speed, efficiency, insulation class, enclosure…) should come from the vendor datasheet. In practice they're typed by hand, partly or never. Only 20% of asset-intensive organisations trust their asset data across teams (Limble survey, 2026) [VERIFIED].
- **Worse: the sources disagree, and nobody notices.** Real cases from 26 Baldor datasheets, each checked in the PDF [MEASURED]:
  - **CCPX18346T:** the spec page and nameplate say enclosure **XPFC** (explosion-proof). The performance-data page header says **TEFC**, and so does Baldor's own product database. A register filled from the vendor website would record an explosion-proof motor as a standard one. The same performance-page header contradiction appears on **4 of 26** sheets.
  - **CTM1763T:** the nameplate block prints "NEMA Nom. Eff. **0**" and "Power Factor **0**". Baldor's database says 91.7%. The load table says 88% / 85.2%.
  - **EJMM4107T-G:** insulation **Class F** on the spec page, **Class H** on the nameplate.
- Typing values in doesn't fix this. Someone has to read the sheet the way an engineer would, and nobody can do that for thousands of sheets, every time a new one arrives.

## 3. Who it's for
| User | Today | With Datasheet Backlog |
|---|---|---|
| **Reliability / maintenance engineer** (primary) | Equipment list with empty or untrusted spec columns; a share drive of vendor PDFs | Filled specs with the page for every value, plus a short queue of real contradictions with the page beside each |
| CMMS data-migration consultant | Weeks of keying before a Maximo/SAP go-live | A Maximo-style import file and an audit trail per value |
| EPC / project handover team | Vendor packages arriving until handover | Each package checked on arrival |

Demo persona: **Priya, reliability engineer at a mid-size chemical plant.** ~1,400 motor tags, spec fields filled from vendor websites years ago, a folder of vendor PDFs, and new sheets with every replacement.

Scope for Dec 2 (Bhargavi, Nov 28): **all 3,433 Baldor motor datasheets** (3,277 AC + 156 DC/unclear, DC with its own physics branch), **the real cross-vendor motor sheets on disk** (~100 found across 3 layouts: AutomationDirect's one-page template used by 5 brands, WEG, TECO; agent on all ~100, 49 hand-keyed and scored: 26 WEG, 8 TECO, 15 AD) (answers "one vendor, one layout"; judging is online, no Q&A; the write-up says "3 layouts from 7 brands", not "70 vendors"), and **pumps, gated on a data hunt** (no pump data on disk yet; built after the motor screens if real datasheets + independent keys exist). Valves are out.

## 4. Why only Ember makes this work
**One agent per sheet, on every sheet, continuously.** A careful engineer's review of one datasheet (read, cross-check pages, sanity-check the physics, look at the drawing) is what we automate. That's only worth doing if it's cheap enough to run on *every* sheet in a catalog, and again on every revision. [MEASURED on 26 dev sheets]:

| | Plain read (one call) | **Agent with tools (chosen)** |
|---|---|---|
| Strict accuracy vs vendor database | 96.3% | **96.9%** |
| Fields read from page images when the text layer is empty | 0 | **7** (ECS100T2H5EF4) |
| Sheets where the vendor contradicts itself, found and explained | 0 | **7** (4 enclosure, 1 insulation class, 2 nameplate efficiency/PF printed as 0) |
| Judgement calls explained (e.g. PM motor at synchronous speed) | 0 | **3/3** |
| Cost per sheet | $0.00044 | **$0.00076** (agent2); **$0.00096** final agent-v4 with typed flags (3 runs) |
| Input served from Meta's prompt cache | – | **64%** |

- Accuracy is the same; that's not the point. The agent finds what a reader can't: values on drawings, contradictions between pages, and the reason behind each call.
- **All 3,433 motors ≈ $3.30** [MEASURED: agent-v4 $0.00096/sheet × count]. A plant receiving 50 new sheets a week: about **$2.50 a year**.
- Kill-test answer (gates step 5): a one-time cleanup could afford a bigger model. An agent on every sheet, forever, at every plant, can't.
- **Honest limit:** on Baldor-only, a hand-written template parser could read many fields too, because one vendor means one layout. It finds zero contradictions, zero image-only fields and makes zero judgement calls. We measure it (§10) and say so.

## 5. Goals (true on Dec 2) and non-goals
**Goals**
- G1. Run the agent end-to-end on **all 3,433 Baldor motor datasheets**, every call traced [data on disk: MEASURED]. Plus the cross-vendor set (Phase 4, results per layout) and pumps if the data hunt finds real datasheets + keys.
- G2. Output an **import-ready register**: one row per motor, standard property names, units, the page for every value; plus a **Maximo-style spec import CSV**.
- G3. **Never guess.** Every value is `accepted`, `flagged` (with a typed reason a person can act on) or `blank` (not in the document).
- G4. **Measured accuracy on the sealed answer keys**: 200 sealed Nov 26 (SHA-256) before any Ember run on them; **all 200** are scored. Scored **once**, from the full run's saved outputs (frozen pipeline (prompt agent-v4.1 as of Nov 28), no second Ember run). Failures stay in.
- G5. **Count what the agent finds**: contradictions and image-only fields across all 3,433 sheets; register disagreements on the sheets that have vendor-database values (26 dev now; +200 sealed only after the sealed run is locked, so 226 max). Hand-verify a random sample of 30 flags and publish the precision.
- G6. **Cost** per sheet and total from the **ledger** (API-reported tokens × Meta's published prices; every call logged, so it is reproducible). Against Meta's Usage page (screenshot in Phase 6): if this key is the only one spending on the account, the claim is "ledger matches Usage"; if not, "Usage (all keys) ≥ ledger", both numbers shown (Bhargavi, Nov 30). Project hard stop **$8** in code, never > $10.
- G7. **Baseline**: a template parser on the same sets.

**Non-goals:** chatbot, RAG, Q&A; a dashboard as the product (banned); writing into a live Maximo/SAP; any model other than Muse Ember; fine-tuning; valves. (Pumps are in scope, gated on the data hunt: F16.)

## 6. How it works
**Ember makes every judgement and decides which tools to use. Code does arithmetic, plumbing and the budget.**

| Step | Who | What |
|---|---|---|
| 1. Intake | Code | Hash, de-duplicate, page count, text layer yes/no |
| 2. Text | Code | Text of every page in layout mode (table columns stay aligned) |
| 3. Agent | **Ember** (effort minimal, strict JSON schema, tool_choice auto) | Reads the packet text, drafts every field with its page, then works with three tools until satisfied |
| 3a. `run_physics_check` | Code, called by Ember | Rated speed vs synchronous speed (120·f/poles), power balance (HP vs √3·V·I·PF·η), current falls as voltage rises, valid ranges. Returns PASS / FAIL / **REVIEW** (code can't decide; Ember must, e.g. a permanent-magnet motor at synchronous speed) |
| 3b. `search_document` | Code, called by Ember | Every line containing a term, with page numbers: used to find the other places a value is printed |
| 3c. `get_page_image` | Code, called by Ember | Attaches one PDF page so Ember can look at it: nameplate drawings, tables the text layer garbles |
| 4. Flags | **Ember** | Typed flags with the pages that support them (§7) |
| 5. Normalise | Code | Units; enclosure kept as printed + family + explosion-proof (XPFC = TEFC family, explosion-proof) |
| 6. Register check | Code + **Ember** | Compare with the existing register (here: Baldor's product database, the source a plant's register is typically filled from). We hold database values for 226 motors only (26 dev + 200 sealed); the sealed 200 are used as a register **only after** the sealed eval is locked. Ember explains each disagreement from the sheet (P1) |
| 7. Export | Code | Register, Maximo CSV, review queue, run report + token trace |

Measured agent behaviour [26 dev sheets]: 26/26 sheets called the physics check on their own; 1.1 tool calls per sheet on average, max 3; 26/26 returned a final answer; 4.2 s per sheet.

## 7. Flags (what reaches a person)
| Type | Meaning | Goes to review queue? | Real example |
|---|---|---|---|
| `contradiction` | The sheet disagrees with itself | **Yes** | EJMM4107T-G insulation F vs H |
| `register_mismatch` | The sheet disagrees with the existing register | **Yes** | CCPX18346T XPFC vs database TEFC |
| `check_fail` | A physics/range check fails and Ember couldn't resolve it from the sheet | **Yes** | (none in dev set; planted errors caught 0–23 of 23 depending on the error, see §10) |
| `judgement` | A REVIEW decided by reading the sheet, with the evidence | No (logged, shown on the sheet) | ECS101M0H1DC4: 1800 rpm kept, page 2 says PM rotor |
| `image_read` | Value read only from the page image | No (logged; value marked) | ECS100T2H5EF4 efficiency 93.7 from page 4 |
| `expected_variation` | Nameplate vs test-table difference (normal) | No | 1775 rpm nameplate vs 1770 in the load table |

Phase 0 prompt v2 wrote flags as free text, and Ember flagged expected variations too. The product schema makes the type a required field, so the queue only gets the first three. [ASSUMPTION: re-measure on the 26 dev sheets in Phase 1.]

## 8. Features
| ID | Feature | P |
|---|---|---|
| F1 | Intake: hash, de-dup, text layer detection, page text | P0 |
| F2 | Ember agent loop with the three tools, strict schema, per-field page, typed flags | P0 |
| F3 | Physics/range check (ported from Phase 0, tested: 0 FAIL, 3 correct REVIEW on the 26 textv3 drafts) | P0 |
| F4 | Budget guard: per-call ledger, cost estimate before a run, hard stop at $8, hung calls assumed billed | P0 |
| F5 | Parallel workers (async, capped concurrency), 90 s timeout, retry, resumable | P0 |
| F6 | Store every sheet, field, flag, tool call and API response (the trace) | P0 |
| F7 | Exports: register (CSV/XLSX), Maximo spec CSV, review queue CSV, run report + token trace | P0 |
| F8 | Live run view: the agents working (tool calls appearing per sheet), $ ticking. Supports the demo; NOT the product | P0 |
| F9 | Review queue: flag card next to the PDF page; accept / edit / not-in-document, logged | P0 |
| F10 | Replay mode: public site plays back the recorded real run, $0 | P0 |
| F11 | Register comparison against the vendor database | P0 |
| F12 | Ember explains each register mismatch from the sheet (one extra call, mismatches only; prompt explain-v1, TRD §2.7; built Phase 4 U9) | P1 |
| F13 | Evidence page: sealed eval, baseline, flag precision sample, cost (demo scene 7 depends on it) | P0 (minimal; polish is cut first) |
| F14 | Cross-vendor set: real motor sheets in 3 layouts (AutomationDirect template: Leeson, Marathon, IronHorse, LS, Toshiba; WEG; TECO), keys written independently by two Claude agents (not Ember; fresh context, PDFs only, blind to each other); every difference between them was formatting (750/750 fields equal under the scoring rules; 729/750 with units ignored, 21 notation differences settled by rule; keying rule (2) also cut WEG 00218ET3EBM56CFL-S to its 60 Hz column); 5 agreed sheets audited by a third agent, 0 errors, sealed keys; count per GATES | P0 |
| F16 | Pumps: data hunt first; schema, hydraulic physics, keys, demo scene if real data exists | P0 (hunt) / P1 (build, Bhargavi's go) |
| F17 | Computer-use clip: Ember enters checked values into a real CMMS screen (video only) | P1 |
| F15 | Tag matching against an equipment list | P2 |

## 9. Use of Meta AI tooling (25% of score)
Named exactly as Meta's docs name them (checked by Claude Code against the docs, Nov 28):
- **Muse Ember** as the only model, via the **Responses API**.
- **Tool calling** with `tool_choice: "auto"`: Ember decides when to check, search or look; measured 26/26 reliability.
- **Structured output** (strict `json_schema`) for the final record.
- **PDF input** for page images (only when Ember asks: 1 of 26 dev sheets, the one with a drawn nameplate).
- **Reasoning effort**: minimal for the agent (measured in Phase 0 on page-1 reads of 5 sheets: "low" doubled reasoning tokens, 185 → 415, for no accuracy gain; not re-measured on the agent).
- **Prompt caching** via `prompt_cache_key`: 64% of input tokens cached [MEASURED].
- **Parallel agents**: Meta's cookbook fan-out pattern, thousands of sheets.
- **Computer use** (F17): Ember enters checked values into a real CMMS screen through Meta's computer tool, routed through the same budget ledger (04-TRD §8).
- **Why this is what Ember is for:** Meta's docs list sub-agent tasks, tool calls and work across large collections as Ember's use cases; this product is exactly that. Meta also suggests pairing Ember with a larger planner model; we don't, because the rules allow Ember only. That is a deliberate choice, stated in the write-up.
- Not used, on purpose: Files API (not needed), video/audio input (no fit), search grounding (drifts toward RAG).
- **Muse Code**: not used; the baseline parser is built with Claude Code, disclosed in the README (Bhargavi, Nov 30 19:45: time).

## 10. Proof (from outside us)
- **Dev set (tuning):** 26 sheets; keys hashed `bf950c7c…`. Reported as dev numbers only.
- **Sealed eval:** 200 motors, stratified random, seed 20261126; keys SHA-256 `cbf3bc00…`, codes `8eb8e9a1…` (GATES.md). The hashes go in the repo's first commit. Scored once from the full run's outputs (all 200).
- **Strict scorer:** exact value sets, nothing missing, nothing extra; extra values printed on the sheet reported separately. Earlier lenient scoring is kept in the repo and disclosed.
- **Flag precision:** random sample of 30 queue flags from the full run, checked by hand against the PDF; published with page links.
- **Physics check tests** [MEASURED]: on the 26 textv3 drafts 0 FAIL and 3 REVIEW (all three correct PM-motor cases). Planted errors (research/phase0/planted_errors.py, 23 base drafts): synchronous speed copied 23/23, kW typed as HP 21/23, current ×10 21/23, 230/460 V currents swapped 14/16, efficiency +9 points 10/23, PF/efficiency swapped 0/23 (physics can't catch it; we say so).
- **Baseline:** template parser, same sets.
- **Ablations** (published as-is): page 1 / picked pages / full PDF / text / agent.

## 11. Demo (3 min, real run, own voice)
Every scene is a real sheet from the run, not staged.
1. **Problem (12 s):** Priya's register says CCPX18346T is a standard TEFC motor. Its nameplate says explosion-proof.
2. **The run (25 s):** 3,433 real datasheets; agents working in parallel; tool calls appearing; $ meter ticking; cached share.
3. **Contradiction (28 s):** CCPX18346T: nameplate XPFC, performance page and vendor database TEFC; page beside it; the pattern count across the catalog.
4. **Ember looks (25 s):** ECS100T2H5EF4: the text has no ratings; Ember asks for page 4, reads the nameplate drawing, then runs the physics check on what it read.
5. **Ember decides (15 s):** 1800 rpm fails as "synchronous speed"; Ember reads "PERMANENT MAGNET MOTOR" on the sheet and keeps it, with the reason.
6. **What a regex can and can't do (15 s):** A regex can copy Baldor's own layout (95.8% vs 96.9% on dev); it can't check the sheet (0 contradictions, 0 image reads) or read another vendor's layout (cross-vendor, after U6). On CCPX18346T the template takes the first enclosure and never sees the TEFC header; the agent shows Page A vs Page B. Results per layout on screen; no claim that the agent beats the baseline on Baldor accuracy (Bhargavi, Nov 30).
7. **Review, export, into the CMMS (35 s):** clear two queue items; export the Maximo CSV; Ember (computer use) enters the checked values into a real CMMS screen, trace beside it.
8. **Numbers (20 s):** sealed-eval accuracy, cross-vendor accuracy per layout, flags found, flag precision, total cost, cost per 1,000 sheets (no assumption needed; a per-plant figure only with a sourced motor count). (Total ≈ 175 s.)

## 12. Hackathon fit
| Requirement | How |
|---|---|
| Problem statements | "Cheap enough to run on everything" + "Beyond text, under budget" |
| Scale the Real World | An agent on every sheet of a 3,433-sheet catalog, ≈ $3.30 |
| Best Frontier Build | Ember as a tool-using agent: decides when to check, search and look; explains judgement calls |
| Banned list | No Streamlit; not a dashboard product; not RAG; not an image analyzer (images only when the agent asks) |
| Ember only, ≤ $10 | Ember is the only model; $8 hard stop; per-call ledger |
| Proof of usage | Token trace + Usage page screenshot (Nov 23–Dec 2, Ember) |
| New work only | Fresh public repo; Phase 0 scripts disclosed as research |

## 13. Competitors in our lane (from a competitor review, not published)
The lane (documents → checked structured output) is crowded, with strong entries on receipts, bills and property listings. Ours: the only industrial entry; Ember as a tool-using checker, not just a reader; contradictions found in real vendor data. We match the lane's evidence standard: sealed keys, thousands of items, replay site, video.

## 14. Risks
| Risk | Mitigation |
|---|---|
| Typed flags change Ember's behaviour vs the measured prompt | Re-measure on the 26 dev sheets in Phase 1 (~$0.03) before freezing |
| Cross-vendor accuracy is lower | Report it per layout, honestly; the baseline parser runs on all 3 layouts too |
| DC motors untested before the scored run (all 26 dev sheets are AC) | Trial 100 includes ≥ 10 DC sheets, inspected by hand before the full run; problems → agent-v4 + eval-dev again. eval-sealed reports unscored fields per sheet, so DC key labels the scorer misses show up |
| Flag noise in the queue | Flag types (§7); precision sample published |
| Vendor content in public files | Replay: page renders only for ~40 demo/evidence sheets, with source links. Public trace: packet text replaced by its hash. No bulk PDF hosting [ASSUMPTION: check Baldor terms] |
| Meta API hangs | 90 s timeout, retry, resumable; assumed billed |
| Budget | ≈ $4.20 still planned (full run ≈ $3.30; sealed $0) + $0.29 spent by Nov 28 14:00 = ≈ $4.49; pumps TBD after the hunt; $8 stop; details 04-TRD §5 |
| Time (other commitments in parallel) | Muse first until Dec 2; build order in 06 |
| Claude Code use for the build | Disclose in the write-up; Discord question unanswered as of Nov 26; watch it |

## 15. Open questions
1. ~~Muse Code for the baseline parser~~ Decided Nov 30: not used; built with Claude Code, disclosed in README.
2. A real reliability engineer's quote for the write-up (Haber network)?
