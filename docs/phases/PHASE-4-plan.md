# Phase 4 plan: Proof + public link (rev 2, for Bhargavi's approval)

Spec: `PHASE-4-proof-and-link.md` (U1–U9 + U6b; review decisions in its §7, Nov 30). One unit per commit, tests first, independent review, report; stop and ask at 50% over. Paid commands go to Bhargavi with the exact text; nothing runs unattended overnight; checkpoint **Tue 6 PM ET**. `public-link` is tagged only after `screens`.

Done before U1: full-history secret scan (gitleaks over all 90 commits): **clean** (GATES). Bhargavi makes the repo public, then U1.

## Units (order: U1, U2 tonight; then U3, U4, U9, U5, U7 while keys are written; U6 after the seal; U6b; U8 last)

### U1. Deploy the replay site (~1.5 h)
- Files: `.github/workflows/pages.yml` (push to main + manual: `npm ci`, `npm run build:replay`, upload-pages-artifact, deploy-pages); `web/vite.config.ts` (`base: '/muse/'` in replay mode); `.gitignore` (stop ignoring `web/public/replay/`); `web/public/replay/` committed (R2, 64 MB); a size check in CI (Python test: every replay file < 1 MB, total < 150 MB); `README.md` (public link at the top).
- Layer: deploy only.
- Tests: size check; Playwright smoke runs against the `base` build; a CI build job for Pages.
- Check (Bhargavi, phone): opens, plays at 20×, CCPX18346T Page A/B, resolve disabled.
- Ask if: a Pages limit or the repo setting blocks it (fallback Vercel).

### U2. Cross-vendor corpus, key templates, seal, Start card (~2.5 h)
- Files: `backlog/corpus.py` (L1: layout fingerprint for AD template / WEG / TECO + motor test, brand from the folder/text, `draw_keyed(seed=20261130)`: all WEG, all TECO, 3 per AD brand); `backlog/sheet_info.py` (L1: vendor URL from the Common Crawl index we fetched from); `eval/xvendor/manifest.csv` (code, brand, layout, path under PHASE0_DIR, url, keyed); `backlog/evals.py` (L4: `key_template`, `seal`); `commands.py`/`cli.py` (`xvendor-list`, `xvendor-templates`, `xvendor-seal`); `config.py` + `api/routes_runs.py` (corpus `xvendor` on /corpora, Start card).
- Key file: `{code, brand, layout, url, fields: {field: {value: "", not_printed: false, label_pages: [..]}}}`. Seal: refuses an empty value without `not_printed`; SHA-256 over canonical JSON sorted by code; writes `eval/xvendor/SEALS.md`; one seal only.
- Steps with Bhargavi: `xvendor-list` writes the manifest → committed and shown **before keying** (stop if an AD brand has < 3, or counts are far from 66/26/8) → `xvendor-templates` → she keys → `xvendor-seal` → she commits **and pushes** keys + SEALS.md before the run.
- Tests: fingerprints on fixture texts; deterministic draw; templates carry no values and correct label pages; seal refusals and a stable hash; /corpora lists xvendor.
- $0.

### U3. Pattern action (~3 h)
- Files: `store_schema.py` (audit `bulk_id`, action `undo`; migration with backup), `store.py` (`resolve_pattern`, `undo_bulk`: one `undo` row per flag, before/after, same bulk_id), `api/routes_control.py` (`POST /patterns/resolve`, `/patterns/undo`), `models.py`, web pattern line + confirm (count + 3 examples) + "applied to N · Undo"; replay disabled. Docs 02 §4.3, 03 §2, TRD §3 (05 already updated).
- Tests: audit rows = flags; undo exact + undo rows; resolved untouched; re-apply after undo; replay disabled; API end to end.

