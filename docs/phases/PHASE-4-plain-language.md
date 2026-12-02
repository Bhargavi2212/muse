# Plain-language pass (Phase 4, U10): the words people see

Why: the public link is judged by people who may not know what a motor datasheet or an asset register is, with no Q&A. Today the first screens say "run full-42060e7 · prompt agent-v4.1 · strict accuracy · tok cached · run_physics_check(draft: 16 values)". A visitor must understand **what this is, what Ember found, and why it matters within 10 seconds on every screen**. Proof stays, but one click deeper.

Rules for Claude Code:
1. Implement the words below **exactly**. If a sentence doesn't fit the layout, ask; don't rewrite it.
2. Every number in the copy comes from `evidence.json` or the run data, never typed into a component. The values shown below in [brackets] are today's, for reading only.
3. Technical details (run IDs, prompt version, token counts, tool names, hashes, file names) move behind a **"Show technical details"** toggle on each screen, closed by default. Nothing is deleted.
4. Words to replace everywhere in visible text (code, tests and API stay as they are):

| Today | Shown to people |
|---|---|
| run full-42060e7 / xvendor-6971416 | "the full run (Nov 29)" / "the other-brands run (Dec 1)" (ID in technical details) |
| prompt agent-v4.1, effort minimal | technical details only |
| strict accuracy | "fields exactly right" |
| contradiction | "the sheet disagrees with itself" |
| register mismatch | "the sheet disagrees with your records" |
| check_fail / physics check FAIL | "the numbers don't add up" |
| flag | "warning" |
| queued / open | "needs a person" |
| tokens, cached, reasoning, turns | technical details only |
| run_physics_check / search_document / get_page_image | "checked the numbers" / "searched the sheet" / "looked at the page" |
| sealed / keys / SEALS.md | "answers hidden before the run" (hash and file in technical details) |
| Replay: read-only | "This is a recording of a real run. Buttons are off." |

