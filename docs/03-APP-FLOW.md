# Datasheet Backlog: App Flow v2

Doc 3 of 7 · aligned with 01-PRD v3.1, 02-UI/UX v2.1, 04-TRD v2, 05-BACKEND-SCHEMA v2, 06-IMPLEMENTATION-PLAN v2 · Nov 28, 2026
How a run, a review, the evals and a replay move through the system. Screens: 02-UIUX. Architecture and contracts: 04-TRD. Rules for code: `../CLAUDE.md`.

---

## 1. Run lifecycle
```
Start run (UI or CLI: backlog run --corpus baldor | --folder <path> [--trial N])
  → intake (per PDF):
        sha256 → duplicate in this run? → status=duplicate, skipped
        fallback motor type from the manifests (AC / unknown; Ember's motor_type wins after the agent, TRD §2.3); DC gets the DC physics branch (GATES Nov 28 10:05)
        text-layer PDFs with no HP/kW and no RPM in their first 3 pages → unsupported (scans without text are never rejected: Ember reads their pages)
        page count, text layer yes/no, packet text (layout mode, every page)
  → estimate: n_sheets (all motor PDFs) × $0.0014 × 1.10 (agent-v4.1 corpus re-trial measured $0.00139, rounded up) (10% margin for image pages and retries) → refuse if > budget left
  → create run row (status=running, prompt_version=agent-v4.1, effort=minimal)
  → worker pool (async, concurrency 32), per sheet:
        agent loop (04-TRD §2): every tool call is stored and emitted as SSE `tool_call`
        → normalise (04-TRD §2.5) → register compare (only register rows this run may see, §4)
        → store fields + flags → SSE `sheet_done`
        budget check before every API call; at the $8 project stop → run status=paused_budget (final; no resume)
  → run done: summary (counts by status, flags by type and cause, cost, cached share) → exports available
Pause button → status=paused (workers finish their current sheet). Resume → status=running.
Crash or Ctrl-C → `backlog run --resume <run_id>`: sheets with status=done|unsupported|duplicate are skipped (unsupported now means only: a PDF in a folder run that is not a motor datasheet); running/retrying/error are redone.
```

