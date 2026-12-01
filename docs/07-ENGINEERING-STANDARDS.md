# Datasheet Backlog: Engineering Standards v1

Doc 7 · aligned with 01–06 · Nov 28, 2026 · applies to every line of code in this repo
Why this doc exists: the other docs say *what* to build; this one fixes *how*, so 5 days of AI-written code reads like one careful engineer wrote it. Judges read the repo. Rules for the coding agent: `../CLAUDE.md` (its hard rules win over this doc).

---

## 1. Workspace and repo
```
D:\Hackathons\muse\                      workspace (not a repo)
├─ CLAUDE.md                             pointer: work inside datasheet-backlog/
├─ datasheet-backlog\                    THE REPO (public)
├─ phase0\                               research data: PDFs, keys, sealed keys, runs (never committed)
└─ docs-private\                         competitor scan, superseded docs (never committed)
```

### 1.1 Full repo tree (target at submission; create each part in the phase that builds it, never as empty stubs)
```
datasheet-backlog/
├─ README.md                    what it does + for whom (first line), results with sources, demo + replay links, how to run, honest limits, disclosure
├─ CLAUDE.md                    rules for the coding agent
├─ LICENSE                      MIT
├─ pyproject.toml               package, deps, ruff, mypy, pytest config
├─ uv.lock                      pinned Python deps (committed)
├─ .python-version              3.12 (matches the machine: 3.12.7)
├─ .env.example                 every variable, no values
├─ .gitignore  .gitattributes  .pre-commit-config.yaml  .editorconfig
├─ .github/workflows/ci.yml     backend: lint, types, tests · web: lint, types, tests, build, replay smoke (Playwright + axe) · secret scan
├─ .github/workflows/pages.yml  Phase 4 U1: after a green ci run on main (or by hand), builds the replay site (base /<repo>/) and deploys it to GitHub Pages
├─ replay/pages.txt             the demo sheets that get page renders in the public replay (Bhargavi)
├─ backlog/                     Python package (layers in §2)
│  ├─ __init__.py  __main__.py
│  ├─ config.py                 Settings (paths from .env, prices, budget, limits, PROMPT_VERSION)
│  ├─ errors.py                 exception hierarchy (§4)
│  ├─ models.py                 shared types: FieldValue, Flag, ToolCall, SheetResult, ApiCallRow (dataclasses / TypedDict) + pydantic API models
│  ├─ logging_setup.py          JSON-lines file log + readable console (§5)
│  ├─ physics.py                pure checks, AC + DC branches
│  ├─ score.py                  strict scorer + page check
│  ├─ normalise.py              units, enclosure family, explosion-proof, motor type resolution
│  ├─ intake.py                 hashing, dedupe, text layer, packet_text, page PDF, manifests (frozen at agent-v4.1)
│  ├─ corpus.py                 corpora, folder runs, motor-word test, duplicates, trial selection (L1; Phase 2 U3)
│  ├─ sheet_info.py             description, text path, source URL for the screens (L1; Phase 3 U1)
│  ├─ pages.py                  page PNG renders and highlight boxes (pypdfium2; L1; Phase 3 U4)
│  ├─ ember.py                  the only HTTP client to Meta: budget, retry, ledger, traces
│  ├─ store.py                  SQLite queries + writer (05)
│  ├─ store_schema.py           SQLite tables + statement builders (split from store.py for size)
│  ├─ queries.py                read-only queries for the API and replay: feed rows, queue items, sheet detail (L2; Phase 3 U2)
│  ├─ queue_view.py             the review queue as items grouped type → cause (L2; Phase 3 U2)
│  ├─ tools.py                  the three tools + JSON definitions
│  ├─ prompt.py                 builds agent-v4 text from research/phase0 + the 6 edits (TRD §2.4)
│  ├─ explain_prompt.py         F12 prompt explain-v1 + its schema and hash (TRD §2.7; not in the frozen prompt.py)
│  ├─ agent.py                  one sheet: request loop → SheetResult
│  ├─ register.py               load + compare rules (TRD §2.5–2.6)
│  ├─ runner.py                 async pool, pause/resume, events
│  ├─ run_control.py            runs started from the screens: estimate, resume checks, run thread (L4; Phase 3 U5)
│  ├─ events.py                 event types + bus + events.jsonl writer
│  ├─ exports.py                register CSV/XLSX, Maximo CSV, queue CSV, report, public trace
│  ├─ evals/                    eval_dev.py  eval_sealed.py  eval_xvendor.py  xvendor_score.py  flag_sample.py  report.py
│  ├─ baseline/                 template_parser.py (Phase 4)
│  ├─ computer/                 driver.py (Phase 5, TRD §8)
│  ├─ replay.py                 static replay export (TRD §6; Phase 3 U11)
│  ├─ api/                      app.py (FastAPI factory)  routes_runs.py  routes_sheets.py  routes_pages.py  routes_queue.py  routes_exports.py  routes_control.py  sse.py  serve.py
│  └─ cli.py                    Typer app: every command in TRD §1.2
├─ web/                         React app (§7)
├─ tests/
│  ├─ conftest.py               fake_ember, tmp store, settings override, tiny generated PDFs
│  ├─ unit/                     one test file per module: test_physics.py, test_score.py, …
│  ├─ integration/              runner + store + register with fake_ember; CLI via Typer's CliRunner
│  ├─ data/                     tests that need PHASE0_DIR (marked `@pytest.mark.data`, skipped in CI)
│  └─ fixtures/                 dev_drafts.json, ember/*.json (recorded fake responses, no vendor text), keys_fake/*.json
├─ eval/                        SEALS.md, eval_codes.json, dev_<commit>.md, sealed_results.md, sealed.lock, keys after lock, xvendor/ (keys + SEALS), NOTICE.md (third-party data notice)
├─ scripts/                     fetch_commoncrawl.py, build_manifest.py, render_pages.py (each with --help, no side effects on import)
├─ research/phase0/             disclosed research scripts + summary.md (read-only)
└─ docs/                        01–07, GATES.md, phases/, mockups/
```

