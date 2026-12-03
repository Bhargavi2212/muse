# Datasheet Backlog

**One Muse Ember agent per motor datasheet: it reads the ratings, checks that they add up, and hands a planner only the values a person has to decide. 3,433 Baldor motor datasheets checked for $4.42.**

[**Video**](https://youtu.be/DvLBw7Fa3x0) · [**Live demo**](https://bhargavi2212.github.io/muse/) (a real run, played back in your browser; nothing there spends money) · [**Token trace**](https://github.com/Bhargavi2212/muse/releases/tag/submission) (every Ember call: tokens, cost, tool calls) · [**Meta's Usage page**](docs/usage-meta.png) (matches our ledger) · [**Evidence**](https://bhargavi2212.github.io/muse/#/evidence) (every number with its source)

<table>
<tr>
<td width="50%"><img src="docs/img/queue-card.png" alt="The CCPX18346T review card: page 2 says XPFC, pages 6 and 8 say TEFC, with both pages and the decision buttons"><br>Page image: Baldor datasheet, © ABB Motors and Mechanical Inc., used for non-commercial evaluation (see Third-party data).</td>
<td width="50%"><img src="docs/img/live-run.gif" alt="Watch the recorded run: the sheets table filling in as Ember works through the datasheets"></td>
</tr>
</table>

---

## The problem

Every plant keeps a register of its motors: power, voltage, current, speed, frame, enclosure, insulation class, service factor and the rest. Those values are typed by hand from manufacturer PDFs, usually when a new maintenance system goes live or a vendor hands over a package. Nobody checks them against the PDF again.

So the wrong values stay. The wrong spare gets ordered because the frame was copied from the wrong page. A protection relay is set from a service factor the nameplate doesn't print. A motor recorded as explosion-proof turns out not to be, or the other way round.

The PDFs themselves don't make this easy. A Baldor datasheet runs to several pages: a spec page, a nameplate, performance tables, drawings. They often disagree with each other.

**A real example from this run, CCPX18346T.** Page 2 and the nameplate say the motor is **XPFC: explosion-proof**. The performance pages 6 and 8 say **TEFC: not explosion-proof**. Baldor's own product database copied the TEFC value. If that record goes into a maintenance system, nobody looks at the PDF again until something goes wrong in a hazardous area.

## What Datasheet Backlog does

You point it at a folder of datasheets. It estimates the cost before spending anything. Then one Muse Ember agent works through each sheet:

1. **Reads** the 15 ratings a maintenance register needs, each with the page it came from.
2. **Checks that they add up.** It calls a physics check Ember can run on its own draft: does the speed fit the number of poles, does power ≈ √3 × volts × amps × power factor × efficiency, does current fall as voltage rises, are the values in range?
3. **Looks closer when something doesn't fit.** It searches the sheet for every place a value is printed, and when the text isn't enough (a nameplate drawn as a picture, say) it asks to see the page itself.
4. **Says when the sheet disagrees with itself or with your records**, and explains which value it kept and why.

Everything that agrees goes straight through. Everything that doesn't goes to **one review queue**, most important first: explosion-proof and insulation disagreements before rounding noise. A planner sees the plain sentence ("Page 2 says XPFC (explosion-proof). Pages 6 and 8 say TEFC."), both pages side by side with the values circled, and decides with one key. Every decision is logged with its before and after values, and the result exports as a **Maximo import file** plus a register with the page behind every value.

When a datasheet arrives later, **Check a new datasheet** does the same for one PDF in a few seconds: it reads it, compares it with your records and shows only what's different.

## How it uses Muse Ember

Ember is the only model in the product. Every call goes through one module (`backlog/ember.py`) that checks the budget before the call and writes a ledger line after it.

- **Responses API**, one agent per sheet, `muse-ember-1.0`, reasoning effort *minimal*, `store: false`.
- **Function calling.** Ember decides when to call three tools we wrote: `run_physics_check`, `search_document` and `get_page_image`. The code runs the tool and returns the result; Ember decides what to do with it.
- **PDF file input.** `get_page_image` returns the requested page as an `input_file`, so Ember reads nameplates and tables that the text layer doesn't carry.
- **Structured outputs.** A strict JSON schema: 15 fields, each `{value, page}`, plus typed notes (contradiction, failed check, judgement, image read) with their causes. The queue, the cards and the export are built from that schema, not from free text.
- **Prompt caching.** The instructions and tool definitions are the same for every sheet, so 54.5% of input tokens on the full run came from the cache. That helps keep a sheet at about a tenth of a cent ($0.00129).

```mermaid
flowchart LR
  A[Datasheet PDF] --> B[Page text]
  B --> C[Ember drafts 15 ratings]
  C --> D{run_physics_check}
  D -- passes --> G[Structured answer]
  D -- fails or unsure --> E[search_document / get_page_image]
  E --> C
  G --> H{Compare with your records}
  H -- all agree --> I[Accepted]
  H -- sheet or records disagree --> J[Review queue: both pages, one decision]
  I --> K[Maximo import + audit trail]
  J --> K
```

## Does it work? (measured; every number links to the file it comes from)

<img src="docs/img/evidence.png" alt="The top of the Evidence screen: how we know it's right">

| What we tested | Result | Source |
|---|---|---|
| **Answers hidden before the run.** For 200 Baldor motors, a hash of the vendor-database answers was committed before the run; they were scored once afterwards | **2,707 of 2,817 ratings exactly right (96.1%)** | [`eval/sealed_results.md`](eval/sealed_results.md), hashes in [`eval/SEALS.md`](eval/SEALS.md) |
| **Brands it was never tuned on**: 50 WEG, TECO and AutomationDirect sheets, keyed by two independent agents, sealed before the run | **653 of 663 printed ratings (98.5%)** | [`eval/xvendor_results.md`](eval/xvendor_results.md) |
| **Is it just a parser?** A template parser built for Baldor's layout, same sheets, same scorer | Baldor: 95.5% vs Ember's 96.1%. Other brands: **9.7%** vs Ember's 98.5%, and 0 contradictions found | [`eval/baseline_results.md`](eval/baseline_results.md), [`eval/baseline_xvendor_results.md`](eval/baseline_xvendor_results.md) |
| **Are the warnings real?** 30 warnings drawn at random, compared with the PDFs by two independent AI checkers (Claude agents); Bhargavi checked 5 herself and agreed with all 5 | **23 real problems on the sheet; 11 worth a planner's time** | [`eval/flag_precision.md`](eval/flag_precision.md) |
| **The full run**: 3,433 Baldor datasheets | **$4.4158, $1.29 per 1,000 datasheets; 1,758 places that need a person** | [`eval/cost.md`](eval/cost.md), the replay's [`queue.json`](web/public/replay/runs/full-42060e7/queue.json) |
| **Which page Ember points to** (the warning sample's cited values) | 50 of 58 visibly printed on the cited page; the 7 printed on a neighbouring page sit hidden in the cited page's text layer | [`eval/page_citations.md`](eval/page_citations.md) |
| **The physics check, tested before any spend** | 0 false failures on 26 correct sheets; catches a copied synchronous speed 23/23, kW typed as HP 21/23 | [`eval/physics_tests.md`](eval/physics_tests.md) |
| **The whole project**, every Ember call through one ledger | $5.54 of an $8.00 hard stop; Meta's Usage page shows the same token counts (56.3M input, 53.1% cached, 5.1M output) | [`eval/cost.md`](eval/cost.md), [`docs/usage-meta.png`](docs/usage-meta.png) |

The parser line is the honest one: on Baldor's own layout, copying values is almost as good as Ember. What a parser can't do is read a layout it wasn't written for, or notice that page 2 and page 6 disagree. That checking is what Ember is for.

## What it can't do yet

- **One main vendor.** The full run is Baldor only; other brands are a 50-sheet keyed set.
- **On other brands Ember read the values correctly but flagged 0 of 4 sheet contradictions** our keyers found ([`eval/xvendor_contradictions.md`](eval/xvendor_contradictions.md)).
- **It sometimes points to the page next to where a value is printed**, because Baldor PDFs carry hidden text from neighbouring pages.
- **The physics check can't tell when efficiency and power factor are swapped** (0 of 23 planted swaps caught).
- **9 TECO explosion-proof PDFs couldn't be opened** by our PDF reader.
- **"Your records" here are Baldor product-database copies**, not a plant's own register, and records are matched by catalog number, not by installed asset tag.
- **One full run.** Run-to-run variance was measured on the 26-sheet dev set only.

## Try it

**Without installing anything:** open the [live demo](https://bhargavi2212.github.io/muse/). It starts where the product starts: press **Watch the recorded run** and the 3,433-sheet run plays from the first sheet. When it ends, **See them** opens the review queue on the CCPX18346T card; from there you can open what Ember did on that sheet, the export, and the Evidence page. The run picker at the top also plays the other-brands run.

**On your machine** (calls the Meta API and costs money; every run is estimated first and stops at the $8.00 project limit):
```
uv sync                         # Python 3.12, pinned dependencies
cp .env.example .env            # MODEL_API_KEY + the data paths (docs/04-TRD.md §1.3)
uv run pytest -q                # the tests mock the API: $0
uv run backlog serve            # the API on 127.0.0.1:8000
cd web && npm ci && npm run dev # the screens
```
The CLI does the same without the screens (`uv run backlog --help`): `run`, `export`, `eval-dev`, `replay-export` and the evaluation commands. **Check a new datasheet** is on the Review queue screen (about $0.004 per sheet).

## How it was built

- **Muse Ember is the only model in the product.**
- The code was written with **Claude Code** from the design documents in [`docs/`](docs/) (PRD, UI/UX, app flow, technical design, schema, implementation plan, engineering standards), unit by unit, each unit checked by an independent review agent before its commit. Decisions and measurements are logged in [`docs/GATES.md`](docs/GATES.md).
- The baseline template parser was also built with Claude Code (Muse Code was not used).
- **Cross-vendor answer keys** ([`eval/xvendor/`](eval/xvendor/)) were written independently by two Claude agents (not Ember); every difference between them was formatting (750/750 fields equal under the scoring rules; 729/750 with units ignored, 21 notation differences settled by rule; keying rule (2) also cut WEG 00218ET3EBM56CFL-S to its 60 Hz column); 5 agreed sheets were audited by a third agent with 0 errors. Keys were sealed and pushed before the run.
- The warning-precision sample was marked independently by two Claude agents against the PDFs; 6 disagreements were settled by Bhargavi.
- [`research/phase0/`](research/phase0/) holds the Phase 0 research scripts, included as disclosed research. A scripted Baldor download was tried once with an identifying User-Agent, was blocked, and the answer keys were then saved by hand.
- Stack: Python 3.12 (FastAPI, SQLite, pypdf, pypdfium2), React + TypeScript + Vite + Tailwind, Playwright; CI runs lint, types, unit and end-to-end tests on every push.

## Third-party data

Vendor data is used for **non-commercial evaluation only**. Full notice: [`eval/NOTICE.md`](eval/NOTICE.md).

**ABB / Baldor.** Copyright © 2018 ABB Motors and Mechanical Inc. All Rights Reserved. From [baldor.com Terms and Conditions of Use](https://www.baldor.com/legal/terms-of-use), §2: "Permission to use, copy and distribute the documentation published by ABB Group on this World Wide Web server is hereby granted on the condition that each copy contains this copyright notice in its entirety and that no part of the documentation is used for commercial purposes but restricted to use for information purposes within an organization."

Sources: each product record in `eval/eval_keys_200.json` carries its `https://www.baldor.com/api/products/<catalog>` URL; each sheet in the replay links its vendor PDF (`https://www.baldor.com/api/products/<catalog>/infopacket`, listed in `web/public/replay/runs/full-42060e7/pages.txt` for the sheets with page renders). Other brands (AutomationDirect, WEG, TECO) are shown as text only, never as page images, with a link to each original PDF. The notice is shown in the replay's footer and beside every page render.
