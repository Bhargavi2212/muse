# Third-party data notice

This repository and its public replay site contain data taken from vendors' public product pages and datasheets, used for **non-commercial evaluation only** (a hackathon entry measuring how well an agent reads equipment datasheets). No vendor PDF is published here; the replay shows renders of individual pages only for a listed set of sheets, each linked to its source.

## ABB / Baldor

**Copyright © 2018 ABB Motors and Mechanical Inc. All Rights Reserved.**

From baldor.com Terms and Conditions of Use, §2 Copyright (https://www.baldor.com/legal/terms-of-use, read Nov 30, 2026), quoted in full:

> Permission to use, copy and distribute the documentation published by ABB Group on this World Wide Web server is hereby granted on the condition that each copy contains this copyright notice in its entirety and that no part of the documentation is used for commercial purposes but restricted to use for information purposes within an organization.

What is used, and where it came from:
- `eval/eval_keys_200.json`: product records for the 200 sealed evaluation motors, as returned by Baldor's product pages (each record carries its source URL, `https://www.baldor.com/api/products/<catalog>`), committed after the sealed evaluation was locked so its SHA-256 can be checked (`eval/SEALS.md`).
- `web/public/replay/runs/full-42060e7/`: values extracted by the agent from the Baldor datasheets of the full run, and PNG renders of individual pages for the sheets listed in `replay/pages.txt`; each sheet's vendor PDF is linked from `web/public/replay/runs/full-42060e7/pages.txt` (for the sheets with renders) and from the screen that shows it (`https://www.baldor.com/api/products/<catalog>/infopacket`).
The same notice is shown in the replay site's footer and beside every page render.

## Other vendors

Cross-vendor sheets (WEG, TECO, AutomationDirect) are used for evaluation only. Their page renders are not published until each vendor's terms have been checked (see `docs/GATES.md`).

`web/public/replay/runs/xvendor-6971416/` (the cross-vendor run in the replay): the values the agent extracted from these sheets, their page numbers and each sheet's link to the vendor's own PDF. No page renders, source lines or traces from these sheets; the only page text is Ember's short search-result lines on the few sheets where it searched.
