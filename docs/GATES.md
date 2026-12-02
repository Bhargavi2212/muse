# Muse Ember Hackathon: GATES.md (hackathon-gates v7)
Run: Nov 26, 2026, 12:45 PM ET · Idea: Datasheet Backlog · Due Dec 2, 9:00 PM ET (6.3 days left)
Rule: each step needs written evidence; missing evidence = FAIL.

## Step 1: judging mode: ONLINE (async, Dec 3–6)  [PASS]
Evidence: details page. Judged on a 3-min video, public repo, description, token trace, usage screenshot.

## Step 2: prize list  [PASS]
- Only 2 prizes, $2,500 each, no bonus/special slots. One project can win both.
- TARGET: **Scale the Real World**: "solving a real, messy problem at a scale, speed, or unit cost that only works because of Ember."
- Secondary: Best Frontier Build: "most impressive, technically ambitious or unexpected project built with Muse Ember."
- Judging: Impact 30 / Use of Meta AI Tooling 25 / Demo 25 / Technical Depth 20.

## Step 3: newest feature  [PASS]
- Muse Ember (launched Nov 9): native PDF/image/audio/video input, reasoning effort minimal→max, strict JSON schema, prompt caching ($0.004/M cached input), Files API, tool calling. Muse Code (/export trajectory).
- Sponsor pattern (Muse Ember cookbook): a planner model, then a fan-out of many small Ember workers. Use Ember in both roles (rule: Ember is the only model).

## Step 4: candidates  [PASS, with a note]
- (Scale the Real World) × (Ember fan-out over native PDFs) × (plant maintenance engineer with a datasheet backlog).
- "Lives inside the sponsor's product": N/A (API event).

