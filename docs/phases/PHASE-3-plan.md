# Phase 3 plan: The screens, rev 1 (WAITING FOR APPROVAL)

Written by Claude Code, Nov 29 (afternoon ET), from `PHASE-3-screens.md` (planning session, Nov 29 ~09:15 ET) after the spec check of the same day. Read for it: CLAUDE.md; 07 (all); 02-UIUX (all); `docs/mockups/` (5 files + README); 03-APP-FLOW (all); 04-TRD §3, §4, §6; 05-BACKEND-SCHEMA (all); GATES Nov 29 entries (flag filters, CD1803R note, exports check); the Phase 2 code (`store.py`, `events.py`, `runner.py`, `exports.py`, `commands.py`, `cli.py`).

Checked before writing (free, no API; on the R2 store `full-42060e7`, read-only):
- R2 exists (3,433 done, ledger $5.2725), so the screens are built on **R2** directly (no trial-run step). Test fixtures use small generated stores, never vendor text.
- `data/runs/full-42060e7/events.jsonl`: 10,695 events (3,825 `tool_call`, 3,434 `sheet_done`, 3,434 `cost`, 2 `status`), `t` monotonic, 0.36 s → 1,299.4 s (a 20× replay lasts ~65 s). One sheet was retried, so it has two `sheet_done` events and its first attempt's 8 tool calls (3,817 are stored).
- Demo sheets in R2: **CCPX18346T** (id 293, 11 pages) has two open Ember contradictions on enclosure (XPFC p2 vs TEFC p6, and vs TEFC p8) and one open register_mismatch (XPFC p5 vs register TEFC); pypdfium2 finds "XPFC" on p2 and "TEFC" on p6. **ECS100T2H5EF4** (id 1506): one judgement (sync_speed, p4); its page 4 has a text layer (548 chars). **ECS101M0H1DC4** (id 1544): judgement + an open service_factor contradiction (1.5 p4 vs 1.15 p2).
- No sheet has a source URL stored. Phase 0 fetched every corpus PDF from Common Crawl's copies of `www.baldor.com/api/products/<code>/infopacket` (`phase0/cc/index/*.jsonl` has the records). `phase0/cc/catalog_kinds.json` has 3,976 short descriptions (e.g. "28M 4P GRNDR").
- Not installed yet: fastapi, uvicorn, python-multipart (CSV upload), pillow (pypdfium2 needs it to write PNGs); no `web/` folder. Node v26.13.1 / npm 11.13.0 on this machine.
- `backlog/store.py` is 747 lines (07 §3 says split at ~400): new read queries go to a new module, `store.py` is not touched for them.
- `api_calls` has no latency column; no event carries retry or back-off state.

---