## 2. Backend layers (imports only go downward; a test enforces it)
| Layer | Modules | May import | Never |
|---|---|---|---|
| L0 | config, errors, models, logging_setup | stdlib, pydantic, python-dotenv (config only, to read `.env`) | anything in backlog above L0 |
| L1 pure | physics, score, normalise, intake, corpus, prompt, explain_prompt, flag_filters, sheet_info, pages | L0 | network, DB, ember |
| L2 I/O | ember, store, store_schema, queries, queue_view, events | L0–L1 | agent, runner, api |
| L3 | tools, agent | L0–L2 | store (agent returns a SheetResult; the runner stores it) |
| L4 | register, runner, exports, evals, baseline, computer, replay | L0–L3 | api, cli |
| L5 | api, cli | everything | — |
`tests/unit/test_layers.py` parses imports (ast) and fails on any upward import. Pure L1 functions take values, not paths to the store; side effects live in L2+.

### 2.1 Public interfaces (signatures are the contract; internals are free)
```
physics.physics_check(fields: dict[str,str], motor_type: Literal["AC","DC","unknown"]) -> list[CheckResult]
score.match(field, truth, pred, *, normalise=False, key_voltage="") -> Literal["ok","missing","wrong","extra"] | None
score.score_sheet(pred: dict[str,str], key: dict[str,str], doc_text: str, *, unknown_key_labels=()) -> SheetScore
score.page_check(value: str, page: int, page_texts: list[str], from_image: bool) -> bool | None   # None = blank value, not checked (Phase 1 plan Q8)
intake.packet_text(pdf: Path) -> str            # byte-identical to Phase 0
intake.info(pdf: Path) -> PdfInfo                # pages, has_text, sha256
prompt.build_instructions() -> str               # agent-v4
ember.call(payload: dict, *, purpose, run_id=None, sheet_id=None, turn=None, sheet_sha=None) -> dict   (async; sheet_sha names the trace file, TRD §4)
agent.run_sheet(pdf: Path, *, run_id, sheet_id, motor_type_fallback, on_tool_call=None) -> SheetResult   (async; on_tool_call(ToolCall) feeds live events, Phase 2)
register.compare(sheet: SheetResult, register_rows: list[RegisterRow], page_texts: list[str]) -> list[Flag]
runner.run(run_id, sheets: dict[int, SheetRef], *, concurrency, store, bus=None, steps=()) -> RunSummary   (async; sheets = store id → ref, from runner.prepare)
exports.write_all(run_id, out_dir: Path, *, include_queued=False) -> list[Path]
```

