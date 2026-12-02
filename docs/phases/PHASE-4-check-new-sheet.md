# U11: "Check a new datasheet" (upload → compare with your records → keep or take)

Why: a planner's real moment is "a new PDF arrived; what changed versus what we have?". Today this exists as parts (folder run, `register-load run`, before → after card, F12 reason) but needs a typed path and a CLI step, so it can't be shown. Decided by Bhargavi, Dec 1 20:48. Builds after U10 (plain language) and uses its wording.

## Flow (live app only; disabled in replay with "Recording: buttons are off")
1. Button **"Check a new datasheet"** on the Review queue header (and on Start). Opens a panel: drop a PDF or choose a file (one PDF, ≤ 20 MB, PDF only; checked before anything is sent).
2. Panel shows: file name, pages, **"Your records: [source name, date]"** (the register currently loaded: the Baldor database copy, or an approved run via `register-load run`), and the estimate ("about $0.002"). Button **"Check it"**. Budget and the $8 stop apply as for any run.
3. It runs as a normal 1-sheet run (same agent, same prompt agent-v4.1, same store, ledger, events), then the register compare (TRD §2.5) on that sheet, then F12 explain-v1 for each "disagrees with your records" field.
4. Result screen, plain words (U10 rules):
   - Header: "**[CATALOG] · [15] ratings read · [14] same as your records · [1] different**".
   - One card per difference: "**Your records: [96] · This sheet: [90] (page [2])**", then "**Why they differ (Ember): [explanation]**" with "**Ember's reason is unchecked**" if F12 marked it unverified, then the page image (Baldor sheets) or the "shown as text" line (other brands).
   - Buttons: "**Keep mine ([96])**" · "**Take the new value ([90])**" · "**Type the right value**".
   - Sheet-internal disagreements and failed checks for this sheet show below, as usual cards.
   - Unchanged fields: a collapsed list "14 ratings match your records".
5. "Take the new value" writes a register row, source `approved:<date>` with the run id, sheet and page; "Keep mine" writes nothing to the register. Both write one audit row each (05: actions accept / other / edit as today). The export then contains the change with its audit trail.

## Files (Claude Code to confirm in its plan)
`api/routes_*` (POST /sheets/check: upload, validate, start 1-sheet run; GET result), `runner` (single-file run into DATA_DIR/uploads/<sha>.pdf), `register.py` (compare one sheet; write `approved:` rows), web: CheckSheetPanel + result screen, reusing FlagCard. Docs: 02 §4.3, 03 (new flow), 04 §3 + §2.5, 05 (register source `approved:<date>`). Layers per 07.

## Tests
Non-PDF / >20 MB refused with nothing sent; estimate shown before any call; budget stop respected; only differences become cards; Keep mine leaves the register unchanged; Take new writes one register row + one audit row; replay disables the button; fake_ember end to end.

## Demo (real data, nothing fabricated)
Load the Baldor database copy as "your records", then check **VEL11307A** (records say power factor 96, the sheet prints 90; F12 already explained it). Paid, by Bhargavi, ≈ $0.003. Caption: "your records vs this datasheet". Never edit a vendor PDF to create a change.

## Done when
The flow works live end to end in ≤ 4 clicks from the queue; the demo case shows exactly one difference card with Ember's reason; register + audit + export reflect the choice; CI green; pushed.