### U4. Revisions (~2 h)
- Files: `register.py` (L4: rows from a run's accepted/resolved values, source `run:<run_id>`), `commands.py`/`cli.py` (`register-load run <id>`), FlagCard "Before (approved <date>) → After (new sheet, page N)"; `queue_view` joins runs for the date. Docs TRD §2.6, 03 (05 already updated).
- Paid (Bhargavi), the "after" run with the same prompt as R2: copy the 14 hand-saved PDFs ($0), then run them:
  ```
  New-Item -ItemType Directory -Force D:\Hackathons\muse\datasheet-backlog\data\revisions-14
  foreach ($c in 'AFM3529','CCPX18346T','CDRX28324T','CECP2332T','CECP4402T-4','CEM3207T-G','CEWDM3546-H','CFSSP5M3615T-E-G','CTM1763T','CXT31004T-5','ECS100T2H5EF4','ECS101M0H1DC4','EJMM3212T-5','M1711T') { Copy-Item "D:\Hackathons\muse\phase0\data\$c.pdf" D:\Hackathons\muse\datasheet-backlog\data\revisions-14\ }
  uv run backlog run --folder D:\Hackathons\muse\datasheet-backlog\data\revisions-14
  ```
  (≈ $0.02; prints the estimate and asks first). Then $0: `uv run backlog register-load run full-42060e7` and `uv run backlog register-compare <the new run id>`.
- Tests: accepted/resolved values only; `run:<id>` stored, wording rendered; unchanged fields silent.

### U9. F12: Ember explains each register mismatch (~2.5 h)
- Files: `prompt.py` (L1: explain-v1 text + strict schema with the enum; text hash), `agent.py` (L3: `explain_mismatch` via `ember.py`, effort minimal), `store_schema.py`/`store.py` (flag columns `explain_reason`, `explain_text`, `explain_page`, `explain_verified`), `commands.py`/`cli.py` (`explain-mismatches --run`, hard stop $0.25 checked before each call), FlagCard "Why they differ: … (page N)" / "unverified", replay export. Docs: 01 F12, 02 §4.3, TRD §2.7 (exact text) + CLI table, 05 (flag columns).
- Tests: only register_mismatch flags called (fake_ember); page check → unverified; enum enforced; $0.25 stop; replay shows stored text, no calls.
- Paid (Bhargavi): `uv run backlog explain-mismatches --run full-42060e7` (62 flags, ≈ $0.10–0.15), then the same on the revisions run; then `uv run backlog replay-export full-42060e7`.

### U5. Baseline parser (~2 h)
- Files: `backlog/baseline.py` (L4 per 07 §2), `commands.py`/`cli.py` (`backlog baseline`), `eval/baseline_results.md`, `eval/baseline/<code>.json` per scored sheet. Packets rebuilt from the PDFs with the frozen v4.1 intake; each PDF's SHA-256 must equal the stored sheet's (stop and ask if any differs). Reports the 0s it can't do. Built with Claude Code (README discloses).
- Tests: parser on fixture packets; hash mismatch stops; per-sheet files; the 0s computed.

### U7. Flag-precision sample (~1.5 h)
- Files: `evals.py` (`flag-sample`: 30 flags, seed 20261128, simple random over all queued flags of full-42060e7 after filters, any status; `--score` per flag and per cause), `eval/flag_sample.csv` + `.md`, renders for those sheets (≤ 75 rule).
- Tests: deterministic; the draw doesn't change after resolving; scores from a marked CSV.

### U6. Cross-vendor run + eval (Tue, after keys are pushed; ~1.5 h)
- Files: `evals.py` (`eval-xvendor`: verifies SEALS.md SHA-256, writes `eval/xvendor.lock`, refuses a second score; per layout strict accuracy, n, cost, pages per sheet, flags by type), `eval/xvendor_results.md`; WEG demo card picked (must have a vendor URL).
- Paid (Bhargavi): `uv run backlog run --corpus xvendor` (~100, ≈ $0.15–0.40; stop if the estimate passes $0.60), then `uv run backlog eval-xvendor --run <id>`.
- Tests: hash mismatch refused; lock refuses a second score; per-layout numbers from fixture keys.

### U6b. Multi-run replay (~2 h)
- Files: `backlog/replay.py` (`runs/<run_id>/` + `index.json`, evidence.json at top), `replayAdapter.ts` (run from index/URL), header run switch, Playwright opens both runs. Docs: TRD §6 (already updated), 02 §5 (already).
- Tests: Python file layout; adapter loads only the chosen run; deep links carry the run; size check still passes.

### U8. Evidence screen + evidence.json (~3 h)
- Files: `backlog/evidence.py` (L4: reads committed eval files only; every number with its source path), `GET /evidence`, `screens/Evidence.tsx`, run-summary link (live + replay), `eval/ablations.md` (from research/phase0 with a source note), replay `evidence.json`; redeploy U1.
- Content per 02 §4.6 / TRD §3: dev (3-run variance), sealed (+ key SHA-256 + first commit link), flags by type, cross-vendor per layout, baseline vs agent + CCPX18346T and WEG side by side, flag precision (per flag, per cause, page links), physics tests incl. 0/23, cost from the ledger (total, per sheet, per 1,000 sheets, cached share, tokens by type). Usage screenshot: Phase 6.
- Tests: every number has an existing source file; a missing source fails the build; the screen renders from a fixture.

## Estimate
U1 1.5 · U2 2.5 · U3 3 · U4 2 · U9 2.5 · U5 2 · U7 1.5 · U6 1.5 · U6b 2 · U8 3 = **≈ 21.5 h** of build, plus Bhargavi's keying and checks in parallel. At the Tue 6 PM checkpoint, whatever is not done comes back to Bhargavi with options; nothing is cut here.

## Paid runs in this phase (all by Bhargavi)
Revisions re-run ≈ $0.02 · F12 ≈ $0.10–0.15 (stop $0.25) · cross-vendor ≈ $0.15–0.40 (ask above $0.60). Ledger ≈ $5.27 → ≈ $5.55–5.85 after; $8 stop.
