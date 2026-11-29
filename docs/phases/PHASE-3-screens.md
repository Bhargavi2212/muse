# Phase 3 spec: The screens (API + web app + replay)

Owner: Claude Code builds; Bhargavi approves the plan, checks each screen against the mockups, records the rough video. Starts when Phase 2's code is done (it is); screens are built on the **trial run** data and pointed at **R2** as soon as the full run exists. No paid runs in this phase.
Read first: `../../CLAUDE.md`; `../07-ENGINEERING-STANDARDS.md` §1, §2, §6, §7, §8, §9; `../02-UIUX.md` (all); `../mockups/` (all 5 files + README: **layout, copy and tokens come from these**); `../03-APP-FLOW.md` §2, §5, §6, §7; `../04-TRD.md` §3 (API), §4, §6 (replay format); `../05-BACKEND-SCHEMA.md`; the Phase 2 code (`store.py`, `events.py`, `runner.py`, `exports.py`, `commands.py`).

## 0. How this phase runs
Claude Code writes `docs/phases/PHASE-3-plan.md` (per unit: files, layer, tests, questions) → Bhargavi approves → one unit per commit, tests first, 07 §11 each, independent review before each commit → Bhargavi checks every screen against its mockup (side-by-side screenshots in the PR-style report) → done-when → tag `screens`.

## 1. Why this phase matters for winning
Judges *see* this: the demo video (25% Demo) and the replay link are built from these screens. The two that carry the story are the **Review queue** (Page A / Page B, Ember's explanation, the register warning) and **Sheet detail** (Ember's turn-by-turn timeline beside the page it looked at). Polish beats features (gates v7): five screens done well, nothing half-built.

## 2. Architecture decisions (fixed here)
- **One source for live events:** the SSE endpoint **tails `DATA_DIR/runs/<run_id>/events.jsonl`**. It works the same whether the run was started by the API or by the CLI in another terminal, and replay plays the same file. No second event path.
- **Runs started from the UI** run in the API process (in-process `Runner`). If another process holds the ledger lock, `POST /runs` returns 409 with the lock message (one spending process, Phase 1 rule). The demo runs are started from the CLI; the Start screen must still work.
- **Page view = PNG renders** (pypdfium2, cached under `DATA_DIR/pages/<sha>/<n>.png`, 1600 px wide). **Highlights:** `GET /sheets/{id}/pages/{n}/boxes?text=…` returns rectangles (page-relative 0–1) of every match of the text on that page, from pypdfium2's text search; the page view draws them. Used for chosen/other values on Page A/B, image-read values and judgement evidence. If no match, no box (never a guessed box).
- **Read-only in replay:** resolve actions are disabled with a visible "Replay: read-only" badge; everything else works.
- **Rich rows, from the store, not from the event file.** Phase 2's `sheet_done` row (`SheetRow`) carries ids, status, counts and cost only, but the Live run table shows each sheet's values (HP, volts, amps, rpm, eff, encl) and flag chips. The SSE endpoint and `replay-export` **enrich every `sheet_done` with the full row from the store** (`FeedRow`: SheetRow + the 6 table values with their states + up to 3 queued-flag summaries `{field, label}`). So R2's event file is enough as it is; nothing about R2 waits for Phase 3.
- **Highlights in replay too:** `replay-export` precomputes the boxes for every value the screens highlight on the demo sheets (`boxes/<sheet_id>/<n>.json`: text → rects), because replay has no API to ask.
- **Never invent narration.** Ember's reasoning summaries come back empty on this API, so Sheet detail's timeline shows only what's recorded (tool, arguments, result, note, flags with their `detail`). The mockup's explanatory sentences per turn become a code-generated caption from the tool + note only (e.g. "asked for page 4"), never prose that claims to be Ember's thinking.
- **Spending from the UI needs a confirm step.** Start (full or trial) opens a dialog with the estimate and budget left; only "Yes, start (costs ≈ $X)" calls `POST /runs`, like the CLI's y/N.
- **The API listens on 127.0.0.1 only** (it holds the API key in-process); CORS only for the Vite dev server.
- **API types → TS:** pydantic response models in `backlog/models.py` (07 §1.1; one place) → `/openapi.json` → `web/src/types/api.ts` via `npm run gen:api`; CI fails if stale (07 §8).

## 3. Work units (each = one commit; layer per 07 §2)

