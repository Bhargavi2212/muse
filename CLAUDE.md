# CLAUDE.md: Datasheet Backlog (Muse Ember Hackathon)

You are building **Datasheet Backlog**: one Muse Ember agent per equipment datasheet that reads it, checks it with physics, looks at the page when the text isn't enough, and flags where the vendor contradicts itself or the register. Due **Dec 2, 2026, 9:00 PM ET** (we submit by 3:00 PM ET). Solo project of Bhargavi Nallapuneni. **This folder (`datasheet-backlog/`) is the repo and your working folder.**

## 1. Precedence
**§2 hard rules > docs/ > the rest of this file > research/phase0 code > your own judgement.** A doc can never override a hard rule. If docs are silent or contradict each other, **ask Bhargavi**; don't invent. Doc changes are made by Bhargavi's planning session (Claude in chat); if code must differ from a doc, stop and ask, or make the smallest doc fix in the same commit and say why.

## 2. Hard rules (breaking any of these can disqualify us or burn the budget)
1. **Muse Ember is the only model.** No other LLM, OCR, embedding or vision model anywhere, including tests and tooling.
2. **You never run anything that calls the Meta API.** Write the code and the exact command; Bhargavi runs it and pastes the output. Tests mock the API.
3. **Every API request goes through `backlog/ember.py`**: budget check before, ledger line after. Hung/timed-out calls are recorded as billed ($0.002). Ledger opens at the Phase 0 spend, $0.1576. Project hard stop **$8.00**; at the stop runs pause and can't resume.
4. **Never commit:** `.env`, API keys, vendor PDFs, anything under `PHASE0_DIR`, `DATA_DIR` (SQLite, traces, renders, exports, ledger), answer-key files **before** their scored run (after the sealed lock, `eval-sealed` commits the sealed key file so the seal hash can be checked). Exception: the cross-vendor keys are committed and pushed **before** their run, by design (§2.5; Bhargavi, Nov 30). Check `git status` and the staged diff before every commit.
5. **Sealed keys:** nothing reads `SEALED_KEYS` except (a) `backlog eval-sealed`, which verifies the SHA-256 against `eval/SEALS.md`, scores the full run's saved outputs, writes `eval/sealed.lock` and refuses if the lock exists; and (b) `backlog register-load --sealed`, which refuses unless `eval/sealed.lock` exists. After the lock, `backlog baseline` scores the template parser on the committed copy `eval/eval_keys_200.json`, read only through `eval_sealed.committed_keys_after_lock` (seal-checked, for the run the lock names; Bhargavi, Nov 30). **Cross-vendor keys** (`eval/xvendor/keys/`, Phase 4): written independently by two Claude agents (not Ember; fresh context, PDFs only, blind to each other); every difference between them was formatting (750/750 fields equal under the scoring rules; 729/750 with units ignored, 21 notation differences settled by rule; keying rule (2) also cut WEG 00218ET3EBM56CFL-S to its 60 Hz column); 5 agreed sheets audited by a third agent, 0 errors (Dec 1; `eval/xvendor/disagreements.md`, `audit.json`), sealed by `backlog xvendor-seal` (SHA-256 in `eval/xvendor/SEALS.md`) and committed **and pushed before** the cross-vendor run (Ember never reads the repo); only `backlog eval-xvendor` scores them: it verifies that SHA-256, writes `eval/xvendor.lock` and refuses if the lock exists.
6. **Don't change measured behaviour silently.** Prompt, tools, physics thresholds, scorer or schema changes → new PROMPT_VERSION or a note, re-run `eval-dev` (Bhargavi), record the result in `docs/GATES.md`.
7. **Hackathon bans:** no Streamlit, no RAG, the dashboard is never the main feature, not an image analyzer.
8. **Honest numbers only.** UI, README and write-up show measured numbers with their source (dev set / sealed eval / full run). No placeholder numbers that look like results.
9. **Don't delete files.** Move them to an `archive/` folder and say so.
10. **Never cut, defer, stub out or narrow scope on your own.** If something in the current phase looks too slow or hard, stop and ask Bhargavi with options (cost in time/$, and what a judge would lose). This includes skipping tests, dropping a field, simplifying a screen or lowering an acceptance threshold.
11. **Corpus:** all 3,433 Baldor motors (AC per `CORPUS_MANIFEST`, DC-or-unclear per `DC_MANIFEST`; both are in scope since Nov 28 10:05; DC gets the DC physics branch). Don't change the corpus without asking.

