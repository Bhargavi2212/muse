# Datasheet Backlog: UI/UX v2.1

Doc 2 of 7 · aligned with 01-PRD v3.1 (features F1–F15, flags §7, demo §11), 03-APP-FLOW v2, 04-TRD v2 · Nov 28, 2026. Visual mockups of these screens (approved Nov 28) are in `docs/mockups/`; they win over this text where they differ in layout only.
Rule from the hackathon's banned list: **a dashboard can't be the main feature.** The product is the checked register, the review queue and the import file. Screens exist to (a) start and watch the agents work, (b) let a person resolve real contradictions with the pages beside them, (c) hand over the files. Every screen maps to a demo scene.

---

## 1. Design principles
1. **The record, not the chart.** The main object on screen is always a datasheet value with its state and its page.
2. **Show the agent working.** Ember's tool calls (check, search, look at page) are visible per sheet, live and afterwards. This is the product's core, and the 25% "Use of Meta AI tooling" score: never hide it behind a spinner.
3. **Show the evidence.** Every value links to its page. A queued flag is never shown without the page(s) beside it; a contradiction shows **both** pages.
4. **States:** `accepted` ✓ · `flagged` ⚠ (in the queue) · `blank` — (not in the document). Marks on accepted values: `from image` 🖼 and `judgement` ⚖ (logged with Ember's reason, not queued).
5. **Only real problems reach the queue:** flag types `contradiction`, `register_mismatch`, `check_fail`. `judgement`, `image_read` and `expected_variation` are visible on the sheet, never queued (PRD §7).
6. **Money is visible.** $ spent, $/sheet, cached share, budget left, the $8 stop line.
7. **Plain engineering language.** "Nameplate says XPFC (explosion-proof); performance page and vendor database say TEFC" beats "mismatch: enclosure".
8. **Dense and keyboard-first**, like CMMS and spreadsheets: tables, shortcuts, monospace numbers, units always shown.

## 2. Users
| User | Job on screen |
|---|---|
| Priya, reliability engineer | Start a run, clear the queue, export the import file |
| Judge / visitor (no API key) | Watch the replay of the real run, open the demo sheets, check the evidence |

## 3. Screen map
```
[1 Start run] → [2 Live run] → [3 Review queue] ⇄ [4 Sheet detail] → [5 Export]
                                       ↑
                          [6 Evidence]  (sealed eval, baseline, flag precision, cost) — for judges
Replay mode: the same screens, driven by the recorded real run, no API calls ($0).
```

## 4. Screens

### 4.1 Start run
- **Source:** a folder of PDFs, or a prepared corpus: "Baldor motors (3,433: AC + DC)", "Dev set (26)", "Other vendors (3 layouts)" once keyed. (The sealed eval is scored from the full run, not started here.)
- **Existing register (optional):** CSV of current values to compare against (demo default: the vendor-database extract for the 26 dev motors; the 200 sealed motors are added only after the sealed eval is locked). Shows how many sheets in the run have a register row.
- **Before Start:** sheets found, AC / DC-or-unclear / duplicates, with/without text layer, register rows matched, **estimated cost** (sheets × $0.0014 × 1.10 margin; agent-v4.1 corpus re-trial measured $0.00139), budget left before $8. Start is disabled if the estimate exceeds the budget left.
- **Settings (collapsed):** concurrency (default 32), effort (minimal), trial size (default 20; Phase 2 uses 100).

### 4.2 Live run (demo scene 2)
A top strip + a live feed. Not a dashboard grid.
- **Top strip (one line):** sheets done / total · sheets/s · **$ spent · $/sheet · cached %** · queued flags by type · budget bar with the $8 line.
- **Live feed:** newest sheets scroll in. Each row: catalog no. · HP · volts · amps · rpm · eff · encl … then the **agent trail**: small chips in call order, e.g. `✓ check: all pass` or `🖼 page 4 → ✓ check: 1 REVIEW → ⚖ kept 1800`. Cells colored by state; queued flags show a type chip.
- Clicking a row opens 4.4 Sheet detail (its own page, /sheet/:id).
- **When the run finishes**, the top strip becomes the run summary (sheets, $ total, $/sheet, cached %, flags by type, errors) with links to Review queue, Export and Evidence.
- States: API slow → banner "Ember is slow right now; still running"; timeout → retry, never lost; near the budget → amber bar, the $8 stop is final (status "Budget stop reached", no resume). Pause / resume by the user; a crashed run continues with `backlog run --resume`. Rows can show "retrying"; an Errors filter lists failed sheets.

### 4.3 Review queue (demo scenes 3, 6)
- **Left:** the open cards in the display order below, under one plain heading per group, with counts; field filter chips; the **pattern lines** (one per warning type and `cause` when it repeats, 04-TRD §2.3, e.g. "Performance-page header disagrees · on N sheets") together at the top under "Accept many at once". (Until Dec 1 the list was grouped by type, then cause.)
- **Display order** (Bhargavi, Dec 1; display order only: no flag, count or claim changes): "All" lists the cards in groups, most important first: (1) enclosure where one side is explosion-proof ("XP…", "X/P", "explosion proof") and the other not: hazardous area; then other enclosure differences, including a generic "OPEN" against a closed type (TEFC, TENV; against XPFC it is group 1); a register mismatch on enclosure follows these two enclosure groups, not group 4; (2) insulation class; (3) service factor; (4) disagrees with your records (register mismatch, with Ember's reason); (5) frame, poles, speed, voltage, power, current and the other fields that decide the replacement part; (6) efficiency and power factor; (7) numbers don't add up (check failures); (8) last: printed "0" placeholders and generic "OPEN" headers against an open type (ODP, OPSB, ODTF…). Rules apply in that order (8 first: a placeholder is last whatever its field). Within a group the queue's own order (type, then cause). The pattern lines (one per type and cause) sit together at the top of the list under "Accept many at once". The queue still opens on CCPX18346T. Rules: web/src/lib/queueOrder.ts; also stated in the queue's technical details.
- **Right, split:** page view | flag card.
  - **Page view:** a PNG render of the page (no in-browser PDF viewer), with the value's line highlighted where the text position is known. For a contradiction: tabs **Page A / Page B** = `chosen_page` / `other_page` (e.g. spec page 2 "XPFC" / performance page 6 "TEFC"). For a register_mismatch: the sheet page + the register value and its source. In replay, sheets without renders show the source text line and a link to the vendor PDF.
  - **Flag card:** field · the conflicting values with their sources · Ember's explanation in plain words · the value Ember chose for the register and why.
  - **Register card, F12** (Phase 4 U9): under the two values, "Why they differ: <Ember's ≤ 2 sentences> (page N)" and "Ember, likely <reason>"; "(unverified)" in place of the page when the cited page doesn't print the sheet's value. Nothing until `explain-mismatches` has run; in replay the stored text, no calls.
  - Actions: **Accept Ember's value** (A) · **Use the other value** (O) · **Edit** (E) · **Not in document** (N). **Skip** (→) only moves to the next flag; it changes nothing and isn't logged.
- **Pattern action** (Phase 4): each pattern line offers "Apply Ember's choice to all N" → a confirm dialog with the count and 3 example cards → every open card of that pattern is accepted (cards already resolved are left alone); the line then shows "applied to N · Undo", and Undo puts every one of them back (once another card on one of those fields is reviewed, the line says so and offers no Undo). Disabled in replay.
- Every action is logged (when, before/after) and goes into the export's audit trail; a pattern action is one row per flag with a shared bulk id, its Undo one `undo` row per flag.

- **Check a new datasheet** (Phase 4 U11; 03 §4.1): a button on the queue header and on Start (off in the recording, "Recording: buttons are off"); the result screen `/check/<run id>` reads "VEL11307A · 15 ratings read · 14 same as your records · 1 different", then per difference "Your records: 96 · This sheet: 90 (page 2)", "Why they differ (Ember): …" ("Ember's reason is unchecked" when F12 marked it unverified), the page, and **Keep mine (96)** · **Take the new value (90)** · **Type the right value**.

### 4.4 Sheet detail (demo scenes 4, 5)
- Header: catalog no., description line, vendor, file, pages, text layer yes/no.
- **Fields table:** value as printed · normalized value + unit · state + marks (🖼 ⚖) · page · Ember's note.
- **Agent timeline:** turn by turn. Each tool call with its input and result, e.g. "turn 0: get_page_image(4) → page attached", "turn 1: run_physics_check → rated_speed REVIEW: 1800 = synchronous speed". Then the final flags with types. This is where a judge sees Ember decide.
- Cost line: input / cached / output / reasoning tokens, $, seconds. Link to the raw trace JSON.

### 4.5 Export (demo scene 6)
- **Register (CSV, XLSX)** · **Maximo spec import (XLSX, CSV)** (the XLSX keeps ALNVALUE as text so Excel never turns "2/4" into a date; Bhargavi, Nov 29) · **Review queue CSV** · **Run report + token trace (JSON / MD)**.
- Preview of the Maximo CSV's first rows (ASSETNUM, CLASSSTRUCTUREID, ASSETATTRID, ALNVALUE, NUMVALUE, MEASUREUNITID).
- Option: accepted values only, or include queued values marked "unverified".

### 4.6 Evidence (for judges; demo scene 7)
- Sealed eval: strict accuracy, coverage, per-field table; SHA-256 of the key file + link to the first commit that contains it.
- Flags found in the full run, by type; flag precision on the 30-flag hand-checked sample, each with page links.
- Baseline (template parser) vs agent on the same sets, and **side by side per field on CCPX18346T and the chosen WEG sheet** (from `eval/baseline/<code>.json`, demo scene 6). Heading line, as measured: "A regex can copy Baldor's own layout (95.8% vs 96.9% on dev); it can't check the sheet (0 contradictions, 0 image reads) or read another vendor's layout (cross-vendor, after U6)." The section shows accuracy for both readers per set (with the agent run's verified prompt label) and the "can't do by design" counts (contradictions, image reads, judgements: baseline 0); it never says the agent beats the baseline on Baldor accuracy (Bhargavi, Nov 30).
- Cross-vendor accuracy **per layout** (AutomationDirect template / WEG / TECO) with n.
- Physics check tests (false FAILs, planted-error catch rates, including the 0/23 we can't catch).
- Cost from the ledger: total, $/sheet, **per 1,000 sheets**, cached share, tokens by type. The Usage-page screenshot is added in Phase 6 with the claim PRD G6 allows.
- Ablations from Phase 0. Reached from the run summary (4.2, when the run finishes), not the home screen.

## 5. Replay mode (public link)
- The deployed site opens in replay: the recorded full run plays back at 1× or 20×, $0 spend. Label: "Replay of a real run on <date> · 3,433 sheets · $X.XX".
- Page renders are included only for the listed demo and evidence sheets (**≤ 75**: the 42 demo sheets, up to 30 flag-sample sheets, 1 WEG sheet, the revision demo pair; Bhargavi, Nov 30), only the pages the screens show, each with a link to the vendor's PDF. Never whole PDFs, never all pages of a sheet, never a sheet that isn't listed. **No cross-vendor renders** (AutomationDirect's terms and WEG's sheet notice forbid reproduction; Bhargavi, Nov 30): cross-vendor cards show values, page numbers and the vendor URL. Ember's short search-result lines stay visible.
- The replay can hold several runs (`runs/<run_id>/` + `index.json`); a run switch in the header; the full run is the default.
- Live mode needs an API key (Bhargavi's machine only).

## 6. Visual language
- Light, industrial neutral, one accent. Monospace numbers; units always shown.
- Colorblind-safe, always icon + label: accepted ✓ green · flagged ⚠ amber · blank — grey · from image 🖼 blue · judgement ⚖ violet.
- Table rows 28–32 px. No charts on the main screens; Evidence may use one bar chart.

## 7. Demo scene ↔ screen (PRD §11)
| Scene | Screen | Real sheet |
|---|---|---|
| 1 Problem | 4.3 card (register says TEFC) | CCPX18346T |
| 2 The run | 4.2 Live run (or replay at 20×) | all 3,433 |
| 3 Contradiction | 4.3 with Page A / Page B | CCPX18346T + pattern line |
| 4 Ember looks | 4.4 agent timeline | ECS100T2H5EF4 |
| 5 Ember decides | 4.4 timeline + ⚖ note | ECS100T2H5EF4 / ECS101M0H1DC4 |
| 6 What a regex can and can't do | 4.6 Evidence (baseline vs agent) + 4.3 Page A/B | CCPX18346T + one WEG sheet |
| 7 Review, export, CMMS | 4.3 → 4.5 → the real CMMS (computer use, 04-TRD §8) | two queue items, Maximo CSV, a clean sheet picked from the full run |
| 8 Numbers | 4.6 Evidence | sealed eval, cross-vendor per layout, full run |

## 8. Out of scope
Accounts, multi-user, schema editing in the UI, mobile, live write to a real CMMS.