## 1. Decisions (Bhargavi, Nov 29: "everything as recommended", with the agent-trail change)
| # | Topic | Decision |
|---|---|---|
| D1 | Export screen | Maximo row = `XLSX ↓ · CSV ↓` (xlsx first: the demo opens it). Five downloads: Maximo (xlsx, csv), Register (xlsx, csv), Review queue + audit (csv), Run report + token trace (md, jsonl). |
| D2 | Stale exports + include-queued toggle | `GET /exports/{run}/{kind}?include_queued=0\|1` regenerates the run's exports when the store changed since they were written (newest audit row / run `finished_at` / re-derive time newer than the files' stamp), then serves the file. Include-queued files go to `exports/<run>/with-queued/`, so the default files are never mixed with unverified values. |
| D3 | One queue card per repeated flag | A **queue item** = open queued flags with the same sheet, field, type, chosen_value and other_value. CCPX18346T's two enclosure contradictions become one card; Page B offers p6 and p8. Resolving the item resolves **every flag in it** in one transaction, **one audit row per flag** (05 §3 holds per flag). Open counts count items; pattern lines count sheets. |
| D4 | Mockup text with no stored data | Dropped: the "Means" column except for enclosure (family + explosion-proof, from `normalise`, code); "Where" = the flag's own pages; the "hazardous-area rating" box; "nameplate drawing"; the register paragraph. The **register note is a template**: "Your register says {value} ({source}). It matches Page {A\|B}." (", from {source}." instead of " ({source})." when the source name carries its own brackets) plus, only for an enclosure whose explosion-proof status differs, "{code} is explosion-proof; {code} is not." (from normalise). Ember's explanation = the stored flag `detail`, shown as is. No box or caption that isn't tied to a stored value. |
| D5 | Start screen sources | Corpus cards from `GET /corpora`: Baldor (3,433) and Dev (26) now; the cross-vendor card appears in Phase 4 when that corpus exists (no placeholder; copy then from 06: AutomationDirect ×66, WEG ×26, TECO ×8). "Choose folder…" = a text field for a local path (the API listens on 127.0.0.1 only), checked by `POST /runs/estimate`. |
| D6 | Reasoning effort | Shown read-only: "minimal (frozen with agent-v4.1)". `POST /runs` has no effort field. |
| D7 | Agent trail chips | **Bhargavi's change:** tool-call chips in call order (TRD §3 note strings), then **one chip per queued flag** (`⚠ contradiction · enclosure`), then **info flags grouped by type with a count** (`⚖ judgement ×1`, `🖼 image ×2`, `≈ expected variation ×3`, `ⓘ filtered ×1`, `ⓘ register info ×1`). |
| D8 | Live row click | Opens `/sheet/:id` (one Sheet detail; 02 §4.2's side panel becomes the route). |
| D9 | Build data | R2 directly (spec §0/§4 "trial first" is past). |
| D10 | Replay files | `evidence.json` is not written in Phase 3 (Evidence is Phase 4). The page list is `replay/pages.txt` (TRD §6 / 03 §5 name; the spec's `demo_sheets.txt` is the same file). |
| D11 | CD1803R note (GATES Nov 29) | Every `check_fail` card and timeline entry shows the **recorded check result** (`tool_calls.result` of the run_physics_check call: check, result, detail) beside Ember's text. Info flags from the filters show their cause label and Ember's original type/cause (the `[filter …]` prefix, rendered as a tag, not raw text). |
| D12 | Slow-API / rate-limit banners (03 §7) | `ember.py` reports call latency, retries and back-off to an optional callback; the runner turns them into a new `notice` event `{type: "notice", kind: "slow" \| "rate_limited" \| "retrying", detail}` in events.jsonl. "slow" = p95 of the last 50 call latencies > 20 s; "rate_limited" = back-off running > 60 s continuously; "retrying" = a sheet's retry (the row state). Kept in memory, **no schema change**. |
| D13 | Live screen states | Run-summary strip when the run ends (02 §4.2: sheets, $ total, $/sheet, cached %, flags by type, errors; links Queue, Export; Evidence hidden until Phase 4), Errors filter (`GET /runs/{id}/sheets?status=error`), "retrying" row state. |
| D14 | Duplicate events (retried sheet) | Table rows are keyed by sheet id (a later `sheet_done` replaces the row); a finished row's trail comes from the store (FeedRow), so a retried sheet's first attempt never shows. `tool_call` events only animate rows still running. |
| D15 | Source PDF link | `sheets.source_url` added and filled by the backfill from `phase0/cc/index` (the URL Phase 0 fetched each PDF from); 05 updated. Live: "open source PDF" serves the local file (`GET /sheets/{id}/pdf`, never in replay); replay: link to `source_url` only. |
| D16 | Dependencies | Each its own `chore(deps)` commit with the reason: Python fastapi, uvicorn, python-multipart, pillow; web stack in U5. **CI pins Node 26** (= this machine). |
| D17 | Store size | New L2 module `backlog/queries.py` for the read-only API queries (queue items, feed rows, sheet detail, run stats); 07 §1.1 tree updated. Writes stay in `store.py`. |
| D18 | Slow estimate | `/runs/estimate` scans every PDF once (hash + text layer) and caches it in `DATA_DIR/cache/scan.json`, one entry per PDF keyed by path, size and mtime (as built, U5: any corpus or folder reuses it); the Start screen shows "Scanning N PDFs…" until it's back. |
| D19 | Schedule | **Option A:** Phase 3 runs into **Monday Nov 30 midday**; Phase 4 shifts by half a day; nothing cut. 06 and GATES updated in the plan commit. |

---

## 2. Work units (each = one commit; tests first; 07 §11; independent review before each commit; report after each)
Order is the build order. Estimated times are mine and only for the schedule check in §4.

### U0. Python dependencies `chore(deps)` (~10 min)
- `pyproject.toml` + `uv.lock`: fastapi, uvicorn[standard], python-multipart, pillow (pinned). Why: API (U2+), CSV upload (U5), PNG renders (U4).
- Tests: none new; full suite green.

### U1. Sheet info backfill ($0) `feat(store)` (~45 min)
- `backlog/store_schema.py`: `sheets.description`, `sheets.text_source` (`layout|rebuilt|image_only`), `sheets.source_url`, all NULL-able. A store without them gets the three columns added once by `ALTER TABLE … ADD COLUMN` after a backup to `DATA_DIR/archive/` (same pattern as the flag-causes migration; `_check_columns` accepts the old shape for these three only).
- `backlog/sheet_info.py` (L1, pure): `description(packet_header_line, catalog_kind_desc) -> str` (the packet's first header line, e.g. "3HP, 1755//1465RPM, 3PH, 60HZ, 182TC, XPFC", else the catalog_kinds description); `text_source(layout_pages, packet) -> str` (`rebuilt` when `intake.packet_text` differs from the layout-mode text, i.e. the agent-v4.1 hollow-sheet path ran; `image_only` when no page has text; else `layout`). Uses frozen `intake` functions read-only; **intake.py is not changed**.
- `backlog/commands.py` + `cli.py`: `backlog backfill-sheet-info RUN_ID` (reads the PDFs, `catalog_kinds.json` and the CC index under PHASE0_DIR; writes only the three columns; prints counts per text_source and how many sheets got a URL).
- Docs: 05 (`source_url`; backfill note), TRD §1.2 command list.
- Tests (`tests/unit/test_sheet_info.py`, `tests/integration/test_backfill.py`): header line chosen over catalog_kinds; each text_source on generated PDFs (text, hollow layout, no text); migration keeps every other column and row identical (row counts + checksum, like the flags test) and backs up first; the command touches only the three columns; a sheet whose code isn't in the index keeps `source_url` NULL. Data test (local): CCPX18346T gets its header line, `layout`, and a baldor.com URL.
- **Bhargavi runs** (free): `uv run backlog backfill-sheet-info full-42060e7`.

### U2. API skeleton + read endpoints `feat(api)` (~1 h 30)
- `backlog/models.py` (L0): pydantic response models, one place (07 §8): `SheetRowOut`, `FeedRow`, `FieldOut` (value_raw, value_norm, unit, page, state, from_image, judgement, register_value, page_check), `FlagOut`, `QueueItem` (flag ids, sheet, field, type, cause, chosen value + page, other value + **pages list**, detail, linked register flag, enclosure meaning when field = enclosure, recorded check result for check_fail), `QueueGroup` (type → cause, counts, pattern line `{sheets_with_cause, sheets_in_run}`), `ToolCallOut`, `SheetDetail`, `RunSummary` (counts by status, $ spent, $/sheet, cached %, avg seconds, tool calls, flags by type/cause/status, errors), `Budget`, `Corpus`.
- `backlog/queries.py` (L2, read-only SQL): `feed_row(sheet_id)`, `queue_items(run, type, field, cause, vendor)`, `sheet_detail(sheet_id)`, `run_stats(run)`, `sheets_page(run, status, cursor, limit)` (keyset paging on id).
- `backlog/api/app.py` (factory, CORS for the Vite dev server origin only), `routes_runs.py`, `routes_sheets.py`, `routes_queue.py`, `routes_exports.py`: `GET /corpora`, `/runs/{id}`, `/runs/{id}/sheets?status=&cursor=`, `/sheets/{id}`, `/sheets/{id}/trace`, `/queue?run=&type=&field=&cause=&vendor=`, `/budget`, `/exports/{run}/{kind}?include_queued=` (D2). Read-only store connection per request. `backlog serve [--port 8000]` binds **127.0.0.1** only.
- Cause labels (one table in `models.py`, used by the API and copied by name in the web app): perf_header_enclosure "Performance-page header disagrees", printed_zero "Rating printed as 0", nameplate_vs_spec "Nameplate vs spec page", sync_speed "Rated speed = synchronous speed", enclosure_naming "Same enclosure, different code", register_partial "Sheet prints more ratings than the register", other "Other", not_applicable "Doesn't apply to this motor (DC poles)", rounding "Same value, rounded", formatting "Same value, different formatting", partial "One page prints more ratings", unit_kw "Power printed in kW", wrong_branch "Checked with the wrong motor type".
- Docs: TRD §3 (`include_queued`, `/sheets/{id}/pdf` arrives in U4, queue item shape), 07 §1.1 tree (`queries.py`, `sheet_info.py`, `pages.py`), 02 §4.5 (maximo.xlsx).
- Tests (`tests/integration/test_api_read.py`, TestClient on a generated store): every route's shape (validated by the pydantic models); 404s for unknown run/sheet/kind; queue filters (type, field, cause, vendor); **CCPX-like fixture: two contradictions with the same values → one item with other pages [6, 8]**; linked register flag on the item; pattern counts = sheets with the cause / sheets in the run; cursor paging over 3,433 generated rows is stable and complete; exports regenerate after a resolve and `include_queued=1` writes to `with-queued/`; the app refuses to bind to anything but 127.0.0.1; layer test still passes.

### U3. Live events over SSE + notice events `feat(api)` + `feat(runner)` (~1 h 15)
- `backlog/ember.py`: optional `on_call_stats(CallStats{sheet_id, latency_s, outcome: ok|retry|hang|error, wait_s})` callback on the session (as built; never raises) (no request or ledger change; existing tests unchanged). `backlog/runner.py`: computes D12's `notice` events and writes them to the bus. `backlog/events.py`: `NoticeEvent`.
- `backlog/api/sse.py`: `GET /runs/{id}/events?from=n` tails `DATA_DIR/runs/<id>/events.jsonl` (poll the file, new lines pushed as they arrive; as built, each message's id is its line number and `from`/Last-Event-ID resumes after it, because event `t`s tie), enriches each `sheet_done` into a `FeedRow` from the store (D7 chips, D14), heartbeat every 15 s, closes once the file ends on a final `status` (done / paused_budget / failed; a resumed run keeps streaming). Notice kinds as built: slow, rate_limited, retrying, recovered.
- Docs: TRD §3 events row (+ notice), 03 §7 (banner sources), 05 (none: no schema change).
- Tests: a writer appends while a client reads → order kept; reconnect with `from` → no duplicates, nothing missed; `sheet_done` arrives as a FeedRow with the stored trail and D7 chips (one per queued flag; info grouped by type with counts); a retried sheet (two `sheet_done`) gives the same FeedRow twice, keyed by id; heartbeat; stream closes on final status; notice thresholds (p95 > 20 s, back-off > 60 s) with an injected clock; ember request bodies byte-identical with the callback set or not.

### U4. Pages + highlights `feat(api)` (~1 h)
- `backlog/pages.py` (L1, pure on a PDF path): `render(pdf, n, width=1600) -> bytes` (PNG via pypdfium2 + pillow), `boxes(pdf, n, text) -> list[Rect]` (pypdfium2 text search; case- and space-insensitive; numbers matched as whole tokens, so "15" never boxes "1.15"; rects page-relative 0–1).
- `routes_sheets.py`: `GET /sheets/{id}/pages/{n}.png` (cache `DATA_DIR/pages/<sha>/<n>.png`), `GET /sheets/{id}/pages/{n}/boxes?text=`, `GET /sheets/{id}/pdf` (the local file, live only, D15).
- Tests: render cached on the second call (file reused); boxes on generated PDFs (whole-token numbers, case/space, absent → `[]`, never a guessed box); out-of-range page → 404; `/pdf` 404 when the file is missing. Data tests (local): "XPFC" on CCPX18346T p2 and "TEFC" on p6 found; ECS100T2H5EF4 p4 renders.

### U5. Run control + review actions `feat(api)` (~1 h 30)
- `POST /runs/estimate` (D18 cache; same numbers as the CLI's estimate), `POST /register/load` (`{source: dev}` or CSV upload with the four columns; `--sealed` stays CLI-only, no HTTP path), `POST /runs` (in-process `Runner`; **409** with the lock message if another process holds the ledger lock; same refusals as the CLI: dirty tree, frozen files ≠ agent-v4.1, over budget), `POST /runs/{id}/pause`, `/resume` (refused for paused_budget), `POST /flags/{id}/resolve` (accept | other | edit | not_in_doc; resolves the whole queue item, D3; field value updated; states refreshed; exports marked stale).
- Store: `store.resolve_flags(ids, action, value)` (one transaction, one audit row per flag; the single-flag `resolve_flag` stays and calls it).
- Tests: estimate = CLI's estimate on the same corpus (and cached the second time); start refused when locked (409) / dirty / frozen-diff / over budget; resolve on a two-flag item writes two audit rows, flips the field state, leaves other sheets' identical-looking flags alone; skip has no endpoint; CSV upload rejects wrong columns; no route reaches sealed loading; pause/resume transitions and the paused_budget refusal.

### U6. Web scaffold, tokens, adapters `chore(deps)` + `feat(web)` (~2 h)
- `chore(deps)` (web): Vite, React 19, react-router, TypeScript (strict), Tailwind, TanStack Query, @tanstack/react-virtual (3,433 rows), openapi-typescript, ESLint + Prettier, Vitest + Testing Library, MSW, Playwright (Chromium) + @axe-core/playwright. `.nvmrc` = 26; CI `setup-node` 26.
- `feat(web)` per 07 §7: `styles/tokens.css` = mockups README tokens exactly (Inter + JetBrains Mono; ground, surface, border, ink, muted, accent; state colours); `routes.tsx` (/start, /run/:id, /queue, /sheet/:id, /export; no /evidence yet); `AppHeader` (nav, queue count badge, `BudgetMeter`); `DataAdapter` (`getRun, streamEvents, getSheets, getSheet, getQueue, resolveFlag, estimate, startRun, pause, resume, loadRegister, exportUrl, pageUrl, boxes`) with `liveAdapter` (fetch + EventSource) and `replayAdapter` (TRD §6 files; events on a timer at 1× / 20×; write calls throw "read-only"); `types/api.ts` from `npm run gen:api`; `lib/format.ts`; `useKeyboardShortcuts`. CI web job: `npm ci` → eslint → `tsc --noEmit` → vitest → `vite build` → gen:api diff check.
- Tests: both adapters return the same shapes for one fixture run (live via MSW, replay via fixture files); replay timer order and 20× timing (fake timers); format helpers.

### U7. Live run screen `feat(web)` (~2 h)
- `LiveRun.dc.html` layout and copy: title + status pill; replay controls (1× / 20×, replay only) or Pause/Resume (live only); **StatStrip** (Sheets, Spent, Per sheet, From cache, Avg time, Tool calls, In queue "N + M register", Logged not queued "N ⚖ · M image"); sheets table newest first, virtualised, columns Catalog · HP · Volts · Amps · RPM · Eff % · Encl · Agent trail · Cost · Time, queued cells in the queued colour; **AgentTrail** (D7); row → `/sheet/:id`; Errors filter; "retrying" rows; banners (notice events, budget stop, paused); run-summary strip when done (D13).
- Tests: chips from tool_call events in order, replaced by the FeedRow trail at sheet_done; one chip per queued flag and grouped info chips with counts; FeedRow fills value cells + states; a second sheet_done for the same id replaces the row; StatStrip numbers from cost events + `GET /runs/{id}`; budget-stop and slow banners; Errors filter; summary strip on `status: done`.

### U8. Review queue screen `feat(web)` (~2 h 30)
- `ReviewQueue.dc.html`: left list grouped type → cause with counts and **pattern lines** ("{cause label}: N of M sheets"), field filter chips (All · Enclosure · Efficiency / PF · Insulation · …), items "catalog · field"; right: header (catalog, field, sheet description, pages), **PageView** with Page A / Page B tabs (Page B lists every other page of the item, D3) and highlight boxes for the chosen / other value, "open source PDF" (D15); **FlagCard**: values table (Value · Where · Means, Means only for enclosure, D4), Ember's explanation (stored detail), "Kept {chosen}", **register note** (template, D4), **recorded check result** for check_fail (D11); actions Accept (A) · Other (O) · Edit (E, inline input) · Not in document (N) · Skip (→), J/K next/previous; after a resolve the item leaves the list and counts drop; replay: "Replay: read-only" badge, actions disabled; replay sheets without renders show the stored source line + vendor link (03 §5).
- Tests: Page A/B switches image + boxes (and offers both p6 and p8 for the merged item); each shortcut calls the right action, Skip calls nothing; resolve removes the item and updates counts; read-only in replay; no-render fallback; register note text from the template on a CCPX-like fixture; check result shown beside Ember's text on a check_fail fixture (CD1803R-like).

### U9. Sheet detail screen `feat(web)` (~2 h)
- `SheetDetail.dc.html`: breadcrumb (run / sheet), header (catalog, description, vendor, pages, text-layer note from `text_source`: "text layer", "rebuilt from positions (agent-v4.1)", "image only"), cost line (in / cached / out / reasoning tokens, $, s, turns); **Timeline** "What Ember did": per turn, each tool call with a **code caption** from tool + note only ("asked for page 4", "searched 'FLA' → 3 lines", "checked the draft"), its args and result (physics: every check with result and detail from `tool_calls.result`; page: "page 4 of 9 attached"); then "Final answer: 15 fields, N notes, M need a person" and the flags as typed cards (⚖ judgement, 🖼 image with the from_image field list, ⚠ queued types, ⓘ filtered info with label + Ember's original type/cause); **FieldsTable** (Field · Value · Page · State + marks); **PageView** of the page Ember asked for (or the clicked field's page) with boxes; link to the public trace. No prose that claims to be Ember's thinking.
- Tests: timeline order = tool_calls order; captions from tool + note only (snapshot of the caption function); marks per field; clicking a field switches the page; filtered info flag shows its label and Ember's original cause; check results listed with their details.

### U10. Start run + Export screens `feat(web)` (~2 h)
- Start (`Main.dc.html`): corpus cards (D5) + local folder path field; register source (current rows, "Load a CSV instead" → `POST /register/load`); settings collapsed (concurrency, effort read-only D6, trial size); "Before you start" from `/runs/estimate` with "Scanning…" state (D18); Start full / Trial → **confirm dialog** "Yes, start (costs ≈ $X)"; disabled with the reason when over budget, locked (409) or dirty.
- Export (`Export.dc.html`): five downloads (D1), include-queued toggle (D2), Maximo preview (first 10 rows of a clean sheet picked with Bhargavi; read from maximo.csv via the API).
- Tests: Start disabled states with their messages; the confirm dialog is the only path to `startRun`; CSV load success / column error; export links carry `include_queued`; preview rows = maximo.csv's rows for that sheet.

### U11. Replay export + replay build `feat(replay)` (~2 h)
- `backlog/replay.py` (L4) + `backlog replay-export RUN_ID`: TRD §6 files into `web/public/replay/` (git-ignored except a small fixture): `run.json` (+ recorded_at, duration_s), `events.jsonl` (FeedRow-enriched, notice events kept), `sheets/<id>.json` (3,433), `queue.json`, `pages/<id>/<n>.png` + `pages.txt` (only the sheets listed in `replay/pages.txt`, ~40, chosen with Bhargavi; each with `source_url`), `boxes/<id>/<n>.json` (every value the screens highlight on those pages), `lines/<id>.json` (source text line of each queued value for sheets without renders), `traces/<id>.jsonl` (public traces, packet text hashed, demo sheets only). No `evidence.json` (D10). Refuses if a listed sheet has no `source_url`.
- `npm run build:replay`: static build that opens on the Live run in replay at 20×.
- Playwright smoke (Chromium, CI): build from the fixture, open every route, no console errors, keyboard path through the queue (J/K, A disabled in replay), axe with no serious violations. Reports the replay folder size; **over ~100 MB → ask Bhargavi before Phase 4's deploy**.
- Tests (Python): file set and shapes match the API models; events enriched; boxes and lines present for the listed sheets; public traces hash packet text; refusal without source_url.

---

## 3. Bhargavi's checks (no money)
1. Each screen beside its mockup at 1440 px and phone width (side-by-side screenshots in my unit report).
2. On R2: CCPX18346T in the queue as one item with Page A p2 "XPFC" / Page B p6 + p8 "TEFC" boxed and the register note; ECS100T2H5EF4's timeline + page 4; ECS101M0H1DC4's service-factor card.
3. Pick the ~40 replay sheets (`replay/pages.txt`) and the clean sheet for the Export preview (U10/U11).
4. Rough demo recording (~3 min, PRD §11 scenes) at the end.

## 4. Schedule (option A, D19)
U0–U5 (backend, ~6 h) Sunday evening; U6–U11 (web + replay, ~12 h) through Monday midday. Phase 4 starts Monday afternoon instead of Monday morning; Phase 5 (Tue) and Ship (Wed) unchanged. If a unit runs 50% over, I stop and ask with options (07/CLAUDE.md rule 10).

## 5. Done when (spec §5, unchanged)
07 §11 every unit; CI green incl. web jobs; Playwright smoke + axe pass · five screens work on R2 and match their mockups (Bhargavi's check) · replay of R2 plays at 20× locally, resolve disabled · keyboard path through the queue end to end · rough video exists · tag `screens`, push.

## 6. Docs updated by this plan (in the plan commit, with Bhargavi's approval)
- 06 §1: Phase 3 "Sun → Mon Nov 30 midday", Phase 4 "Mon PM" (D19).
- GATES: "Phase 3 plan, Nov 29" entry (decisions D1–D19, schedule A).
- Unit commits carry their own doc fixes (named per unit above): TRD §3/§6, 05, 03 §7, 02 §4.2/§4.5, 07 §1.1, mockups README (notes on D4/D5 differences).

## 7. Open questions
None blocking. Two picks needed later (not now): the ~40 replay sheets (before U11) and the clean Export-preview sheet (before U10).