## 1. First screen (Live run of the full run): add a 3-line intro above everything
> **Every plant keeps a list of its motors and their ratings, typed by hand from manufacturer PDFs. When that list is wrong, the wrong spare gets ordered or a motor that isn't explosion-proof goes into a hazardous area.**
> **Ember, Meta's model, read [3,433] Baldor motor datasheets for [$4.42], checked every number, and found [1,758] places that need a person.**
> **[See the most important one →]** (opens the CCPX18346T card) · **[How we know it's right →]** (Evidence)

Below it, a small image: the CCPX18346T page-2 render (already allowed; it's a demo sheet) with the caption "A real datasheet page. Ember reads 15 ratings like these from each one."

Stat tiles, renamed: SHEETS → "Datasheets read" · SPENT → "Cost so far" · PER SHEET → "Cost per sheet" · FROM CACHE → technical details · AVG TIME → "Time per sheet" · TOOL CALLS → technical details · IN QUEUE → "Need a person" · LOGGED, NOT QUEUED → technical details.
Agent trail column header → "What Ember did".

## 2. Review queue
- Title "Needs a person" stays. Under it: "**[1,758] places where a datasheet disagrees with itself, with your records, or where its numbers don't add up. Ember picked the likely right value for each; you confirm.**"
- Group header "SHEET CONTRADICTS ITSELF · 1,497" → "**The sheet disagrees with itself · [1,497]**".
- "Nameplate vs spec page: 451 of 3,433 sheets" → "**Nameplate and spec page disagree · on [451] sheets**".
- "Apply Ember's choice to all 691" → "**Accept Ember's choice for all [691] like this**".
- **The queue opens with CCPX18346T selected**, not an empty right pane.
- **Layout bug:** below ~1100 px wide the card drops under the list and the right pane is empty. Fix so the card is always visible (list collapses to a drawer on narrow screens).

## 3. The card (CCPX18346T is the model for every card)
Top line, big, one sentence (generated from the flag; template per type):
- disagrees with itself: "**Page [2] says [XPFC (explosion-proof)]. Pages [6 and 8] say [TEFC (not explosion-proof)].**"
- disagrees with your records: "**The sheet says [90]. Your records say [96].**"
- numbers don't add up: "**These ratings can't all be true: [1 HP needs about 746 W, but the volts × amps × efficiency here give 627 W].**"
Second line, why it matters, only where the field has one (fixed text per field):
- enclosure: "Explosion-proof matters if this motor goes into a hazardous area."
- service factor: "Service factor sets how hard the motor can be pushed and how its protection is set."
- insulation: "Insulation class sets the temperature the motor can safely run at."
- efficiency / power factor: "Efficiency affects energy cost and efficiency-rule compliance."
- speed / poles / frame / volts / amps / power: "This decides which replacement motor or spare part fits."
Then: **the page image, larger (at least 60% of the card width), with both values circled**; Page A / Page B tabs stay.
"EMBER'S EXPLANATION" → "**What Ember saw**". "Kept XPFC." → "**Ember's pick: XPFC.**"
Buttons: "Accept Ember's value · XPFC" → "**Keep XPFC**" · "Use the other value · TEFC" → "**Use TEFC instead**" · "Edit value" → "**Type the right value**" · "Not in document" → "**Not on this sheet**" · Skip stays.
Page-citation fix (U8 option a) wording: "**Ember pointed to page 2; the value is printed on page 3.**"
Copyright notice: **once**, small, at the bottom of the card (not twice, not above the buttons).

## 4. Sheet page ("What Ember did")
Replace the tool trail with plain steps; the raw calls go into technical details:
- "Read the [7]-page datasheet."
- "Checked the numbers: [10 of 10] checks passed." (or "[2] checks failed: [the numbers don't add up for power]")
- "Looked at page [4] as an image, because the text there was unclear." (only when it happened)
- "Result: [15] ratings read, [0] need a person."
Header line "$0.00094 · 5.9 s · 2 turns / in 9,456 tok ..." → "**Cost [$0.0009] · [6] seconds**" (rest in technical details).
Other-brand sheets, where no page image may be shown: "**WEG and AutomationDirect don't allow copying their documents, so this sheet is shown as text. [Open the original PDF →]**"

## 5. Evidence: four sentences first, all tables under "Show the full numbers"
> **How we know it's right**
> 1. **We hid the answers for 200 Baldor motors before running. Ember got [96] of every 100 ratings exactly right** ([2,707 of 2,817]).
> 2. **On [50] datasheets from other brands it was never tuned on (WEG, TECO, AutomationDirect), it got [98] of 100 right. A parser built for Baldor's layout got [10].** On Baldor's own layout that parser does almost as well as Ember ([95.5] vs [96.1]), which is why the point of Ember is checking, not copying.
> 3. **We checked [30] of its warnings against the PDFs: [23] were real problems on the sheet, and [11] were worth a planner's time.** Bhargavi checked 5 of them herself and agreed with all 5.
> 4. **The whole run cost [$4.42], about [$1.30] per 1,000 datasheets.**
> **What it can't do yet** (plain list): reads other brands well but flagged 0 of 4 disagreements our checkers found on them; sometimes points to the page next to where a value is printed (Baldor PDFs hide text from neighbouring pages); can't tell when two plausible values (efficiency vs power factor) are swapped; [9] TECO explosion-proof PDFs couldn't be opened.
Then the existing sections, each with a one-line plain title above its table.

## 6. Header
"Replay of a real run on 2026-11-29 · 3,433 sheets · $4.42" → "**Recording of a real run · Nov 29 · 3,433 datasheets · $4.42**". Budget bar → technical details. Run dropdown options: "**Baldor motors · 3,433 datasheets**" / "**Other brands (WEG, TECO, AutomationDirect) · 168 datasheets**".

## Done when
Someone who has never seen the project opens the link on a phone and, without help, can say what it does, what the CCPX18346T problem is, and one number from Evidence. Bhargavi tests this with one person before the video. Playwright: no visible "full-42060e7", "agent-v4.1", "tok" or tool names outside technical details on the 5 screens; the queue card is visible at 390, 1024 and 1440 px.