### U1. API skeleton + read endpoints (L5) + sheet info backfill  `feat(api)`
- `backlog/api/app.py` (FastAPI factory, CORS for the Vite dev server only), routes per TRD §3 that read: `GET /corpora`, `/runs/{id}`, `/runs/{id}/sheets?status=&cursor=`, `/sheets/{id}`, `/queue?run=&type=&field=&cause=&vendor=`, `/budget`, `/exports/{run}/{kind}` (serves files written by `exports.write_all`), `/sheets/{id}/trace` (public trace). Read-only store connection per request. `backlog serve [--port 8000]`.
- Pydantic response models mirror the store/event shapes (SheetRow, Flag with chosen/other pages + cause + status, Field with marks, ToolCall with note, RunSummary).
- `/queue` returns groups type → cause with counts **and the pattern line numbers** (sheets with that cause / sheets in the run). For a contradiction, the item also carries any `register_mismatch` on the same sheet + field (the mockup's red register note).
- **Sheet info backfill ($0):** 05 gains `sheets.description` (catalog description from the packet header line or `cc/catalog_kinds.json`) and `sheets.text_source` (`layout` | `rebuilt` | `image_only`: which path agent-v4.1 intake used). `backlog backfill-sheet-info <run_id>` fills them from the PDFs, no API. Update 05 in this commit. (Kept out of `intake.packet_text`, which is frozen.)
- Tests (`tests/integration/test_api_read.py`, TestClient on a fixture store): each route's shape; 404s; queue filters + pattern counts + linked register flag; cursor paging over 3,433 rows is stable; backfill fills both columns on fixture PDFs.

### U2. Live events over SSE (L5)  `feat(api)`
- `GET /runs/{id}/events?from=t` tails events.jsonl (new lines pushed as they arrive; `from` lets a reconnect resume), **enriching each `sheet_done` into a `FeedRow` from the store** (§2). Heartbeat every 15 s.
- Tests: a writer appends events while a client reads → order kept, no duplicates on reconnect with `from`; `sheet_done` arrives as a full FeedRow; run end closes the stream.

### U3. Pages + highlights (L5 on L1 helpers)  `feat(api)`
- `GET /sheets/{id}/pages/{n}.png` (render + cache), `GET /sheets/{id}/pages/{n}/boxes?text=` (pypdfium2 search, normalised rects; case/space-insensitive; numbers matched as whole tokens).
- Tests: render cached on second call; boxes found for "XPFC" on CCPX18346T page 2 and "TEFC" on page 6 (data test, local); no box for absent text; out-of-range page → 404.

### U4. Run control + review actions (L5)  `feat(api)`
- `POST /runs/estimate`, `POST /register/load` (`{source: dev | csv upload}`; `--sealed` stays CLI-only), `POST /runs` (in-process runner; 409 if the ledger lock is held; same refusals as the CLI incl. the frozen-files check), `POST /runs/{id}/pause`, `/resume` (refused for paused_budget), `POST /flags/{id}/resolve` (accept | other | edit | not_in_doc; one audit row; field value updated; states refreshed).
- Tests: estimate numbers = CLI's; start refused when locked (409) / dirty / over budget; resolve writes one audit row and flips state; skip has no endpoint; CSV register upload validates the 4 columns; sealed load not reachable over HTTP.

### U5. Web scaffold, tokens, adapters (web/)  `feat(web)`
- Per 07 §7: Vite + React + TS strict + Tailwind; `styles/tokens.css` = the mockup tokens (fonts Inter + JetBrains Mono; colors and state colors exactly as `mockups/README.md`); `routes.tsx` (/start, /run/:id, /queue, /sheet/:id, /export; `/evidence` is added in Phase 4, no placeholder now; the run summary's Evidence link is hidden until then); `AppHeader` (nav with queue count + budget meter, as in every mockup); `DataAdapter` interface with `liveAdapter` (API + SSE) and `replayAdapter` (TRD §6 files, timed events at 1× / 20×); `types/api.ts` generated; TanStack Query; ESLint + Prettier; Vitest + Testing Library; CI web jobs (lint, tsc, vitest, build) added to `ci.yml`.
- Tests: adapters return the same shapes for a fixture run (live via MSW mocks, replay via fixture files).

### U6. Live run screen  `feat(web)`
- Mockup `LiveRun.dc.html`: title + status pill + replay controls; **stat strip** (sheets, spent, per sheet, from cache, avg time, tool calls, in queue, logged-not-queued); **sheets table, newest first, with the agent trail chips** in call order (TRD §3 note strings) and queued cells highlighted; row → Sheet detail. Virtualised rows (3,433 must scroll smoothly). Replay controls (1× / 20×) show only in replay; Pause/Resume only live. Banners per 03 §7 (slow API, budget stop, paused).
- Tests: chips render from tool_call events in order; a FeedRow fills the value cells and flag chips; stat strip numbers from cost events + `GET /runs/{id}` (logged-not-queued counts by type); budget-stop banner.

### U7. Review queue screen  `feat(web)`
- Mockup `ReviewQueue.dc.html`: left list grouped by type → cause with counts and **pattern lines** ("Performance-page header says TEFC…: N of M sheets", N from the run); right: **Page A / Page B tabs** (chosen_page / other_page) with highlight boxes, the source link, the flag card (values table: value / where / means; Ember's explanation = flag detail; **register warning** box for register_mismatch), action buttons with **A / O / E / N / → and J / K** shortcuts (one `useKeyboardShortcuts` hook); Edit opens an inline input; replay → read-only badge. **In replay, sheets without page renders** show the source text line (from `search`-style lookup in the packet, stored by replay-export) and a link to the vendor PDF instead of the page (03 §5).
- Tests: Page A/B switches image + boxes; each shortcut calls the right action; after resolve the item leaves the open list and the count drops; read-only in replay; no-render fallback shows the text line + link; the register note appears on CCPX18346T's contradiction card.

### U8. Sheet detail screen  `feat(web)`
- Mockup `SheetDetail.dc.html`: header (catalog, description, vendor, pages, text-layer note from `sheets.text_source`: "layout", "rebuilt from positions (agent-v4.1)" or "image only"), cost line; **"What Ember did" timeline** (turn by turn: tool, args, result summary; final flags as typed cards: judgement ⚖, image 🖼, contradiction ⚠); **fields table** (value, page, state + marks); **page panel** showing the page Ember looked at (or the field's page) with boxes.
- Tests: timeline order from tool_calls; marks per field; clicking a field switches the page panel.

### U9. Start run + Export screens  `feat(web)`
- Start (`Main.dc.html`): corpora cards, register source (current rows + "Load a CSV instead" → `POST /register/load`), settings (collapsed), the "before you start" panel from `/runs/estimate`, Start (full) / Trial buttons → **confirm dialog with the estimate** (§2), disabled with the reason when over budget or locked.
- Export (`Export.dc.html`): the four downloads, include-queued toggle, Maximo preview (first 10 rows of a clean sheet).
- Tests: Start disabled states; export links resolve; preview rows match maximo.csv.

### U10. Replay export + replay build  `feat(replay)`
- `backlog replay-export <run_id> --pages demo_sheets.txt`: TRD §6 files (events enriched to FeedRows, `boxes/`, per-sheet source lines for sheets without renders, public traces for the demo sheets) into `web/public/replay/` (git-ignored except a small fixture), page PNGs only for the listed sheets (~40, list chosen with Bhargavi after R2), each with a link to the vendor PDF; traces only in public form (packet text hashed).
- `npm run build:replay` → static site opening on the Live run in replay at 20×.
- Playwright smoke (Chromium only in CI): build the replay site from a fixture, open every route, no console errors, keyboard path through the queue, **axe** accessibility check with no serious violations. Report the replay folder size (3,433 sheet files); if it's over ~100 MB, ask Bhargavi before Phase 4 deploy.

## 4. Bhargavi's checks (no money)
1. Each screen next to its mockup, at 1440 px and at phone width (07 §7: pages work narrow).
2. On the real trial data (then R2): CCPX18346T in the queue with Page A/B boxes on "XPFC" / "TEFC"; ECS100T2H5EF4's timeline + page 4 boxes.
3. **Rough demo recording** (her machine, any recorder, ~3 min, scenes per PRD §11) at the end of the phase. It's for finding what's missing, not for submission.

## 5. Done when
1. 07 §11 for every unit; CI green incl. the web jobs; Playwright smoke + axe pass.
2. All five screens work against the R2 store (or trial store if R2 isn't done yet, then re-checked on R2) and match their mockups in layout, copy and tokens (Bhargavi's side-by-side check).
3. Replay build of the run plays at 20× locally with all screens working and resolve disabled.
4. Keyboard path through the queue works end to end.
5. Rough video exists. Tag `screens`; push.

## 6. Out of scope here
Evidence screen, deploy of the replay site, baseline, cross-vendor, flag sample (Phase 4); computer use, final video, write-up (Phase 5); pumps.

## 7. Ask Bhargavi (don't decide) if
A mockup can't be built as drawn (say why, show options) · a screen needs data the store doesn't have · replay page renders for more than ~40 sheets seem needed · anything would push this phase past Sunday night.

## 8. Review fixes (planning session, Nov 29 ~09:15 ET)
Re-read against 02, 03, 04 §3/§6, 05, 07 and the Phase 2 code. Fixed: the Live table needed sheet values and flag chips that `sheet_done` doesn't carry (FeedRow enrichment, §2) · replay had no way to draw highlights (precomputed boxes) · Sheet detail needed `description` and `text_source` columns (backfill, $0) · the queue card's register note needed the linked register flag · the Start screen's "Load a CSV" had no endpoint · replay fallback for sheets without renders (03 §5) was missing from U7 · UI spending had no confirm step · the API now binds to 127.0.0.1 · no invented narration in the timeline · no `/evidence` placeholder · one place for API models · CI Playwright Chromium only + replay size check. TRD §3/§6 and 05 updated to match.

## 9. Decisions Nov 29, 11:50 ET (Bhargavi, from Claude Code's spec review)
1. **Build on R2 (`full-42060e7`) directly**; no trial-first step.
2. **Export:** the Maximo row offers XLSX ↓ · CSV ↓ (maximo.xlsx stores ALNVALUE as text). `GET /exports/{run}/{kind}?include_queued=0|1` regenerates files when the store changed since they were written.
3. **Queue cards** = one per sheet + field + type + value pair (CCPX18346T's p2-vs-p6 and p2-vs-p8 flags are one card; Page B offers p6 and p8). Resolving a card resolves every flag in it, one audit row per flag.
4. **Only stored or code-derived text on screen.** Dropped from the mockups: free "Means" text (kept only for enclosure, from normalise: family + explosion-proof), the hazardous-area box, the register paragraph, "nameplate drawing" captions. "Where" = the flag's own pages. Register note = template: "Your register says {value} ({source}). It matches Page {X}." When the source name already carries brackets ("Baldor product database (saved Nov 26)"), it reads "Your register says {value}, from {source}." instead; the stored source string is unchanged. + the enclosure family line when it applies. Ember's explanation = its stored text, as is, **next to the recorded check result** (tool output) wherever a check is involved (GATES CD1803R note). Filter causes get plain labels (not applicable, rounding, formatting, partial, kW rating, wrong branch).
5. **Start screen:** corpus cards from `GET /corpora` (Baldor, Dev; cross-vendor appears in Phase 4, no placeholder); folder = a path text field (API is local-only); effort shown read-only (frozen at minimal); estimate shows "scanning…" and is cached per corpus.
6. **Agent trail:** one chip per tool call (stored trail) + **one chip per queued flag**; info flags grouped by type with a count ("ℹ 2 expected variation").
7. **Live run:** Live row click → `/sheet/:id` (no side panel); finished-run summary state; Errors filter; `retrying` state; rows keyed by sheet id (R2's events.jsonl has one retried sheet: 3,434 sheet_done for 3,433 sheets), finished rows show the trail from the store.
8. **Slow-API / backoff notices:** ember.py reports retries and backoff to the runner, which emits a `notice` event (03 §7 banners); with tests.
9. **Source PDF link:** `sheets.source_url` added to the $0 backfill (from Phase 0's Common Crawl index); live serves the local PDF, replay links the vendor URL.
10. Replay: `pages.txt` (not demo_sheets.txt); no `evidence.json` until Phase 4.
11. New read queries go in `backlog/queries.py` (L2); `store.py` (747 lines) is left as is.
12. Dependencies in their own `chore(deps)` commits: fastapi, uvicorn, python-multipart, pillow; the npm stack (virtual list, msw, playwright, axe). CI Node = 26 (Bhargavi's machine).
13. **Schedule option A:** Phase 3 runs into Monday midday; Phase 4 shifts by half a day; Tuesday stays the story day. No cuts.