## 2. Review flow
Queue = flags with type ∈ {contradiction, register_mismatch, check_fail} and status=open.
User picks: **Accept Ember's value** · **Use the other value** · **Edit** · **Not in document** → flag status (accepted | other | edited | not_in_doc) + field value updated → exactly one audit row → exports reflect it.
**Skip** only moves to the next flag (no status change, no audit row).
**Pattern action** (Phase 4 U3): Accept for every open card of one pattern (type + cause; a card belongs to its first flag's cause, as the queue files it) in one transaction → one audit row per flag, all with one `bulk_id`. **Undo** of it → each of those flags back to open with the field's earlier value, one `undo` audit row per flag (same `bulk_id`); refused if already undone, or if anything touched one of its fields since (a flag of it changed, another card on that sheet + field reviewed, or the field's value differs); the queue then shows the line without Undo.
**Use the other value** is disabled (shown greyed, hover reason "no second value on the sheet") for a check_fail flag with no second value: it would only write a blank, which Not in document already does.
Flags that never enter the queue (judgement, image_read, expected_variation, and code-only enclosure naming differences) are stored with status `info` and shown on Sheet detail.

## 3. Evaluation flows
```
eval-dev:     run (agent-v4.1; dev packets identical to agent-v4) on the 26 dev PDFs → score against the 26 dev keys (strict scorer + page check)
              → eval/dev_<commit>.md (summary table, per-field table, EVERY queued flag listed, cost) → commit as eval(...)
full run:     run on corpus baldor (3,433 motors, AC + DC, includes all 200 sealed motors) with the frozen prompt tag (agent-v4.1 as of Nov 29)
eval-sealed:  needs the full run's run_id → verifies SHA-256 of keys + codes (eval/SEALS.md) → selects the 200 sealed
              sheets from that run (no new Ember calls, $0) → strict score → eval/sealed_results.md + eval/sealed.lock
              → refuses forever after the lock exists
register-load --sealed: refuses unless eval/sealed.lock exists → loads the 200 sealed keys as register rows
              → `backlog register-compare <run_id>` re-runs the compare (code only, $0) on the full run
```

## 4. Register (what a run may compare against)
- Register rows come from vendor-database answer keys, loaded by `backlog register-load` (04-TRD §2.6).
- **Revisions** (Phase 4 U4): `register-load run <old run>` makes the old run's accepted values a register (source `run:<id>`); `register-compare <new run> --source run:<id>` compares a new run of the same sheets against it. Unchanged fields make nothing (rule 1); a changed one is a register_mismatch card that reads "Before (approved <date>) → After (new sheet, page N)", the before row first.
- Always available: the 26 dev keys. After the sealed lock: the 200 sealed keys. Nothing else exists (Baldor blocks scripted access; the 226 were saved by hand).
- Matching: register `catalog` = the sheet's extracted `catalog_number` (normalised: upper-case, spaces removed). Corpus PDFs are named `<catalog>.pdf`, so a mismatch between file name and extracted catalog number is itself logged.
- A sheet with no register row gets no register_mismatch flags (it is not an error).

### 4.1 Check a new datasheet (Phase 4 U11, live app only)
"Check a new datasheet" (Review queue header, Start) → choose one PDF (checked: PDF, ≤ 20 MB, before anything is sent) → the panel shows the file, its pages, your records and the estimate → **Check it** (costs money: ≈ $0.004 for the sheet and one explanation, + ≈ $0.002 per further difference) = a 1-sheet run `check-<commit>-<file id>` of `DATA_DIR/uploads/<file id>/` (same agent, prompt, store, ledger and budget as any run; the runner's register compare) → once done, Ember's reason for each difference (F12 explain-v1, one call each) → the result `/check/<run id>`: one card per difference ("Your records: 96 · This sheet: 90 (page 2)", Ember's reason, the page) with **Keep mine** (one audit row, register unchanged) · **Take the new value** / **Type the right value** (one audit row + one register row, source `approved:<date> (<run id>)`); the sheet's own warnings below; matching ratings folded. The check run's export carries the choice and its audit row. Your records are shown as one set: the two Baldor database copies (the 26 dev motors and the 200 sealed ones, both already loaded) = "Baldor product database copy (226 motors, saved Nov 26)"; values approved here are part of your records for later runs.

## 5. Replay flow
`backlog replay-export <run_id>` → `web/public/replay/` (format in 04-TRD §6) + page PNGs for the demo/evidence sheets (~40, listed in `replay/pages.txt`) → static build → deployed.
The frontend uses a **ReplayAdapter** (reads the JSON, plays `events.jsonl` on a timer, 1× or 20×) instead of the **LiveAdapter** (FastAPI + SSE). Same components and shapes for both.
In replay, queued flags on sheets without page renders show the source line from the text (`search_document`-style snippet) and a link to the vendor's PDF instead of the page.

## 6. Screen flow (02-UIUX §3)
```
Start run ──Start──▶ Live run ──run done──▶ Review queue ⇄ Sheet detail ──▶ Export
    │                   │ click row ──▶ Sheet detail (side panel)
    │                   ├ Pause ──▶ paused ──Resume──▶ Live run
    │                   └ $8 stop ──▶ "Budget stop reached" (final)
    └ estimate > budget left ──▶ Start disabled, message with the numbers
Run summary ──▶ Evidence (judges)
Replay site: opens on Live run playing the recorded run; every other screen reads the recorded data.
```

## 7. Error and edge flows
| Situation | What happens | What the user sees |
|---|---|---|
| Meta API call > 90 s | Retry once (sheet status=retrying); two hangs → status=error, retried at the end of the run; every hang recorded as billed | Row shows "retrying"; banner if p95 latency > 20 s (the last 50 calls; `notice` events from ember's per-call stats, Phase 3 plan D12) |
| 429 / 5xx | Back off with Retry-After | Banner only if it lasts > 1 min (retries with no successful call in between; `notice` rate_limited, cleared by `recovered`) |
| No final answer after the turn limit | status=error, trace kept | Row ⚠ "no answer", in the Errors filter |
| No text layer | Agent gets an empty packet + page count; it uses get_page_image | Sheet detail: "text layer: none" |
| Duplicate PDF | skipped; counted (runs.n_found − n_sheets) and listed by the CLI, no sheet row (05: UNIQUE(run_id, sha256)) | Start screen: "N duplicates skipped" |
| DC / unclear motor (manifest fallback; Ember's motor_type decides) | Runs with the DC physics branch when the final type is DC; Maximo class MOTOR-DC | Start screen: "N DC / unclear (DC checks)" |
| $8 budget stop | status=paused_budget, nothing lost, no resume | Amber bar at the $8 line; "Budget stop reached" |
| Extracted catalog ≠ file name | Logged on the sheet; register match uses the extracted value | Sheet detail note |
