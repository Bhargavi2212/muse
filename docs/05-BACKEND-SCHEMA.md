# Datasheet Backlog: Backend Schema v2

Doc 5 of 7 · aligned with 01-PRD v3.1, 02-UI/UX v2.1, 03-APP-FLOW v2, 04-TRD v2, 06-IMPLEMENTATION-PLAN v2 · Nov 28, 2026
SQLite tables, the files written next to the database, and the invariants tests must check. Rules for code: `../CLAUDE.md`.

---

## 1. Tables (SQLite, WAL mode)
```
runs(id PK, started_at, finished_at, corpus, prompt_version, effort, commit_hash,
     status[running|paused|paused_budget|done|failed], n_found, n_sheets, est_usd, spent_usd, commits JSON)

sheets(id PK, run_id FK, sha256, path, vendor, catalog_file, catalog_extracted, pages, has_text,
       explosion_proof BOOL NULL, motor_type[AC|DC|unknown], motor_type_source[ember|manifest],
       status[queued|running|retrying|done|error|unsupported|duplicate],
       turns, n_tool_calls, input_tokens, cached_tokens, output_tokens, reasoning_tokens,
       cost_usd, seconds, error, finished_at, final_json, ember_commit,
       description NULL, text_source[layout|rebuilt|image_only] NULL, source_url NULL,   -- Phase 3 backfill ($0)
       UNIQUE(run_id, sha256))

fields(sheet_id FK, field, value_raw, value_norm, unit, page, state[accepted|flagged|blank],
       from_image BOOL, judgement BOOL, register_value NULL, page_check BOOL NULL,
       PRIMARY KEY(sheet_id, field))

flags(id PK, sheet_id FK, field,
      type[contradiction|register_mismatch|check_fail|judgement|image_read|expected_variation],
      cause[perf_header_enclosure|printed_zero|nameplate_vs_spec|sync_speed|enclosure_naming|register_partial|other|
            not_applicable|rounding|formatting|partial|unit_kw|wrong_branch],
      detail, chosen_value, chosen_page, other_value, other_page, source[ember|code],
      status[open|accepted|other|edited|not_in_doc|info],
      resolved_at, value_before, value_after,
      explain_reason[sheet_revision|register_entry_error|different_rating_printed|unit_or_format|unclear],
      explain_text, explain_page, explain_verified, explain_version)   -- F12 (Phase 4 U9, TRD §2.7): register_mismatch only, NULL until `explain-mismatches`; explain_verified = the cited page prints the sheet value; explain_version = `explain-v1:<sha12>` (a run explained with another can't resume); an older store gets the columns on open (backup first)

tool_calls(id PK, sheet_id FK, turn, tool, args JSON, result JSON, note, ms)

api_calls(id PK, run_id FK NULL, sheet_id FK NULL, purpose[agent|register_explain|other], turn, ts,
          http_status, usage JSON, cost_usd, assumed_billed BOOL, trace_ref)

register(catalog, field, value, source, PRIMARY KEY(catalog, field, source))   -- source `run:<run_id>` (Phase 4 U4) = a run's accepted values; it joins runs for the date and the UI shows "approved in run <id> on <date>"; source `approved:<date> (<check run id>)` (Phase 4 U11) = a value a person took or typed in "Check a new datasheet"; it overrides the older rows of your records for the same catalog and field (the newest approval wins; the older rows are kept, the change is in `audit`)

audit(id PK, ts, flag_id FK, action[accept|other|edit|not_in_doc|undo], before, after, bulk_id NULL)   -- Phase 4 U3: a pattern action writes one row per flag with one bulk_id; undoing it writes one `undo` row per flag reverted (before/after filled) with the same bulk_id
```
- `sheets.final_json` = Ember's final answer as returned (re-derivation and the sealed eval score from it); `sheets.ember_commit` = the commit that made that sheet's Ember calls; `runs.commits` = {ember: {commit: sheets}, rederived: {commit, at}} (Bhargavi, Nov 28: a resume at a new commit re-derives every done sheet with that commit's code, $0, and both are shown in status, report.md and sealed_results.md).
- `runs.commit_hash` = the git commit the run used (Phase 2 plan Q4: sealed.lock and the frozen-file check need it). `failed` = the run stopped on a run-level error (rejected key, store error, unrecoverable config; plan Q18).
- Flag filters (Bhargavi, Nov 29; `flag_filters.py`): an Ember flag that is only formatting, rounding, a partial rating, a DC motor's 0/00 poles (not_applicable), a kW rating whose power balance passes in kW (unit_kw) or a DC-branch pass (wrong_branch) is stored with that cause and status `info`, its detail starting `[filter <cause>; Ember: <type>/<cause>]`. Ember's answer (`sheets.final_json`) is never changed. A store made before these causes has its flags table rebuilt once (backup in DATA_DIR/archive/).
- `flags.status = info` for every flag that never enters the queue: judgement, image_read, expected_variation, code-made register_partial flags (TRD §2.5 rule 1b), and code-made enclosure naming differences (cause `enclosure_naming`).
- `fields.state`: flagged if a queued flag (contradiction, register_mismatch, check_fail) is open on that field; blank if value ""; else accepted.
- "Ember's note" on Sheet detail = the `detail` of that field's flags (no separate column).
- `description` / `text_source` / `source_url` (Phase 3 plan D15): filled by `backlog backfill-sheet-info <run_id>` ($0): the packet's header line (else Phase 0's catalog page description), which intake path made the packet (Phase 0 layout, agent-v4.1 rebuilt from positions, or no text), and the vendor URL the PDF was archived from (Phase 0's Common Crawl index). A store made before them gains the three columns once (backup in DATA_DIR/archive/).
- `catalog_file` = PDF file name stem; `catalog_extracted` = Ember's catalog_number, normalised. Register matching uses `catalog_extracted`.

## 2. Files next to the database (`DATA_DIR`, git-ignored)
| Path | What |
|---|---|
| `backlog.sqlite` | The tables above |
| `traces/<run_id>/<sheet_sha>.jsonl` | Full request/response bodies for that sheet (keys removed). Local only |
| `pages/<sheet_sha>/<n>.png` | Page renders (pypdfium2), made on demand, cached |
| `exports/<run_id>/` | register.csv/.xlsx, maximo.csv/.xlsx (xlsx: ALNVALUE as text cells, for Excel; Bhargavi Nov 29), queue.csv, report.md, trace.jsonl (public trace: packet text hashed) |
| `ledger.jsonl` | Project-wide spend, one line per API call; first line = Phase 0 opening balance $0.1576 |

In the repo (committed): `eval/SEALS.md`, `eval/eval_codes.json`, `eval/dev_<commit>.md`, `eval/sealed_results.md`, `eval/sealed.lock` (after the sealed run).

## 3. Invariants (tested)
- Every API call of the product, eval-dev included (eval-dev creates a run row with corpus=dev), goes through `ember.py`, which writes one `api_calls` row and one ledger line with the same cost.
- `sum(ledger) == 0.1576 + sum(api_calls.cost_usd)`; for each run, `runs.spent_usd == sum(api_calls.cost_usd where run_id = run)`.
- `sheets.status = unsupported` only for a PDF in a folder run that is not a motor datasheet (DC motors are supported).
- A later copy of a PDF already in the run (same sha256) gets **no row** (UNIQUE(run_id, sha256)): it is counted in `runs.n_found` but not `n_sheets`, and listed by the CLI. The `duplicate` status is kept in the enum but unused (Phase 2 plan Q20).
- Every sheet with status=done has 15 `fields` rows.
- `fields.state = flagged` ⇔ an open queued flag exists for that field.
- Resolving a flag writes exactly one `audit` row; undoing a resolution writes exactly one `undo` row; every flag status change has an audit row. Skip writes none.
- No `register` row with source "sealed" exists unless `eval/sealed.lock` exists.
