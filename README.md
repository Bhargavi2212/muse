# Datasheet Backlog

**Public replay: https://bhargavi2212.github.io/muse/** (a recorded real run of 3,433 motor datasheets, played back in the browser at $0; nothing can be changed there).

Datasheet Backlog runs one Muse Ember agent per equipment datasheet. It reads the sheet, checks it with physics, looks at the page when the text isn't enough, and flags where the vendor contradicts itself or the plant's register, so a maintenance planner reviews only what needs a person.

This README is a short version for the deploy; the full one (results with sources, how to run, honest limits) follows before submission.

## Disclosure
- Code written with Claude Code from the docs in `docs/`. Muse Ember is the only model in the product.
- The baseline template parser is built with Claude Code (Muse Code not used).
- Cross-vendor answer keys (`eval/xvendor/`): keys written independently by two Claude agents (not Ember); every difference between them was formatting (750/750 fields equal under the scoring rules; 729/750 with units ignored, 21 notation differences settled by rule; keying rule (2) also cut WEG 00218ET3EBM56CFL-S to its 60 Hz column); 5 agreed sheets audited by a third agent, 0 errors. Sealed and pushed before the cross-vendor run (`eval/xvendor/SEALS.md`).
- The flag-precision sample (`eval/flag_precision.md`) was marked independently by two Claude agents against the PDFs; 6 disagreements settled by Bhargavi.
- `research/phase0/` holds the Phase 0 research scripts, included as disclosed research. A scripted Baldor download was tried once with an identifying User-Agent, was blocked, and the answer keys were then saved by hand.

## Third-party data
Vendor data is used for **non-commercial evaluation only**. Full notice: [`eval/NOTICE.md`](eval/NOTICE.md).

**ABB / Baldor.** Copyright © 2018 ABB Motors and Mechanical Inc. All Rights Reserved. From [baldor.com Terms and Conditions of Use](https://www.baldor.com/legal/terms-of-use), §2: "Permission to use, copy and distribute the documentation published by ABB Group on this World Wide Web server is hereby granted on the condition that each copy contains this copyright notice in its entirety and that no part of the documentation is used for commercial purposes but restricted to use for information purposes within an organization."

Sources: each product record in `eval/eval_keys_200.json` carries its `https://www.baldor.com/api/products/<catalog>` URL; each sheet in the replay links its vendor PDF (`https://www.baldor.com/api/products/<catalog>/infopacket`, listed in `web/public/replay/runs/full-42060e7/pages.txt` for the sheets with page renders; the cross-vendor run has no page renders and links each AutomationDirect, WEG or TECO PDF from its card). The notice is shown in the replay's footer and beside every page render.