## Step 5: kill test  [AT RISK]
- Plain prompt / generic tool: one Ember call per sheet IS close to a plain prompt. The edge has to be the register-ready output (tag match, units, CFIHOS/Maximo format) + checks + measured accuracy.
- **Cheap-model test (as the skill states it): "would it be just as affordable with a bigger model?"** For a one-time backlog of 2,000 sheets, a bigger model costs ~$30–100. A plant would pay that. So "only works because of Ember" is WEAK for a one-time cleanup.
  - Makes it pass: frame it as **continuous** (every new or revised datasheet, every vendor package at handover, across many plants or an EPC's whole library) and show the per-sheet cost at that volume. Or run on a much larger corpus.
- Existing tools: LlamaExtract, LandingAI, Reducto, Verdantis. Edge = the step after extraction (register + checks + import file) + price. Plausible, not proven.
- Real data by deadline: **NO EVIDENCE YET.** No datasheet downloaded, no Ember call made.

## Step 6: polish feasibility  [FAIL: no evidence]
- Needed: working product, live link with a $0 replay, real numbers from our own runs, screenshots, clean docs.
- Data feasibility: unproven (Grundfos/Baldor/Siemens bulk download, licence terms, answer-key source).
- Hours: 6 days alongside other commitments. Not budgeted.
- Action: Phase 0 today. Download 50 mixed sheets and run 5–20 through Ember: real cost per sheet, accuracy on known values, PDF/scan behaviour.

## Step 7: best in lane  [FAIL: can't claim yet]
Competitor review kept private (moved Nov 28, Bhargavi's decision): our lane is crowded, and the gates rule says that's fine if we're the best in it. Our edges: the industrial domain, standards-based import output, physics checks, an agent that finds contradictions.

## Step 8: build order  [FAIL: behind]
- "Judge-visible surface works by end of first quarter" = ~Nov 25 midday. We have no code and no data.
- Recovery: day 1 (today/tomorrow) gives a real run on real sheets producing the register file, with a rough demo recorded. Deploy the replay link by Nov 29. Polish before features.

## Steps 9–10: write-up and video  [LATER]
Write-up 5–7k chars, 5+ screenshots, first line plain, Meta feature names exact, own measured numbers, target prize named. Video ~3 min, a full live end-to-end run on real data, feature names said aloud, own voice.

## Correction to this morning's recommendation
"What NOT to use" in v7: avoiding crowded lanes and judging by the cleverness of the idea both show no signal. Core truth: "choose the idea you can finish to production polish, not the most impressive one."
→ "Ember writes a parser per vendor layout" is the clever option and adds build risk. Demote it to a STRETCH, tried only on the most templated vendor (Baldor TECH sheets) if Phase 0 goes well.
→ Core plan: Ember reads every sheet natively (scans and bilingual included) at scale, Ember re-checks values that fail a physics check, code does the math and the import file. Win on polish + evidence + a live run.

---
## Phase 0 evidence (Nov 26, 1:30 PM): Steps 5–6 updated
Data: 26 real Baldor/ABB motor info packets (8–10 pages each) from 9 categories. Answer key = Baldor's own product database (baldor.com/api/products/<id>), saved and fingerprint-checked. Total spend: **$0.0313** (41 calls).

| What Ember got | Accuracy vs vendor data | Missing | Wrong | $/sheet | Input tokens |
|---|---|---|---|---|---|
| Full packet, effort minimal (5 sheets) | **97.3%** (72/74) | 0 | 2 | $0.0027 | ~26,000 |
| Pages 1–2, minimal (5) | 82.4% | 12 | 1 | $0.0008 | ~5,900 |
| Page 1 only, minimal (26) | 44.9% | 199 | 11 | $0.0004 | ~2,940 |
| Page 1 only, low (5) | 45.9% | 40 | 0 | $0.0006 | ~2,940 |

What it means:
- **Page 1 is a cover sheet** (just the description line). The specs are mostly on page 3, sometimes page 2. "Missing" = Ember correctly left blank what isn't on the page. **It didn't guess**: 199 missing vs 11 wrong.
- Of the 2 "wrong" on the full packet:
  - CTM1763T efficiency: the datasheet prints 88 / 85.2 (two speeds); Baldor's database says 91.7, which **appears nowhere in the PDF**. Ember was right about the document; the vendor's database disagrees with the vendor's own datasheet. That's a real data-quality catch and a demo moment.
  - CEWDM3546-H current: Ember gave the 230/460 V values; the key also lists 208 V. Partial.
- Remaining page-1 errors are mostly naming: enclosure XPFC/XP/OPSB/OPEN (vendor codes) vs the database's TEFC/ODP. That's the normalisation layer's job. Ember read "N" from the description as a design code twice (a small guess).
- Reasoning tokens at minimal: ~180 per call (≈60% of output); "low" doubles them for no gain here. **Use minimal.**
- Speed: ~4–6 s per call, sequential. Rate limit 3,000 req/min, so 1,000 sheets in parallel takes minutes.

Cost math (measured, not guessed):
- Full packet: $0.0027/sheet → 1,000 sheets ≈ $2.70; 2,000 ≈ $5.40 (too close to the $8 stop).
- Spec page only (code finds the page, Ember reads it): ≈ $0.0004–0.0005/sheet → 2,000 ≈ $1. **Next test.**

Data access:
- Baldor's site blocks scripted downloads. The PDFs came through the browser with the user saving them. A 1,000+ sheet run can't rely on scraping Baldor → **still OPEN for Step 6**: need a source that allows bulk use, or a smaller honest scale.

Gate status now:
- Step 5 (kill test): extraction works on real data with an independent answer key → PASS on "works with real data". The cheap-model argument still needs the "continuous" framing.
- Step 6 (polish feasibility): accuracy and cost PROVEN on 26 sheets; bulk data source still UNPROVEN.

### Bulk data source search (Nov 26, 1:40 PM): Step 6 still OPEN
- Baldor/ABB: real datasheets + the vendor's own spec database (ideal answer key), but the site blocks scripted downloads. Fine for a hand-collected eval set (26 now); NOT a legitimate 1,000+ bulk source.
- AAS-RAIL paper (arXiv 2609.07334): 200 datasheet ↔ Asset Administration Shell pairs from 4 manufacturers (electrical engineering + fluid power). The repo (github.com/janek-gross/aas-rail, MIT) has the code but NOT the data; the sample names show Wago and Festo. Lead: those manufacturers publish AASX "digital nameplate" files next to their PDFs, which would be a machine-readable answer key by industry standard. Terms and bulk access unchecked.
- Stanford hardware datasheets (Zenodo 4558344): open archive of PDF datasheets (transistors, op-amps, circular connectors), 3.8 GB. Openly downloadable, but electronics, not plant equipment. Fallback only.
- Next check: does Festo/Wago (or another vendor) allow bulk download of PDF + AASX? If not: an honest smaller scale (hundreds of sheets, collected by hand) + the "continuous" framing (cost per new sheet), not a 2,000-sheet scrape.

### Bulk source FOUND (Nov 26, 2:00 PM): Common Crawl
- Common Crawl = the public web archive; its terms allow reuse, and fetching from it doesn't touch vendor servers at all.
- Its index lists Baldor's own datasheet packets: www.baldor.com/api/products/<id>/infopacket, archived as full PDFs (~0.5–1 MB; CC cuts files at 1 MB, and most packets fit). It also holds Baldor nameplate PDFs.
- Measured: **85 unique motor packets in the latest crawl alone; 148 unique after 1.5 crawls.** ~100+ crawls exist → likely 1,000+ unique Baldor packets. Other vendors (Grundfos, WEG, KSB, Flowserve, Emerson) have so many PDFs that the index times out on a whole-domain query; they need page-by-page queries (doable from a script).
- Bonus corpus: SafeDocs CC-MAIN-2021-31-PDF-UNTRUNCATED (≈8M PDFs refetched untruncated, public on digitalcorpora.org) for mixed/old/scanned vendor sheets.
- Answer key at scale: the API JSON doesn't seem to be archived. Next check: Baldor /catalog/<id> HTML pages (server-rendered spec table) in CC. The index returned 503 when queried from the browser; retry from a script. The hand-collected 26 keys (vendor DB) stay the sealed eval set either way.
- Plan: phase0/cc_collect.py on Bhargavi's PC: (1) list infopacket URLs across crawls with polite retries, (2) fetch each PDF as a WARC byte range from data.commoncrawl.org, (3) same for catalog pages. → Step 6 data feasibility becomes PROVEN once ≥1,000 sheets are on disk.

## Phase 0 CLOSED (Nov 26, 2:00 PM): final numbers. Total spend $0.0854 (≈180 calls)
| Setting | Accuracy vs Baldor DB | + name mapping | $/sheet | Input tok |
|---|---|---|---|---|
| Full packet (5 sheets) | 98.6% | 98.6% | $0.0027 | ~26,000 |
| **2 spec pages picked by code + prompt v2 (26 sheets)** | **93.4%** | **94.8%** | **$0.00077** | ~6,250 |
| 2 spec pages, prompt v1 | 92.1% | 93.4% | $0.00079 | ~6,150 |
| 1 spec page | 80.6% | 81.9% | $0.0005 | ~3,265 |
| Page 1 only | 45.7% | 47.2% | $0.0004 | ~2,940 |

Chosen setting: **2 code-picked pages, prompt v2, effort minimal → ~$0.0008/sheet → 2,000 sheets ≈ $1.60.**
11 of 15 fields at 25/25 or 26/26 (catalog no., HP, volts, Hz, FLA, frame, phase, design code, poles 25/26, SF 24/26, PF 22/23).

What's left and why:
- insulation_class missing on 11: it sits on a page the picker didn't choose → fix the page picker (add nameplate words), not the model.
- Enclosure 5 = vendor codes (XPFC/OPSB/OPEN) → name mapping; 1 real error (TEAO read as TEFC).
- Speed 1770 vs 1775, PF 67 vs 70: **both numbers are printed in the PDF** (nameplate vs performance test table). The datasheet holds two "right" answers; the database keeps one. The prompt needs "nameplate value".
- Efficiency 88 vs 91.7 (CTM1763T): 91.7 is not in the PDF at all, so the vendor database contradicts the vendor datasheet. Demo moment.
- Physics check case proven (spec v1): Ember gave 1800 rpm (synchronous) for a 4-pole 60 Hz motor; slip 0 is impossible → the check catches it.

Reliability (matters for the live demo):
- 1 of ~180 calls hung >180 s; several took 50–66 s; typical 5–10 s. → Parallel workers + 90 s timeout + retry; never block the demo on a single call.
- The hung call WAS processed: on its retry, 6,260 of 6,278 input tokens came back cached. **Assume hung calls are billed.**
- Prompt caching works on repeated PDF content (cached input $0.004/M).

Gate status:
- Step 5 kill test: works on real data with an independent answer key → PASS. Remaining: frame "continuous" use for the cheap-model argument.
- Step 6 polish feasibility: accuracy + cost + reliability PROVEN. Bulk data: Common Crawl found, collection script pending → PARTIAL.

## Phase 0 FINAL: method chosen (Nov 26, 2:05 PM). Total spend $0.1173
| Method (26 real Baldor packets, effort minimal) | Raw | + name mapping | $/sheet | Avg s |
|---|---|---|---|---|
| **Whole packet as TEXT (code extracts it, layout mode)** | **97.4% (+2 doc≠DB)** | **99.0%** | **$0.00044** | **2.6** |
| Field-cover pages as PDF/images, prompt v3 | 97.1% (+3 doc≠DB) | 98.7% | $0.00079 | 9.1 |
| Full PDF (5 sheets) | 98.6% | 98.6% | $0.0027 | 5.6 |

DECISION: core pipeline = code extracts the text layer of every page (pypdf layout mode, spaces collapsed) → Ember reads the whole packet as text with a strict JSON schema at effort minimal → code normalises names + runs physics/range checks → failures re-asked with page images → scanned PDFs (no text layer) go straight to images.
- 2,000 sheets ≈ $0.90. Leaves >$8 of headroom for dev, ablations, escalations and live demos.
- Why it works: Baldor packets are digital PDFs. As a PDF file, each page costs ~2,500 tokens (Ember renders page images); as text, the whole 10-page packet is ~1,700–3,400 tokens.
- No timeouts or long calls in the text run (max 5 s), unlike the image runs (up to 66 s and 1 hang).

Caveats to carry into the docs:
- 26 sheets, one vendor (Baldor), all digital. Must re-measure on a larger, mixed set (other vendors, scans) before claiming a number in the write-up.
- The image path (for scans and escalations) is measured only on digital pages so far.
- Answer keys exist only for these 26 (vendor DB). For a larger eval: Baldor catalog pages via Common Crawl (pending), or hand-labelled + hash-sealed before running.

## Scope decision (Nov 26, 3:30 PM): "add pumps / more equipment classes?" run against v7
Corpus check: 400 random Common Crawl Baldor sheets = 329 AC motors + ~50 other motors + 14 DC motors + 4 grinders/gearmotors. Baldor = motors; other classes need other vendors.
v7 verdict: NO to pumps in the core (said once).
- Core truth "finish to production polish, not most impressive": pumps add impressiveness, not finishability.
- Step 6: pump datasheets and pump answer keys unproven.
- Step 8: already past first quarter with no code; polish before features.
- Step 10: the full live run on real data is already covered by ~3,800 motors.
- Only Step 7 (usefulness: plants are mixed) favours it.
DECISION:
1. Motors only, to production polish (3,800-sheet live run, sealed keys, baseline, replay site, video).
2. Ember classifies each sheet first; non-motors flagged "unsupported type".
3. Second/third MOTOR vendor (WEG, Siemens) if they're in Common Crawl: same schema and physics, different layouts/languages → "messy real-world" + a real job for vendor learning.
4. Pumps = P2 stretch, revisit only if the motor build is polished and deployed by Dec 1.
Override: none so far (if overridden, record the reason here).

## Step 6 data: PASS (Nov 26, 4:00 PM)
- Common Crawl fetch done: **3,976 Baldor datasheet PDFs** on disk (phase0/cc/pdf); 26 skipped as truncated by CC; 0 corrupt.
- Classified from each packet's cover line: **3,433 motors** (HP/kW + RPM/DC), 543 other (drives, grinders, parts, odd descriptions). All have a text layer → the cheap text path works for all of them.
- Projected cost to read all 3,433 motors with the chosen method: ≈ 3,433 × $0.00044 ≈ **$1.51**.
- Answer keys: 26 sealed-quality keys now; ~200 more to fetch from Baldor product data via the browser (slow, human pace) for the sealed eval set.
- Second vendor: 2021 SafeDocs corpus has almost no other-vendor motor datasheets (matches were mostly name noise). Lead: Siemens per-product datasheet service (mall.industry.siemens.com/spice/docuservice) in recent crawls; probe pending (`cc_collect.py siemens`).

## Second vendor (Nov 26, 4:15 PM): not available in bulk
- Siemens per-product datasheet service in Common Crawl, 12 recent crawls: 13 datasheets, all drives, 0 motors. SafeDocs 2021: almost no other-vendor motor datasheets (matches were name noise).
- DECISION (as agreed if negative):
  - Scale run = Baldor only, 3,433 real motors.
  - Generalisation proof = a small mixed set (a few dozen sheets) from 3–4 other vendors (WEG, Siemens, Marathon/Regal, TECO, Nidec), incl. scans and a German/bilingual sheet, saved by hand from public manufacturer pages, with hand-written answer keys sealed by hash before scoring.
  - The write-up says it plainly: large numbers on one vendor + a smaller cross-vendor proof.

## SEALED answer keys (Nov 26, 21:18 UTC, before any Ember run on these motors)
- phase0/eval/eval_keys_200.json: 200 Baldor motors (stratified: 1PH/3PH/DC, fractional→XL HP, multi-speed, 50 Hz), source = Baldor product data read via the browser at human pace.
  SHA-256 **cbf3bc009401b5606768457212e2b1633132d6eba869e29f80e6a35882bf390c** (matches the hash computed in the browser at download).
- phase0/eval_codes.json (which 200 motors, picked by seeded random stratified sampling, seed 20261126): SHA-256 8eb8e9a1b27a51e48f0c69327cd56c6a7424cfca493c63273a1b3c28bbe66a3b
- The 26 Phase 0 keys (phase0/data/*.json, concatenated in sorted order): SHA-256 bf950c7c75ebe353f44dc4873b764529d4ec463dedc10784596b09c01381733b. NOT held out: they were used to tune the prompt and the page picker; report them as the dev set.
- Rule: the 200-key set is scored ONCE with the frozen product pipeline; failures stay in the results.
- Siemens follow-up (4:30 PM): the old Siemens online-store datasheet service is retired (13 drive sheets in 12 crawls). Its replacement, SiePortal, builds product pages from authenticated data feeds: the product result never renders and the spec feed returns 401 without a login → not archivable, not used. Siemens/WEG sheets for the mixed set come only from openly posted copies (distributor sites), saved by hand.
- FINAL data plan: Baldor at scale (3,433 motors) + 200 sealed keys + a small hand-collected cross-vendor set.

## Phase 0 round 6 — Ember as an agent with tools (Nov 27)

Scorer made STRICT first (exact value sets, no substring / "any number" passes). Re-scored all earlier runs; old lenient files kept in phase0/runs/*_lenient_nov26.*.
Physics check tested free before any spend: 0 false FAILs on 26 correct drafts (3 REVIEW = permanent-magnet motors at synchronous speed, correctly undecidable by code); planted-error catch rates: sync speed copied 23/23, 230/460 currents swapped 14/16, kW typed as HP 21/23, current x10 21/23, efficiency digit slip 10/23, PF/eff swapped 0/23 (not catchable by physics; do not claim).

| method (26 dev sheets, effort minimal) | strict accuracy | +enclosure mapping | $/sheet | cached input | tool calls/sheet |
|---|---|---|---|---|---|
| textv3 (single call) | 96.3% | 97.9% | 0.00044 | – | – |
| agent (tools, prompt v1) | 96.9% | 98.4% | 0.00079 | 64% | 1.4 |
| agent2 (tools, flags required) | 96.9% | 98.4% | 0.00076 | 64% | 1.1 |

- Tool calling reliable: 26/26 sheets called run_physics_check with tool_choice "auto"; 26/26 final answers.
- Accuracy gain over textv3 is within noise. The agent's value is NOT read accuracy; it is what the score can't see:
  - ECS100T2H5EF4: nameplate is a drawing with no text layer; agent opened page images and read 7 fields (eff 93.7, PF 97.3%, SF 1.00, 230 V, FLA 10.5 A ...) — verified by eye against page 4. Answer key has none of these fields.
  - 3/3 permanent-magnet motors at 1800 rpm: kept, each with a flag citing the printed motor type.
  - Sheets contradicting themselves (verified in PDF text): EJMM4107T-G insulation F (spec) vs H (nameplate); 4 sheets where the performance-data page header says Enclosure TEFC while spec/nameplate say TEAO/TENV/XPFC (AFM3529, CCPX18346T, CESSWDM3546-5, ECTM3774T-G-AO); CTM1763T and M1711T print NEMA Nom. Eff. 0 and Power Factor 0.
  - The 6 'wrong' enclosures vs the vendor database are this same pattern: the vendor DB says TEFC where the nameplate says XPFC. The vendor's own database inherits the performance-page error.
- Flag noise: agent2 also flags expected nameplate-vs-test-table differences (1775 vs 1770 rpm). Product needs a flag TYPE so only real contradictions reach the review queue.
- Projected full run: 3,433 x $0.00076 ≈ $2.60.
- Decision: the product pipeline is the agent (agent2 prompt). Spend to date: $0.1576.

## Correction (Nov 27): cross-vendor data
The `cc/extra/` folders (~4,400 files) are mostly manuals and brochures, not datasheets. Real cross-vendor motor datasheets: ~70 (Leeson, Marathon, IronHorse, others). Treated as a small P1 set with 30 hand-written sealed keys, reported separately. Not "4,000 cross-vendor sheets".

## Docs status (Nov 27)
01-PRD v3, 02-UIUX v2, 03-BUILD-SPEC v1 written Nov 27; split back into the standard 6-doc set (03 App Flow, 04 TRD, 05 Backend Schema, 06 Implementation Plan) on Nov 28. Superseded versions archived.


## Decisions Nov 28, 10:00 ET (declared BEFORE any Ember run on the sealed 200)
Inputs: Claude Code's doc review + an independent reviewer (4 blockers, 13 major). Decisions:
1. **Corpus = AC motors only, by a fixed rule.** A motor (cc/catalog_kinds.json kind=motor, 3,433) is AC if its catalog description contains `<digit>PH` or `<digits>VAC` (regex `\dPH\b|\d\s*VAC\b`, case-insensitive). Result: **3,277 AC**, 156 unsupported (121 clearly DC, 35 unclear), excluded at intake with status `unsupported`.
   - phase0/cc/manifest_ac_motors.txt SHA-256 de432c2f51a45fbc1d893af2c47f7a772fe2657aac0ad976c6ee8b98b53ca8d6
   - phase0/cc/manifest_unsupported.txt SHA-256 251f12e3585f46c3bd7693ec04029d752e06b03cbfe0bc872f1c9cef4a5af5e9
   - Sealed 200: **185 AC are scored**, 15 excluded by this rule. The 26 dev motors are all AC (14 of them are in the CC corpus).
2. **Sealed eval = scoring the full run's saved outputs** for the 185 (no second Ember run, $0). The full run must use the frozen pipeline (tag `agent-v3`); the scoring commit is tagged `sealed-eval`.
3. **Register comparison only where a register exists:** 26 dev sheets now; the 200 sealed keys become a register only after the sealed scoring lock exists (`backlog register-load --sealed` refuses otherwise). The full-run headline is the sheets' own contradictions.
4. **Enclosure compare:** queue a register_mismatch only if the enclosure family or explosion-proof status differs; code-only differences (OPSB vs ODP) are logged as info.
5. **Register value printed elsewhere on the sheet as a test/load-table value** → expected_variation (info), not a mismatch.
6. **Public trace:** packet text replaced by its SHA-256 + page count; prompts, tool calls and tokens kept. Full traces stay local.
7. **Planted-error test** saved as phase0/planted_errors.py (reproduces all 6 rates exactly; efficiency slip = min(99.9, eff + 9); base = 23 drafts with no FAIL/REVIEW; current swap only on 16 drafts with ≥2 currents).
8. **Prompt base:** the current `AGENT_INSTRUCTIONS` in phase0/agent_phase0.py IS the agent2 text (v1 was edited in place before the agent2 run; the `PROMPT_VERSION` dict in that file is a stale leftover). It already contains INSTRUCTIONS_V3. Product prompt name: `agent-v3`.
9. **Budget (unified):** planned $3.15 (dev re-measure $0.03 · trial 100 $0.08 · full run 3,277 ≈ $2.49 · sealed $0 · cross-vendor $0.06 · register explanations $0.10 · demo reruns $0.20 · spare $0.19) + Phase 0 $0.16 = **$3.31**; $4.69 headroom under the $8 stop. Hung calls assumed billed at $0.002 (raised from Phase 0's $0.001 on purpose: agent calls are larger).
10. Phase 0's `download()` in run_phase0.py was tried once against baldor.com with an identifying User-Agent ("Datasheet Backlog research; contact: github…"); it was blocked. All 226 answer keys and 26 dev PDFs were then saved by hand in the browser. The research copy keeps the function with this note.

## Decision Nov 28, 10:00 ET: online judging has no Q&A
Judges score the write-up, video and repo without asking questions, so every likely objection must be answered in the material. The biggest one is "one vendor, one layout: a template parser could do this". Changes: cross-vendor set promoted from "first cut" to P0 at 15 sheets (keys hand-written by Bhargavi, sealed before the run); baseline-vs-agent shown in the video; write-up gets a visible Honest limits section. New cut order: F12 → Evidence polish → cross-vendor beyond 15.

## Rule Nov 28, 10:00 ET (Bhargavi)
Nothing is cut without asking her first. Cuts made before this rule (pumps, DC motors, vendor playbook, scan path as a separate feature, the computer-use clip) are listed for her review; forced ones (Siemens login, 226-motor register, no real scanned/German sheet) can't be reversed without new data.

## Decision Nov 28, 10:05 ET (Bhargavi): everything back in scope
Bhargavi reviewed the earlier cuts and chose to restore all of them. Claude's one disagreement, recorded: pumps have no data on disk (the 543 non-motor Baldor files are servo motors, encoders, grinders; no vendor folder holds pump datasheets), so pumps start with a data hunt and risk motor polish. Decisions:
1. **DC motors back in.** Corpus = all **3,433** motors (manifest_ac_motors.txt + manifest_unsupported.txt together). The physics check gains a DC branch (power balance HP·745.7 ≈ V·I·η, no synchronous-speed check; SKIP for anything AC-only). Maximo class MOTOR-AC or MOTOR-DC by the same description rule. The **sealed eval scores all 200** (no exclusions). This replaces Nov 28 decision 1's exclusion; the rule is changed before any sealed run, and both manifests keep their hashes.
2. **Cross-vendor: all ~70 real motor sheets**, with hand-written keys (Bhargavi), hashed and committed before the run.
3. **Computer-use clip** (≈15 s of Ember entering checked values into a real maintenance-system screen) in Phase 5. Needs a real CMMS screen (trial or open-source), never a fake one.
4. **Pumps back in**, gated: Phase P0 = a free data hunt (Sunday, ~2 h, $0) for real pump datasheets + answer keys not written by us. Build (schema, hydraulic physics, keys, screens, demo scene) only after Phase 3, with Bhargavi deciding on the hunt's results. No pump numbers are claimed until measured.
5. Vendor playbook learning and a separate scan path stay merged into the agent's tools (they were duplicates, not removed capabilities).
Budget: full run 3,433 × $0.00076 ≈ $2.61; total plan ≈ $3.50 + pumps (TBD after the hunt); stop stays $8.

## Doc fixes Nov 28, 10:30 ET (Claude Code review #2)
- Prompt agent-v3 exact text written in 04-TRD §2.4 (word-for-word edits to the Phase 0 text, incl. cause rules).
- motor_type is read by Ember from the sheet (schema + run_physics_check arg); manifests are only a fallback. Reason: the description classifier calls some real AC motors "unclear" (e.g. ECTM3774T-G-AO).
- DC untested before scoring: trial 100 must include >= 10 DC sheets checked by hand before the full run; eval-sealed reports unscored fields per sheet.
- Register rule 3 narrowed to load-table/test rows for 4 numeric fields; enclosure never reaches rule 3 (keeps CCPX18346T queued).
- Seal made checkable: after the lock, the sealed key file is committed.
- Ledger invariant fixed: eval-dev also writes api_calls rows.
- "unsupported" now means only a non-motor PDF in a folder run; UNSUPPORTED_MANIFEST renamed DC_MANIFEST (file name unchanged, hash unchanged).
- Computer use given a technical contract (04-TRD §8); Meta feature names aligned (Tool calling, Structured output).
- Cross-vendor reality (checked on disk by Claude Code): ~100 real motor sheets in 3 layouts (AutomationDirect template x66 across 5 brands, WEG x26, TECO x8), not 70 layouts. Count to key: Bhargavi's decision (pending).

## Decision Nov 28, 10:30 ET (Bhargavi): cross-vendor keys
Run the agent on all ~100 real cross-vendor motor sheets; hand-key and score 49: all 26 WEG, all 8 TECO, 15 AutomationDirect-template sheets (3 per brand: Leeson, Marathon, IronHorse, LS, Toshiba). Results reported per layout. All ~100 count for flags / contradictions / image reads; only the 49 are scored, and the write-up says so. TECO n=8 is stated as small. ~735 values, ~4-5 h of keying (Mon).

## Alignment check Nov 28, 10:45 ET (planning session)
Fixed: CLAUDE.md tags/scopes (pumps, computer); stale $2.74 and "~70" lines; Phase 2 loads the dev register before the full run (R0); PRD §11 + UIUX §7 demo now include the baseline-vs-agent scene, a cross-vendor sheet and the computer-use step (≈175 s). Added 06 §1.2: Bhargavi's non-code actions with deadlines (organizers' answer on Claude Code use: today; Muse Code decision; engineer quote; keys; Usage screenshot).

## Nov 28, ~11:00 ET: engineering standards
Bhargavi: the docs were vague on folder structure and build practice. Added 07-ENGINEERING-STANDARDS (full repo tree, import layers enforced by a test, public signatures, Python 3.12 + uv + ruff + mypy strict, error hierarchy + exit codes, logging rules, test pyramid with fake_ember, web app structure, API → generated TS types, pre-commit + gitleaks, CI, Windows setup, definition of done). TRD §1.2 now points to it. Phase 1 spec U1 expanded; Claude Code's Phase 1 plan reviewed in phases/PHASE-1-plan-review.md.

## Note Nov 28 (Claude Code, Phase 1 U4): one deliberate change to the Phase 0 physics check
In Phase 0 `physics_check`, efficiency and PF were converted from percent to fraction only inside the power-balance block. When that block is skipped (any of HP, V, I, efficiency or PF missing), the range checks received the raw percent: "efficiency 9370.0% (expected 50-99%)" → a false FAIL. It never fired on the 26 dev drafts (0 FAIL measured), but in a fuzz of 1,066 field-removal cases it changed 705 results. The product converts always. Checked against the Phase 0 function on those 1,066 cases: the only differences are efficiency_range / power_factor_range when power balance is skipped; detail strings and every other check are identical; false-alarm (0 FAIL, 3 REVIEW) and all 6 planted-error rates are unchanged. Re-measured by eval-dev with agent-v3.

## Note Nov 28 (Claude Code, Phase 1 review fixes): pypdf version and independent reviews
- **pypdf.** The product pins pypdf 5.1.0. Evidence that Phase 0 ran on it: the only `pypdf` installed on this machine is Anaconda's (Python 3.12.7, pypdf 5.1.0); the Python 3.10/3.11 installs have PyPDF2 3.0.1, a different package that `from pypdf import ...` can't load. Phase 0 didn't record its version and saved no packet text, so the data test (packet_text byte-identical on 3 dev PDFs) proves the port, not the version; this note is the version evidence.
- **Independent reviews.** From Nov 28 every work unit is reviewed by a separate agent against the docs. Review of U1-U6 found no blockers; fixed: DC branch keeps current_falls_as_voltage_rises (TRD §2.2 excludes only sync speed, PF, poles, frequency); unknown-type detail exactly "motor type unknown"; TRD §2.2 lists the two changes Ember sees; tool definitions now compared with Phase 0's TOOLS exactly; search chip counts every match (TRD §3); sealed-keys test covers default paths (mutation-checked); layer test covers third-party/network imports; pre-commit secret/PDF checks cover eval/ again; gitleaks allowlist anchored and the local hook on the CI version (8.24.3).

## Phase 1 eval-dev, Nov 28 13:31 ET: agent-v3 on the 26 dev sheets (commit a09ce02, report eval/dev_a09ce02.md)
| prompt (effort minimal) | strict accuracy | +name mapping | $/sheet avg (max) | avg input tok | cached input | tool calls/sheet | called the check |
|---|---|---|---|---|---|---|---|
| agent-v3 | 96.6% (368/381; +2 doc≠DB, +4 extra-but-printed) | 98.2% | 0.00113 (0.00278) | 10517 | 56.1% | 1.1 | 26/26 |

- 26/26 valid final answers; all 9 expected queued flags FOUND; 3/3 PM motors judgement/sync_speed; ECS100T2H5EF4 image_read.
- Cost: output is about half the bill (~1,290 output tok/sheet incl. ~390 reasoning; 49 expected_variation info flags across 26 sheets); input +21% vs agent2 (8,666 → 10,517); cached share 56% vs 64%.
- Run spend $0.0294. Before it, a run at aaaee97 used a rejected API key: 26 × HTTP 401, recorded as $0.026 assumed-billed (the ledger rule; Meta likely charged $0). Fixed in a09ce02: a 401/403 now stops the run after one call. Ledger total $0.2130.
- 7 EXTRA queued flags, marked by Bhargavi against the PDFs: **real** CESSWDM3546-5 power_factor_pct (nameplate PF 70 vs 67 on spec and performance pages), CXT31004T-5 frame (405TC vs 405TSC), ECS101M0H1DC4 full_load_current_a (1.2 A @ 460 V vs 1.05) and service_factor (1.15 vs 1.00); **false** FDL3501M efficiency / power factor / speed printed_zero (only the load table's S.F. column prints 0; the rated values are printed).

## Decision Nov 28 (Bhargavi): Phase 1 cost and agent-v4
1. **Cost $0.00113/sheet accepted** in place of the ≤ $0.0010 target (Phase 1 spec §5 item 4; 06 Phase 1). Reason: the target was set from agent2 before typed flags; the extra output is the flag types. Projected full run 3,433 × $0.00113 ≈ $3.88 (was $2.61); the $8.00 stop is unchanged.
2. **agent-v4** = agent-v3 + one rule (04-TRD §2.4 edit 6): printed_zero only when the rated/nameplate value itself is printed as 0; empty or zero load-table cells (e.g. the S.F. column) are not contradictions. expected_variation flags are kept. Re-run eval-dev (Bhargavi); expected: FDL3501M's 3 flags gone, the 9 expected + 4 real extra flags still found.

## Phase 1 eval-dev, Nov 28 13:47 ET: agent-v4 run 1 (commit ad862d3, report eval/dev_ad862d3.md)
- Strict 96.9% (369/381; +name mapping 98.4%); 26/26 called the check and gave valid finals; 9/9 expected flags FOUND (CTM1763T / M1711T printed_zero kept); FDL3501M's 3 false printed_zero flags gone. Avg $0.00106/sheet (max $0.00203); cached input 61.7%. Run spend $0.0276; ledger $0.2406.
- Of agent-v3's 4 real extras only CESSWDM3546-5 PF is queued. ECS101M0H1DC4 current (1.2 vs 1.05) and SF (1.15 vs 1.00) came back as expected_variation (info, not queued); CXT31004T-5 frame (405TC vs 405TSC) not flagged.
- 2 EXTRA flags marked by Bhargavi: CESSWDM3546-5 PF **real**; CXT31004T-5 enclosure TEFC vs "TEF" **false** (truncated header description).

## Decision Nov 28 (Bhargavi): agent-v4 cost and variance check
1. **Cost $0.00106/sheet accepted** (agent-v4 run 1) in place of the ≤ $0.0010 target, as for agent-v3 ($0.00113). Projected full run 3,433 × $0.00106 ≈ $3.64; the $8.00 stop is unchanged.
2. **Measure run-to-run variance before tagging:** agent-v4 run twice more on the same code (2 × ≈ $0.03), run directories archived between runs (data/archive/). Table: for each real contradiction (the 9 expected + CESSWDM3546-5 PF, CXT31004T-5 frame, ECS101M0H1DC4 current, ECS101M0H1DC4 SF), how many of the 3 runs queued it, plus accuracy and cost per run. Bhargavi then picks agent-v4 or an agent-v5.
3. Tag = the frozen prompt version (`agent-vN`), per the docs edit b604f39.

## Decision Nov 28, 13:51 ET (Bhargavi): Claude Code use
Building the code with Claude Code is fine; no organizer confirmation needed. Muse Ember stays the only model inside the product; the README discloses that the code was written with Claude Code from these docs.

## Phase 2 spec v2 (planning session, Nov 28 14:10 ET)
Reviewed Phase 2 v1 against the Phase 1 code, docs 01–07 and today's decisions; rewrote it as v2 (changes listed in its §8). Costs everywhere moved to agent-v4's measured $0.00096/sheet (3 dev runs; estimate constant $0.00100): full run ≈ $3.30 (limit $4.00), plan ≈ $4.49 total incl. $0.29 spent, ≈ $3.50 headroom under the $8 stop. 07 §2.1 gains `agent.run_sheet(..., on_tool_call=None)` for live tool_call events.

## Decision Nov 28 (Bhargavi): agent-v4 frozen (3-run variance check, eval/dev_variance_agent-v4.md)
- Three agent-v4 runs on the same code (ad862d3; runs at ad862d3, 002c128, c7ac409): strict 96.9% (369/381) in all three; avg $0.00106 / $0.00091 / $0.00089 per sheet, **$0.00096 over 78 sheets** ($0.0745 total); cached input 62% → 82% as the cache warmed.
- **9 expected queued flags: 27/27.** Real extras, queued in: CESSWDM3546-5 PF 2/3, CESSWDM3546-5 rated speed 1/3 (nameplate 1775 vs spec 1770; marked real), ECS101M0H1DC4 current 2/3, ECS101M0H1DC4 SF 2/3. When not queued they were still reported, typed expected_variation (info).
- **False queued flags: 1 of 35** (run 1, CXT31004T-5 enclosure TEFC vs truncated "TEF").
- **Known limit:** CXT31004T-5 frame 405TC vs 405TSC queued 0/3 (agent-v3 caught it once). No agent-v5.
- Frozen: PROMPT_VERSION agent-v4, tag `agent-v4` on ad862d3 (the code all three runs used). Ledger total $0.2875.

## Decision Nov 28 (Bhargavi): register compare rule 1b, `register_partial`
Phase 2 U6 review ran compare on the saved agent-v4 dev outputs (eval-dev-c7ac409) against the dev keys: of 8 queued register flags on the 14 dev sheets in the corpus, 4 were real (CCPX18346T and CDRX28324T XPFC vs TEFC; CTM1763T efficiency 88 vs 91.7; ECS101M0H1DC4 SF 1.15 vs 1.50) and 4 were the sheet printing more ratings than the register (scorer "extra": speeds 1755//1465 and 3520//2920 at 60//50 Hz; currents 19.2/16.8 and 32/12). Decision: TRD §2.5 rule 1b, "every register value matches and the sheet prints more ratings → info flag, cause register_partial" (code-made, like enclosure_naming; never queued). 05 flags.cause enum and TRD §2.5 updated.

## Decision Nov 28 (Bhargavi): resuming a run at a new commit
U8 review: a paused run (e.g. R2's sanity stop) resumed after a code fix would mix results under one commit. Decision: `--resume` is allowed at a new commit only if the frozen files (prompt, tools, physics, intake; plus score.py for eval-sealed) still match `agent-v4`; each sheet records the commit that made its Ember calls (`sheets.ember_commit`), Ember's answer is stored (`sheets.final_json`), and after a resume at a new commit the code-only steps (normalise + register compare, $0) are re-run over ALL done sheets so every stored sheet is derived by the same code (fields with a reviewed flag keep their reviewed value). `runs.commits` records both; shown in `backlog status`, report.md and sealed_results.md.

## Phase 3 spec review (planning session, Nov 29 ~09:15 ET)
Phase 3 spec re-read against 02/03/04/05/07 and the Phase 2 code; 12 gaps fixed (its §8). Main one: the Live table's values and flag chips aren't in `sheet_done`; the SSE endpoint and replay-export now enrich rows from the store, so R2 needs no change. TRD §3/§6 and 05 updated (boxes endpoint, register upload, enriched events, replay boxes/lines/traces, sheets.description + text_source).

## Phase 2 R1 trial and agent-v4.1, Nov 28-29 (Bhargavi + planning chat; measured by Claude Code, $0)
- R1 trial (`trial-31d985e-100`, agent-v4, 100 corpus sheets incl. 12 DC): 100/100 done, 0 errors, **$0.3696 = $0.0037/sheet** (3.9x the dev set's $0.00096); 502 `get_page_image` calls on 84 sheets; ledger $0.6571. R2 not started (projected ~$12.8 > budget).
- Cause, measured on all 3,433 corpus PDFs and the 26 dev PDFs (free): pypdf's layout mode doesn't read form XObjects, and Common Crawl corpus PDFs draw their content inside one. **3,344 of 3,433 corpus sheets** have a page whose layout text is header-only (<= 150 chars) while plain text has > 500 chars (17,671 of 29,916 pages; 195 of the 200 sealed sheets); only **11** sheets have no rich text at all. Dev: 23 of 26 sheets, 42 of 230 pages, but only performance/drawing pages: dev spec and nameplate pages have full layout text.
- Fix (agent-v4.1, `intake.packet_text`): only for a hollow sheet (no page with > 150 chars of layout text) each page with > 500 chars of positioned text is rebuilt into "Label | value" rows from pypdfium2's text rectangles. Any sheet with a real layout page keeps Phase 0's exact text: **all 26 dev packets byte-identical** (tests/data/test_intake_data.py). pypdfium2 chosen over a pypdf position rebuild after a side-by-side comparison on CEUHM3546T p2-4 and 1251 p2-3: pdfium gave labelled rows for the whole table (62/70 lines), pypdf left the later rows as unlabelled values (61/375).
- **eval-dev x3 skipped (Bhargavi):** the 26 dev packets are byte-identical and the instructions/tools/schema are unchanged, so a dev re-run would only re-measure noise. Measured instead: `eval-dev --pdf-source corpus --compare eval-dev-c7ac409` (the 14 dev motors that are in the corpus, from their corpus PDFs, vs the same 14 from dev PDFs, every field difference listed) and a re-trial of the same 100 sheets.
- **Gate before R2 (Bhargavi):** <= $0.0015/sheet on the re-trial; accuracy on the 14 within ~3 points of 96.9% with every difference explained; no flood of false contradictions in the R1 inspection.

## agent-v4.1 measured, Nov 29 (commit d954298; runs by Bhargavi)
- **14 dev motors from corpus PDFs** (`eval-dev --pdf-source corpus --compare eval-dev-c7ac409`, eval/dev_corpus_d954298.md): strict **95.5%** (192/201; +name mapping 97.5%) vs **95.0%** for the same 14 from dev PDFs (agent-v4 run c7ac409); 0 page images (dev run: 4); $0.00128/sheet. 48 field values differ in format only; **1 score differs**: ECS101M0H1DC4 service_factor, dev PDF read 1.15 (doc≠DB), corpus PDF read 1.5 (matches the key 1.50; the two PDF versions print different SF).
- **100-sheet re-trial** (`trial-d954298-100`, same 100 sheets as R1): 100/100 done, 0 errors; **$0.00139/sheet** from each sheet's final attempt (was $0.0037); **page images 1** (was 502); page check fails 15 (was 592); queued flags 58 (was 54): nameplate_vs_spec 22, printed_zero 14, perf_header_enclosure 9, other 9, check_fail 4. Run total $0.1816 incl. $0.030 of billed hangs: one Ctrl+C reached the runner twice on Windows and cancelled 15 in-flight sheets (fixed in d04836e: a second SIGINT within 1.5 s is the same press). Resume made no repeat calls for sheets already done; the 15 cancelled sheets were redone.
- Gate before R2 (Bhargavi): cost <= $0.0015/sheet: met ($0.00139); accuracy on the 14 within ~3 points of 96.9%: met (95.5%; 95.0% on the same 14 from dev PDFs); inspection (r1b_dc.md, r1b_ac.md): Bhargavi + planning chat. Projected full run: 3,433 x $0.00139 ~ $4.77; ledger after these runs ~$0.86, so ~$7.14 left.

## Decision Nov 29 (Bhargavi): before R2
Inspection verdict on the agent-v4.1 re-trial: cost and accuracy gates pass; the flag gate needs code-only filters (a new $0 unit after R2, not blocking R2). For R2: sanity stop **$0.0020/sheet** (was $0.0015), `EST_USD_PER_SHEET` **0.0014** (was 0.00100), **R2 limit $5.50** (was $4.00; projected ≈ $4.77 at $0.00139/sheet). Phase 2 spec §5/§7, 06 Phase 2, TRD §5, 02/03 estimate text updated.

## R2 full run and R3 sealed eval, Nov 29 (runs by Bhargavi; agent-v4.1)
- **R2 `full-42060e7`** (tag `full-run` = 42060e7): 3,433/3,433 done, 0 errors (one sheet retried once and passed), **$4.4158 = $0.00129/sheet** (limit $5.50), cached input 55%; 7,130 ledger lines = 7,130 api_calls rows, 0 billed hangs; events.jsonl status running -> done; motor type AC 3,280 / DC 153; 175 page images; 1,793 queued flags before the flag filters. Ledger total **$5.2725** (left $2.7275).
- **R3 sealed eval** (scored once, eval/sealed_results.md, eval/sealed.lock; key file committed after the lock, SHA-256 cbf3bc00… = SEALS.md): **200 sealed motors, strict 96.1% (2,707/2,817)**, +enclosure mapping 96.3%; 1 missing, 36 wrong, +41 doc≠DB, +32 extra-but-printed; 0 error sheets. AC 96.2% (186 sheets), DC 90.9% (14 sheets, 55 fields). Weakest fields: enclosure 83.5%, rated speed 90.8%, full-load current 91.8%. Dev set (26, 3 runs): 96.9%; difference -0.8 points (within the 3-point note).
- **Tag correction (Bhargavi, Nov 29):** `sealed-eval` was created and pushed on 42060e7 (the R2 run commit) by mistake: Claude Code's command chain tagged after the first commit attempt failed (gitleaks flagged a seal hash in eval/sealed.lock). Pushed tags are not rewritten; the sealed results commit 1ed085f carries the tag **`sealed-eval-results`**.

## Flag filters, Nov 29 (Bhargavi; code only, $0)
- After R2's inspection: Ember contradictions that are only formatting, rounding or a partial rating, DC poles printed 0/00, kW ratings whose power balance passes in kW, and DC sheets whose DC-branch check passes become **info** flags with their own cause (`not_applicable`, `formatting`, `rounding`, `partial`, `unit_kw`, `wrong_branch`); nothing is removed, Ember's answer is unchanged, and the detail names the filter and Ember's original type/cause. Thresholds unchanged (no tuning after results): power balance 0.88-1.12, current-falls-as-voltage-rises fails stay queued, printed_zero flags stay queued except a DC motor's poles printed 0/00 (blanked, `not_applicable`). **Rounding rule (Bhargavi):** equal at the less precise print's precision (half-up) AND (a) that print has at least one decimal, or (b) the values differ by <= 0.5%: 0.75 vs 0.8, 1.15 vs 1.2 -> info (a); 91.7 vs 92 -> info (b); SF 1.15 vs 1, SF 1 vs 1.25, current 2.300 vs 2 stay queued (91.70 vs 91.7 is caught first as `formatting`). `formatting` keeps the decimal point and separators between digits (0.5 vs 5, 1/2 vs 12, 208-230/460 vs 208/230/460 stay queued); operating points after '@' are compared, never dropped (5.6 A @ 230 V vs 5.6 A @ 460 V stays queued); rounding and partial apply to rating fields only (not frame, enclosure, codes); `unit_kw` only when the original power balance FAILs and passes in kW; `wrong_branch` only when Ember's detail names an AC-only check that fails on the AC branch and the DC branch passes (a shared check or current-falls never counts). Re-derive updates Ember flags in place (same ids, none removed, resolved ones untouched). Tested: all 9 expected dev flags stay queued in all three saved dev runs; the migration leaves every non-flag table identical (row counts + checksum) and the flag count unchanged.
- **Measured on a copy of the store** (re-derive of full-42060e7, $0): queued 1,852 (after R4's register compare) -> **1,777** (75 moved to info): partial 20, not_applicable 11, formatting 8, rounding 7, unit_kw 29, wrong_branch 0. By type: contradiction open 1,562 -> 1,516, check_fail open 228 -> 199, register_mismatch open 62 unchanged. 0 flags info -> open; every Ember flag id kept.
- **CD1803R (DC):** the check was right: Ember passed motor_type DC and the DC branch failed at ratio 1.121 (3 HP = 2,237 W vs 180 V x 14.1 A x 0.786 = 1,995 W). Ember's flag text said "AC formula", which was wrong. So filter 6 (`wrong_branch`) matched 0 sheets in R2 and is kept as a guard. **Screens must show the recorded check result (tool_calls.result) beside Ember's text** (Phase 3).
- **Exports check (Bhargavi, Nov 29):** after the re-derive, `backlog export full-42060e7`: report.md and register.xlsx open fine; maximo.csv is correct for Maximo but US Excel turns 125 ALNVALUE cells into dates (POLES "2/4" -> 4-Feb, FLA "12/6", ranges "10-15"). maximo.csv stays as it is; a new **maximo.xlsx** has the same rows with every ALNVALUE a text cell (NUMVALUE a number), tested; the demo opens the xlsx.

## Decisions Nov 29, 11:50 ET (Bhargavi): Phase 3 review
Claude Code's Phase 3 spec review applied as recommended (PHASE-3-screens.md §9), plus: trail chips per queued flag, info flags grouped by type. Mockup elements not backed by data are dropped. Schedule option A: Phase 3 into Monday midday, Phase 4 shifts half a day, no cuts. Pump data hunt not yet run (planning session); pump build before Dec 2 looks unlikely on this schedule; go/no-go stays Bhargavi's after the hunt.

## Phase 3 plan, Nov 29 (approved by Bhargavi)
`docs/phases/PHASE-3-plan.md` rev 1 approved as written: decisions D1–D19 (plan §1, from Claude Code's spec review), 12 units U0–U11 (backend U0–U5 Sunday evening, web + replay U6–U11 through Monday midday), each with an independent review and a report; a unit running 50% over its estimate stops for Bhargavi. 06 §1: Phase 3 Sun → Mon Nov 30 midday, Phase 4 Mon PM.

## Decisions Nov 30, 19:35 ET (Bhargavi): end of Phase 3 build
- **Pattern action and revisions are in scope** (Phase 4 units U3, U4). Context: open queue on R2 ≈ 1,777 flags, mostly 6 patterns; the 14 dev motors in the corpus have two real revisions (Common Crawl vs hand-saved).
- **Pumps:** data hunt only if the Wednesday buffer is free; no pump build planned.
- Replay keeps Ember's search-result lines visible (short excerpts; public traces still hash the full packet text).
- Correction (planning session): an earlier "1,310 queued / 2,666 / 30" came from a query counting sheets, not flags; nothing was lost.
- Schedule: Phase 3 build finished Mon 19:30 (≈ 7 h behind its plan). Phase 4 runs Mon evening → Tue afternoon, Phase 5 Tue afternoon/evening, Ship Wed by 3 PM ET.
- 19:36 (Bhargavi): F12 goes in as Phase 4 U9 (Ember explains each register mismatch; 62 on R2, ≈ $0.10–0.15). It was a P1 in the PRD but in no phase spec; found in the Phase 4 spec review. Reason: mismatch cards are the ones a maintenance planner acts on, and two values with no reason don't tell them which one to trust.
- Phase 4 spec review fixes (flag-sample seed per TRD, Evidence completeness, WEG sheet in replay, 05 updates, revisions at $0): see PHASE-4 spec §6.
- 19:45 (Bhargavi): Muse Code not used; time; the baseline parser is built with Claude Code and disclosed in the README (PRD §9, §15, 06 §1.2).
- Phase 4 spec review decisions (Bhargavi): see PHASE-4 spec §7. Cross-vendor keys + SEALS.md are committed and pushed before the cross-vendor run (CLAUDE.md §2.4/§2.5 amended); the replay is committed and multi-run; Evidence's cost is the ledger, the Usage screenshot stays in Phase 6 with the PRD G6 claim; flag precision per flag over all queued flags; page renders ≤ 75 listed sheets; revisions use a fresh agent-v4.1 run of the 14 hand-saved dev PDFs (≈ $0.02).
- Full-history secret scan before making the repo public (Claude Code + an independent read-only agent, gitleaks over all 91 commits, all branches and tags, with and without the narrow allowlist, plus a manual pattern search): no leaks; no PDF, .env, store or ledger ever committed. Commit author email becomes public with the repo.
- Nov 30 (Bhargavi): history scan approved. `eval/eval_keys_200.json` stays public; `eval/NOTICE.md` + README "Third-party data" + the replay footer and every page-render view carry ABB/Baldor's copyright notice in full (baldor.com terms §2) and the non-commercial-evaluation statement. Replay: no gzip, every file < 10 MB, total < 150 MB. WEG demo card picked before the cross-vendor run (seed 20261130, WEG sheets with a vendor URL).
- Vendor terms read Nov 30 (Claude Code): Baldor §2 permits use/copy/distribution of its documentation with the notice in full, not for commercial purposes, "restricted to use for information purposes within an organization"; AutomationDirect's Terms of Use (v1.2, Mar 27 2024): "you will not reproduce or redistribute AutomationDirect.com's intellectual property in any way ... except as expressly authorized by us", and its Legal Notices: "No part of our publications may be copied, reproduced, or transmitted in any way without the prior, written consent"; WEG and TECO terms not read yet (site blocked automated reads). Raised with Bhargavi before any cross-vendor render ships.
- Nov 30 (Phase 4 U1): public replay live at https://bhargavi2212.github.io/muse/ (repo public; Pages via GitHub Actions after a green ci). Independent check, all 5 pass: gzip Content-Encoding on events.jsonl (3.3 MB → 0.30 MB) and queue.json (1.18 → 0.12 MB); opens on the Live run at 20× (13 → 577 sheets in 10 s); CCPX18346T Page A p2 XPFC / Page B p6, p8 TEFC with highlight boxes and the ABB notice beside the render and in the footer; resolve disabled, A changes nothing; phone 390 px without horizontal scroll; no console errors, no 404s.
- Nov 30 (Bhargavi, U2): cross-vendor list by the written rule = 166 sheets (AD cut-sheet motors 68: Leeson 24, LS Electric servo 15, IronHorse 14, Marathon 12, Toshiba 3; WEG Electric cut sheets 2; WEG data sheets 27; TECO submittals 50; IronHorse data sheets 19, a 4th layout). All run; keyed = all WEG + 8 TECO (seed 20261130) + 3 per AD brand. Accuracy only on keyed sheets, per layout; LS its own row; unkeyed sheets in a separate table. No cross-vendor renders (AutomationDirect terms; WEG sheets print "Reprinting is not allowed without written authorization of WEG S/A"); cards show values, pages and the vendor URL. Run estimate ≈ $0.25–0.55; ask line $0.60.
- Nov 30 (Bhargavi, U2 TECO): the frozen intake reads **43/52 TECO** submittals; all 9 failures are XP (explosion-proof) submittals (pypdf TypeError in the intake): they are run as error sheets and **never keyed**; the 8 keyed TECO are drawn from the 43 readable (seed 20261130, own draw). Reported both ways: agent accuracy on readable TECO, and "frozen intake reads 43/52 TECO; all failures are XP submittals" under honest limits and on Evidence. No intake change now; a pypdf-exception-only fallback (dev/R2 packets proved byte-identical by hash) stays an option for the Wed buffer, Bhargavi's call. TECO qualification reads up to 8 pages and accepts a data page headed "NAMEPLATE INFORMATION" or "TYPICAL PERFORMANCE" (+4 sheets); PERF_PG3002 / PERF_PG5006 dropped as duplicates of their submittals' page 2; Toshiba "typical motor performance data" (5 sheets): found, not a motor datasheet layout, not run. Final list: 168 sheets, 50 keyed (27 WEG, 8 TECO, 15 AD); TECO picks SUB_DJPP1_54, SUB_GH0_34C, SUB_GH0_36C, SUB_GP0014G, SUB_NP0054, SUB_NP0104, SUB_S0_34, SUB_XP1004.
- Nov 30, ~21:30 (Bhargavi, option (a); **its agreement figures and 'settled by Bhargavi / spot-checked by her' are superseded by the Dec 1 line below**): the 50 cross-vendor keys were written in the planning chat by two independent keyers, Claude agents (not Ember; fresh context, PDFs only, no Ember output, blind to each other). Agreement 736/750 fields (98.1%; WEG 404/405, TECO 119/120, AD 213/225); all 14 disagreements formatting only (12x 'Design B' vs 'B', 'SINGLE PHASE' vs '1', '1.15 ; 1.15' vs '1.15'), settled by Bhargavi against the PDF; 5 agreed sheets spot-checked by her (seed 20261201). keys_a/, keys_b/, disagreements.md and the final keys/ are committed with the seal. Write-up/Evidence wording: "Keys written independently by two Claude agents (not Ember), every disagreement settled by Bhargavi against the PDF, 5 agreed sheets hand-checked; agreement 98.1%." Claude Code raised CLAUDE.md §2.1 (no other LLM in tests/tooling) before this choice; Bhargavi chose to disclose. Scoring rules fixed before the run (SEALS.md): fractions <= 1 in percent fields x100; not_printed scored (any value wrong); phase words = digit; 'Design B' = 'B'.

## Phase 4 results, Nov 30 - Dec 1 (U4, U9)
- **F12 frozen as explain-v1** (Phase 4 U9, commit 484c5da): `backlog/explain_prompt.py` (not the frozen prompt.py), SHA-256 of instructions + schema `17caf3036f479652c2ec1b119ef244fb7dd47375759cb1a86551e59618f4230a` (tag `explain-v1:17caf3036f47`; exact text in TRD §2.7). Run by Bhargavi Nov 30: `full-42060e7` 62 open mismatches explained, 0 failed, $0.0305 (ledger), reasons register_entry_error 33, different_rating_printed 22, sheet_revision 3, unit_or_format 2, unclear 2; cited page prints the sheet value on 60/62. `folder-0366aa5-revisions-14`: 5 explained, $0.0021. The 54 info register flags (register_partial 36, enclosure_naming 18) get no call.
- **F12 reasons checked** (Bhargavi's rule: no reason count on Evidence, README or video without it): an independent Claude agent (not Ember; fresh context, $0) checked 10 of the 33 register_entry_error (seed 20261201) and all 3 sheet_revision flags against the PDFs: **reason correct in 11/13** (9/10 register_entry_error, 2/3 sheet_revision, one weakly); wrong: 9022 CDX1850 (TEFC is printed in a drawing title), 9071 EFM31112 (the nameplate prints the register's 2.42/1.21 A). eval/f12_check.md. Quoted only as "reason correct in 11/13 checked; the other 49 unchecked".
- **Revisions measured** (Phase 4 U4, $0 compare after a $0.0184 re-run of the 14 hand-saved dev PDFs): all 14 PDFs differ from the full run's Common Crawl copies (SHA-256); 2 are new document revisions by page count (CTM1763T 11 → 10 pages, ECS101M0H1DC4 6 → 8); **no printed rating changed**; every other value difference is formatting. The one before → after card (ECS101M0H1DC4 efficiency 88.2 → 89.5) is not a revision: on the re-run Ember drafted 88.2, opened the page-4 nameplate image and changed it to 89.5; the new PDF's text prints 88.2 on pages 2 and 5 and the dev register says 88.2; its F12 explanation says so (unclear, unverified). Bhargavi, option (a): demo and write-up use the honest caption: "14 sheets re-checked against last run's approved values; 2 are new document revisions, no rating changed; the one card is Ember reading the nameplate image differently, and its own explanation flags that it can't be verified."
- The "ECS101M0H1DC4 SF 1.15 vs 1.5" revision example in the Phase 4 spec came from a planning-chat summary and was never verified; no rating changed in the 14 pairs.

- Dec 1, 06:50 ET (Bhargavi, cross-vendor key provenance, replaces the Nov 30 ~21:30 figures): Claude Code recomputed keys_a vs keys_b: exact strings 659/750 (87.9%), units ignored 729/750 (97.2%), the run's scoring rules 750/750. The earlier 736/750 with 14 disagreements came from an inconsistent comparison (Bhargavi agreed); its file is archived in eval/xvendor/archive/. disagreements.md now lists all 21 units-ignored differences (12 NEMA 'Design X' vs 'X', 8 TECO phase words vs digit, WEG 00218 service factor) with A, B and the final value, plus the 6 WEG 00218ET3EBM56CFL-S fields both keyers agreed on that keying rule (2) cut to the 60 Hz column. Every difference was settled by the keying rules, not by hand. The 5-sheet check (seed 20261201) was done by a third Claude agent: 75 fields, 0 errors (audit.json). Keying rules in SEALS.md: (1) 60 Hz only; (2) 00218ET3EBM56CFL-S 60 Hz column only, SF not_printed; (3) LS servo power as printed watts; (4) NEMA design = letter only, phase as printed. Wording everywhere: "Keys written independently by two Claude agents (not Ember); every difference between them was formatting (750/750 fields equal under the scoring rules; 729/750 with units ignored, 21 notation differences settled by rule); 5 agreed sheets audited by a third agent, 0 errors." (Bhargavi approved 728/750 and 22; Claude Code's re-run with the unit list written in disagreements.md gives 729/750 and 21, and the files carry that.)
- Dec 1 (U6 cross-vendor run): keys sealed by Bhargavi (`backlog xvendor-seal`, 50 keys, SHA-256 10ee3bc6…) and committed with their provenance in 6971416 at 07:06:13 ET and pushed in the same step (gitleaks first blocked the commit on catalog numbers in audit.json; narrow allowlist e06d852). Run `xvendor-6971416` started 12:06:59 UTC (07:06:59 ET), after the push: 168 sheets, 159 done, 9 errors = the 9 TECO XP submittals the frozen intake can't read (none keyed), $0.2175 ($0.00137/sheet), 51% cached. Scored once by `backlog eval-xvendor` (eval/xvendor_results.md, eval/xvendor.lock).
- Dec 1, 08:20 ET (U6 + U5 cross-vendor, measured): `eval-xvendor` on xvendor-6971416, scored once (86fe196, eval/xvendor.lock): **739/750 fields (98.5%)**; printed fields 653/663 (98.5%), not-printed fields 86/87. Per layout (all fields): AD cut sheets other than LS 179/180, LS servo 43/45 (printed 16/18), WEG 398/405, TECO 119/120. 7 of the 11 misses are WEG 00218ET3EBM56CFL-S, where Ember read every voltage column and keying rule (2) keeps the 60 Hz column. `baseline-xvendor` (the Baldor template parser, unchanged since d635295, same sealed keys and rules): **printed fields 64/663 (9.7%)** vs the agent's 653/663; all fields 151/750 vs 739/750 (the parser scores blanks on not-printed fields). Results eval/baseline_xvendor_results.md + eval/baseline/xvendor/, committed in 724bb8f together with that commit's gitleaks allowlist change (the result files were still staged from the commit gitleaks blocked; pushed, not rewritten).
- Dec 1, ~08:45 ET (Bhargavi, cross-vendor wording + contradiction check): the cross-vendor number is worded "on 50 sheets keyed by two independent agents", with no comparison against the Baldor sealed 96.1%. The keyers noted 4 contradictions on the 50 keyed sheets (00136ET3EW56CFL-S, SUB_DJPP1_54, SUB_XP1004, SUB_GH0_34C): **Ember flagged 0/4**. In all 4, the second value is only in a page image Ember didn't open (TECO page 1 has no text layer; the WEG value is on the nameplate image), so no flag was raised and none was filtered (eval/xvendor_contradictions.md). Evidence and the write-up make no claim that Ember finds contradictions on other vendors' sheets. Also found: 15 of the run's 24 queued check_fail flags are power-balance fails on 1/3 or 1/2 HP motors, because the frozen physics check reads "1/3" as 1 HP (13 of these flags say so in Ember's own detail). Not fixed (frozen with agent-v4.1); listed in honest limits. Written to a separate file because eval/xvendor_results.md is fixed by the SHA-256 in eval/xvendor.lock.
- Dec 1, ~09:10 ET (correction to the ~08:45 line, after the independent review): the fractional-HP check_fail flags are **14** of 24, not 15. 12 flags blame the fraction parsing, SUB_S0_34 blames both causes, and SUB_S0_54 blames the three-phase formula. The 15th counted earlier, 00236ES1B56C-S, is a single-phase 2 HP sheet whose flag blames the three-phase formula. The checker reads the numbers in `_groups`, not `_first`. eval/xvendor_contradictions.md is corrected.
- Dec 1 (flag precision, full-42060e7, measured, $0): 30 flags drawn at seed 20261128 (eval/flag_sample_draw.json), marked independently by two Claude agents against the PDFs (not Ember), 6 disagreements settled by Bhargavi: **23 of 30 real (77%; Wilson 95% 59% to 88%)**, 11 of 30 worth a planner's review (37%; 22% to 54%). Bhargavi's own check of rows 5, 6, 7, 8, 29 (seed 20261201): agreed with the final marks on 5/5. Source: eval/flag_precision.md.
- Dec 1, ~19:45 ET (Bhargavi): time of the flag-precision human check recorded on the line above. Evidence keeps linking eval/SEALS.md for the sealed key file's SHA-256; the §2.5 guard is unchanged. Page citations: no card in the demo path (CCPX18346T Page A/B, the ECS100T2H5EF4 and ECS101M0H1DC4 timelines, the WEG card 00218ET3E56CFL-S, the CEBM3710T Maximo preview) shows a value missing from the text of its cited page (Claude Code, $0 text-layer check), so the page-citation method is fixed after the rest of U8.
- Dec 1, evening (page citations, measured, $0; Bhargavi's wording decisions): `backlog page-citations` method fixed (a code like AEM3783-4 matched whole; the header strip counts for tokens of 2+ characters; one cited part of a two-speed rating is enough; values on pages Ember viewed as images and rotated pages counted apart). Results in eval/page_citations.md: dev 374 of 389 cited values visible on the cited page (96%); flag sample 50 of 58 (86%); of the flag sample's 7 values printed on the next or previous page, 7 are in the cited page's text layer outside its visible area (dev: 0 of 5, cause not explained); 104 of the dev set's and 10 of the sample's visible values are one character. The earlier 87% / 45 of 58 came from the unfixed method and are superseded. Bhargavi: the limit line reads "sometimes points to the page next to where a value is printed (Baldor PDFs hide text from neighbouring pages)"; Evidence sentence 3 reads "Two independent AI checkers (Claude agents) compared 30 of its warnings with the PDFs: …".