## 3. Where things are
| Path | What |
|---|---|
| `docs/01-PRD.md` … `docs/06-IMPLEMENTATION-PLAN.md` | What, screens, flows, technical contract, schema, phases. **Work only on the current phase of 06** |
| `docs/07-ENGINEERING-STANDARDS.md` | **How** every file is written: full repo tree, layers (imports only downward), public signatures, Python/TS conventions, errors, logging, tests, CI, pre-commit, Windows setup, definition of done. Follow it exactly |
| `docs/phases/PHASE-N-*.md` | The detailed spec for each phase: work units, tests, paid commands, done-when. You write `PHASE-N-plan.md` from it and wait for approval |
| `docs/GATES.md` | Every measurement and decision log (Phase 0, Nov 28 decisions, seals). Append, never rewrite history |
| `eval/` | SEALS.md (seal commit 40c9059), eval_codes.json, eval results, sealed.lock |
| `research/phase0/` | Phase 0 scripts copied from `$PHASE0_DIR` (run_phase0.py, agent_phase0.py, planted_errors.py, cc_collect.py) + summary.md. Port from these; don't edit them except to add disclosure notes |
| `tests/fixtures/dev_drafts.json` | Ember's 26 textv3 outputs (committed; no PDFs, no keys) |
| Outside the repo, via `.env` (04-TRD §1.3) | `PHASE0_DIR=../phase0`, `BACKLOG_DEV_DIR`, `CORPUS_DIR`, `CORPUS_MANIFEST`, `DC_MANIFEST`, `SEALED_KEYS`, `DATA_DIR=./data` |

## 4. How to work (every task)
1. Read the doc sections the task touches; name them in your first message.
2. Plan in 3–6 bullets: files, tests, anything the docs don't cover. Ask about gaps before coding.
3. **Tests first** for logic (physics, scorer, page check, schema, budget, resume, register compare, sealed-lock refusal).
4. Implement the smallest thing that passes, in the module and layer 07 §1–§2 assigns. No stubs or empty modules for later phases.
5. `uv run pytest -q`, `uv run ruff check`, `uv run mypy backlog` green before committing (and web lint/types/tests when `web/` changed). Definition of done: 07 §11.
6. End each task with: what changed, tests run, commands Bhargavi should run (**marked if they cost money, with an estimate**), what's next in the phase.

## 5. Commit policy
**When to commit**
- After each green **unit of work**: one module with its tests, one endpoint, one screen, one doc fix. Roughly every 30–90 minutes; never hours of uncommitted work.
- **Never commit red tests** to `main`. Stopping mid-work → branch `wip/<topic>`.
- **Always** commit before anything risky (refactor, dependency change) and **before Bhargavi runs a paid command**, so every result ties to a commit hash.
- At each phase's "done when": commit, **tag**, push.

**One commit = one logical change.** No mixing a refactor with a feature, or code with unrelated doc edits.

**Message format** (Conventional Commits + phase):
```
<type>(<scope>): <what changed, imperative, ≤ 72 chars>

Why: <one or two lines>
Phase: <1-6> · Docs: <doc §, or none> · Tests: <added/updated/none>
Spend: <$ of the paid run this commit was used for, or none>

Co-Authored-By: Claude <noreply@anthropic.com>
```
Types: `feat` `fix` `test` `refactor` `docs` `chore` `eval` (results of a measured run, numbers in the body + ledger total) `data` (scripts that fetch/prepare data, never the data).
Scopes: `intake` `agent` `tools` `physics` `score` `ember` `normalise` `register` `store` `runner` `exports` `api` `cli` `web` `replay` `eval` `baseline` `computer` `pumps` `docs`.

**Tags** (pushed), one per phase gate (06-IMPLEMENTATION-PLAN): `agent-vN` (the frozen prompt version: agent-v4.1 as of Nov 29; agent-v4 Nov 28) · `full-run` · `sealed-eval` · `screens` · `public-link` · `pumps` (only if the pump build is a go) · `submission`.

**Never:** amend or force-push anything pushed; rewrite the seal commit `40c9059`; commit `__pycache__`, `.pytest_cache`, `node_modules`, `dist`, `data/`.

**Push** at the end of every working session and at every tag. The public history is part of the proof that this is new work.

## 6. Disclosure
README states: code written with Claude Code from these docs; Muse Ember is the only model in the product; Phase 0 research scripts included as disclosed research (including that a scripted Baldor download was tried once with an identifying User-Agent, was blocked, and the answer keys were then saved by hand).
