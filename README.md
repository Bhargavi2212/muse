# Datasheet Backlog

**Public link: https://bhargavi2212.github.io/muse/** · a recording of real runs, played back in the browser at $0. It opens on the Start screen; "Watch the recorded run" plays the run from sheet 1. Nothing there can spend money or change data.

- [Token trace (every Ember call: tokens, cost, tool calls)](https://github.com/Bhargavi2212/muse/releases/tag/submission)
- [Meta's Usage page matches our ledger](docs/usage-meta.png): 56.3M input tokens, 53.1% cached, 5.1M output ([`eval/cost.md`](eval/cost.md))

Every plant keeps a list of its motors and their ratings, typed by hand from manufacturer PDFs. When that list is wrong, the wrong spare gets ordered, or a motor that isn't explosion-proof goes into a hazardous area. Datasheet Backlog runs one **Muse Ember** agent per datasheet: it reads the 15 ratings, checks that the numbers add up (physics), looks at the page when the text isn't enough, and flags where the sheet disagrees with itself or with your records. A person reviews only what needs a person, then exports a CMMS-ready file with an audit trail.

## Results (measured; every number links to the committed file it comes from)
| What | Result | Source |
|---|---|---|
| Hidden-answers test: 200 Baldor motors, answers hashed before the run, scored once | **2,707 of 2,817 ratings exactly right (96.1%)** | [`eval/sealed_results.md`](eval/sealed_results.md), hashes in [`eval/SEALS.md`](eval/SEALS.md) |
| Other brands Ember was never tuned on (WEG, TECO, AutomationDirect), 50 sheets keyed by two independent agents | **653 of 663 printed ratings (98.5%)**; a parser built for Baldor's layout: 64 of 663 (9.7%) | [`eval/xvendor_results.md`](eval/xvendor_results.md), [`eval/baseline_xvendor_results.md`](eval/baseline_xvendor_results.md) |
| On Baldor's own layout, that parser vs Ember (hidden-answers set) | 95.5% vs 96.1%: the point of Ember is checking, not copying | [`eval/baseline_results.md`](eval/baseline_results.md) |
| The full run: 3,433 Baldor motor datasheets | **$4.4158 = $1.29 per 1,000 datasheets**; 1,758 places that need a person | [`eval/cost.md`](eval/cost.md), the replay's [`queue.json`](web/public/replay/runs/full-42060e7/queue.json) |
| Warnings checked against the PDFs (30 drawn at random) | **23 real problems on the sheet; 11 worth a planner's time**; Bhargavi checked 5 herself and agreed with all 5 | [`eval/flag_precision.md`](eval/flag_precision.md) |
| Which page Ember points to (the flag sample's cited values) | 50 of 58 visibly printed on the cited page; 7 of the 7 printed on a neighbouring page sit hidden in the cited page's text layer | [`eval/page_citations.md`](eval/page_citations.md) |
| Whole project, every Ember call through one ledger | $5.54 of an $8.00 hard stop | [`eval/cost.md`](eval/cost.md) |

More, with the source of every number: the **Evidence** screen of the public link ("How we know it's right").

## Honest limits
- One main vendor: the full run is Baldor only; other brands are a 50-sheet keyed set.
- On other brands Ember read the values correctly but flagged 0 of 4 sheet contradictions the keyers found ([`eval/xvendor_contradictions.md`](eval/xvendor_contradictions.md)).
- Ember sometimes points to the page next to where a value is printed (Baldor PDFs hide text from neighbouring pages).
- The physics check can't tell when efficiency and power factor are swapped (0 of 23 planted swaps caught; [`eval/physics_tests.md`](eval/physics_tests.md)).
- 9 TECO explosion-proof PDFs couldn't be opened by the frozen intake.
- "Your records" here are our own answer keys (Baldor product database copies), not a customer's register.
- One full run: run-to-run variance was measured on the 26-sheet dev set only.
- The full list is on the Evidence screen.

## Run it (local app; it calls the Meta API and costs money)
```
uv sync                         # Python 3.12, pinned deps
cp .env.example .env            # MODEL_API_KEY + the data paths (04-TRD §1.3)
uv run pytest -q                # tests mock the API: $0
uv run backlog serve            # the API on 127.0.0.1:8000
cd web && npm ci && npm run dev # the screens
```
The Start screen estimates every run before it spends; runs stop at the $8.00 project limit. The CLI does the same without the screens (`uv run backlog --help`): `run`, `export`, `eval-dev`, `replay-export`, and the evaluation commands. "Check a new datasheet" (Review queue) checks one new PDF against your records (≈ $0.004).

## How it was built, and with what
- **Muse Ember is the only model in the product.** Every call goes through `backlog/ember.py` (budget check before, ledger line after).
- The code was written with **Claude Code** from the docs in [`docs/`](docs/) (PRD, UI/UX, flows, TRD, schema, plan, standards), unit by unit, each unit checked by an independent review agent before its commit. The decision log is [`docs/GATES.md`](docs/GATES.md).
- The baseline template parser was built with Claude Code (Muse Code not used).
- Cross-vendor answer keys (`eval/xvendor/`): written independently by two Claude agents (not Ember); every difference between them was formatting (750/750 fields equal under the scoring rules; 729/750 with units ignored, 21 notation differences settled by rule; keying rule (2) also cut WEG 00218ET3EBM56CFL-S to its 60 Hz column); 5 agreed sheets audited by a third agent, 0 errors. Sealed and pushed before the run.
- The flag-precision sample was marked independently by two Claude agents against the PDFs; 6 disagreements settled by Bhargavi.
- `research/phase0/` holds the Phase 0 research scripts, included as disclosed research. A scripted Baldor download was tried once with an identifying User-Agent, was blocked, and the answer keys were then saved by hand.

## Third-party data
Vendor data is used for **non-commercial evaluation only**. Full notice: [`eval/NOTICE.md`](eval/NOTICE.md).

**ABB / Baldor.** Copyright © 2018 ABB Motors and Mechanical Inc. All Rights Reserved. From [baldor.com Terms and Conditions of Use](https://www.baldor.com/legal/terms-of-use), §2: "Permission to use, copy and distribute the documentation published by ABB Group on this World Wide Web server is hereby granted on the condition that each copy contains this copyright notice in its entirety and that no part of the documentation is used for commercial purposes but restricted to use for information purposes within an organization."

Sources: each product record in `eval/eval_keys_200.json` carries its `https://www.baldor.com/api/products/<catalog>` URL; each sheet in the replay links its vendor PDF (`https://www.baldor.com/api/products/<catalog>/infopacket`, listed in `web/public/replay/runs/full-42060e7/pages.txt` for the sheets with page renders; the cross-vendor run has no page renders and links each AutomationDirect, WEG or TECO PDF from its card). The notice is shown in the replay's footer and beside every page render.