## 3. Python conventions
- Python 3.12 (Bhargavi's machine runs 3.12.7); `uv` for env + lock (`uv sync`; `uv run pytest`). Deps pinned in `uv.lock`; adding a dependency = its own `chore(deps)` commit with the reason.
- **Format + lint:** `ruff format`, `ruff check` (rules E, F, I, B, UP, SIM, ASYNC, PTH, RUF; line length 110).
- **Types:** every function signature typed; `mypy --strict` on `backlog/` (tests: normal mode). No `Any` in public signatures; JSON shapes as `TypedDict`, value objects as frozen `dataclass`, API bodies as pydantic models.
- **Docstrings:** first line = what it does; then the doc section it implements (e.g. `TRD §2.5 rule 3`). Comments say *why*, never restate code.
- **Paths:** `pathlib` only; no `os.path`, no string paths; all paths come from `config.Settings`.
- **Async:** `httpx.AsyncClient` (one per run), `asyncio.Semaphore` for concurrency, `asyncio.timeout`; no threads; SQLite writes go through one writer task.
- **Determinism:** every random choice takes a seed; time comes from an injectable clock in runner/events so tests are exact.
- **No magic numbers:** thresholds (0.88–1.12, 0.5 rpm, tolerances) are named constants in the module that owns them, with the GATES/TRD reference.
- **Size:** a module over ~400 lines or a function over ~60 lines gets split. Shorter code is welcome (incl. via the Ponytail plugin) **only if behaviour and tests are unchanged**: removing a feature, check, test or field is a scope cut and needs Bhargavi (CLAUDE.md rule 10).

## 4. Errors and exit codes
```
BacklogError
├─ ConfigError            missing/invalid setting or path           exit 2
├─ BudgetStop             next call could pass the $8 stop          exit 3
├─ EmberError             API unusable after retries                exit 4
│  └─ EmberHang           two timeouts in a row
├─ SchemaError            final JSON fails agent-v3 schema          (sheet → error, run continues)
├─ SealViolation          sealed keys touched without the rules     exit 5
└─ DirtyTree              paid command with uncommitted backlog/    exit 6
```
One sheet's failure never stops a run: it is stored with its trace and retried once at the end. Never `except Exception: pass`; every caught exception is logged with sheet id and re-raised or recorded.

## 5. Logging and traces
- `logging` only (no `print` outside the CLI's user output). Console: one readable line per event; file: JSON lines at `DATA_DIR/logs/<run_id>.jsonl` with `ts, level, run_id, sheet_id, event, …`.
- **Never logged:** API keys, `Authorization`, packet text, answer-key values. Traces (TRD §4) are separate from logs; the public trace hashes the packet text.

## 6. Tests
- Pyramid: **unit** (pure L1, tools, prompt, store) → **integration** (runner + store + register + exports with `fake_ember`) → **data** tests on real Phase 0 files (marked, local only) → **paid** runs only by Bhargavi.
- `fake_ember`: replays recorded JSON responses keyed by (sheet, turn); never hits the network (a test fails if httpx is called without the fake).
- Each phase spec lists its required tests; a unit is done only when they exist and pass.
- Coverage is not a target; the named cases are (Phase 0 numbers reproduced, invariants, refusals).

## 7. Web app (`web/`)
```
web/
├─ package.json  package-lock.json  .nvmrc (26)  vite.config.ts (+ vitest: vm pool, Node 26)  tsconfig.json (strict)  eslint.config.js  .prettierrc  openapi.json (dumped by `python -m backlog.api.openapi`)
├─ public/replay/               written by `backlog replay-export` (TRD §6); **committed** (Phase 4 U1: GitHub Pages builds from it); CI checks every file < 10 MB and the total < 150 MB (no gzip: GitHub Pages compresses in transfer; Bhargavi, Nov 30)
├─ e2e/                         replay.spec.ts (Playwright, Chromium: every route, keyboard path, axe) + fixture/replay/ (made by tests/integration/test_replay.py with REPLAY_FIXTURE_OUT; committed)
├─ playwright.config.ts         builds the replay site under /muse/ (as on Pages) and serves /muse/replay/* from the fixture
└─ src/
   ├─ main.tsx  App.tsx  routes.tsx         react-router: /start /run/:id /queue /sheet/:id /export /evidence
   ├─ styles/tokens.css                     design tokens from docs/mockups/README.md (one source; Tailwind 4 reads them through @theme, no tailwind.config)
   ├─ data/
   │  ├─ adapter.ts                         interface DataAdapter { mode, defaultRunId, getRun, getSheets, getSheet, getQueue, getBudget, getCorpora, getRegister, maximoPreview, streamEvents, pageUrl, boxes, exportUrl, sourcePdfUrl, traceUrl, sourceLines, estimate, startRun, pause, resume, resolveFlag, loadRegister } (getEvidence: Phase 4)
   │  ├─ liveAdapter.ts                     FastAPI + SSE
   │  └─ replayAdapter.ts                   static JSON + timed events.jsonl; resolveFlag disabled (read-only)
   ├─ types/api.ts                          GENERATED from FastAPI OpenAPI (openapi-typescript); never hand-edited; CI checks it's current
   ├─ hooks/                                useRun, useEvents, useQueue, useKeyboardShortcuts (A/O/E/N/→/J/K in one place)
   ├─ components/                           AppHeader, BudgetMeter, StatStrip, AgentTrail, StatusChip, PageView, FlagCard, FieldsTable, Timeline, KbdHint, VendorNotice (copyright notice in the footer and beside every render)
   ├─ screens/                              StartRun, LiveRun, ReviewQueue, SheetDetail, Export, Evidence
   └─ lib/                                  notices.ts (vendor copyright notices, eval/NOTICE.md), format.ts (money, tokens, durations, values+units), fields.ts (field labels, filter groups), runStats.ts, timeline.ts (Sheet detail: captions from tool + note only, turns, final-answer counts)
```
- TypeScript strict, no `any`; server state via TanStack Query; no global store library. Components ≤ ~200 lines; screens compose components.
- Layout, copy and tokens follow `docs/mockups/`; accessibility as drawn there (real buttons/labels, 4.5:1 contrast, keyboard paths).
- Tests: Vitest + Testing Library for components (FlagCard Page A/B, AgentTrail chips, keyboard shortcuts); one Playwright smoke test that builds the replay site and opens every route.

## 8. API contract
FastAPI routes per TRD §3 with pydantic request/response models in `backlog/models.py`; `/openapi.json` → `web/src/types/api.ts` via `npm run gen:api`. A shape change = backend model + regenerated types + replay format in the same commit.

## 9. Tooling, CI, hygiene
- **pre-commit:** ruff (lint + format), mypy (backlog), gitleaks (secrets), check-added-large-files (>500 kB; web/public/replay/ excluded, its own size test: < 10 MB per file, < 150 MB), forbid `*.pdf` / `.env` / `*.sqlite` (local hook), end-of-file + trailing whitespace, eslint/prettier on `web/` changes.
- **CI (GitHub Actions, on push):** `uv sync` → ruff → mypy → `pytest -m "not data"`; web: `npm ci` → eslint → `tsc --noEmit` → vitest → `vite build`; gitleaks. Red CI = fix before the next feature commit.
- `.editorconfig`: UTF-8, LF, final newline, 4 spaces (py) / 2 (ts).

## 10. Setup on Bhargavi's machine (Windows, PowerShell, Anaconda base active)
```
cd D:\Hackathons\muse\datasheet-backlog
pip install uv                      # once
uv sync                             # creates .venv with Python 3.12 + pinned deps
copy .env.example .env              # then put MODEL_API_KEY in .env
uv run pre-commit install
uv run pytest -q                    # must be green before any paid command
uv run backlog --help
# web (Phase 3+):  cd web; npm ci; npm run dev
```
Every command in docs and phase specs is written for PowerShell. `.venv` is the project environment; Anaconda base is not used to run the project.

## 11. Definition of done for any unit of work
Tests named in the phase spec exist and pass · ruff, mypy (and web lint/types/tests if touched) green · docstrings point to the doc section · no new dependency without its own commit · docs updated if behaviour differs · one Conventional Commit · short report (what changed, tests, next).
