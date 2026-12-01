# UI mockups (Phase 3 builds to these)

Source: the design canvas "Datasheet Backlog — UI screens" (Nov 28), approved by Bhargavi. Layout here wins over 02-UIUX text where they differ in layout only; behaviour, states and data rules stay as in 02-UIUX / 03-APP-FLOW / 04-TRD.

| File | Screen (02-UIUX) | Real data shown |
|---|---|---|
| Main.dc.html | 4.1 Start run | corpus counts, estimate $3.78 (3,433 × $0.00100 × 1.10), budget left $7.71 |
| LiveRun.dc.html | 4.2 Live run | 12 of the 26 dev sheets (agent2, Nov 27) with their agent trails |
| ReviewQueue.dc.html | 4.3 Review queue | CCPX18346T enclosure, Page A (p2) / Page B (p6), grouped by cause |
| SheetDetail.dc.html | 4.4 Sheet detail | ECS100T2H5EF4 agent timeline + page 4 |
| Export.dc.html | 4.5 Export | Maximo rows for CEWDM4419T |

How to read them: each file is an HTML mockup (inline styles; `{{ }}` holes are filled from `renderVals()` at the bottom of the file). Port the layout, tokens and copy to React + Tailwind; don't ship these files.
- `/_blob/...` image URLs are canvas uploads; the same pages are in `pages/` (ccpx-page2.png, ccpx-page6.png, ecs100-page4.png) (vendor PDF renders: local reference only, git-ignored, never published).
- Highlight boxes are positioned in % of the page image; in the product they come from the value's text position on the page.

Design tokens: font Inter (UI) + JetBrains Mono (numbers, codes); ground #F4F5F3, surface #FFFFFF, border #DDE1DC, ink #16191D, muted #4A535E / #5B6470, accent #1747B8; states: accepted #155C37 on #EAF5EE · queued #7A4600 on #FFF1D6 · image #123E9E on #E8F0FF · judgement #4E2A9A on #F1ECFF; register warning #FDF3F1 / #F2D3CC.
Not drawn yet: Evidence (4.6, Phase 4).

**Nov 29 (Phase 3 decisions):** elements in these mockups that the system can't back with stored or code-derived data are not built: the free "Means" text (except enclosure family from code), the hazardous-area box and the register paragraph on ReviewQueue, and "nameplate drawing" / narrative captions on SheetDetail. See docs/phases/PHASE-3-screens.md §9.
