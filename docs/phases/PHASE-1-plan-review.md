# Phase 1 plan review (planning session, Nov 28, ~11:00 ET)

Reviewed `PHASE-1-plan.md` against `PHASE-1-core-agent.md`, the docs, and the new **`docs/07-ENGINEERING-STANDARDS.md`** (written after your plan). Bhargavi's approval is the final word; these are the recommended answers and required changes.

## A. Answers to Q1–Q14
| Q | Answer |
|---|---|
| Q1 | Agree: follow U4 for `unknown`; fix the TRD §2.3 sentence in the U4 commit. |
| Q2 | Agree: `None` → `unknown`. |
| Q3 | Agree: TRD literal strings. |
| Q4 | Agree: other HTTP errors $0.001, assumed billed. |
| Q5 | Agree: also hash each `file_data` page in the public trace (good catch). |
| Q6 | Agree: `async def call(...)`. |
| Q7 | Agree: `jsonschema` runtime dependency. |
| Q8 | Agree. |
| Q9 | Agree: report both. |
| Q10 | Agree: copy the lenient script + `summary_lenient_nov26.md`, not the CSV. |
| Q11 | Agree. |
| Q12 | Agree. |
| Q13 | Agree on the constant + equality test, but put it in **`backlog/prompt.py`** (07 §1.1, layer L1), not agent.py. |
| Q14 | **Decided by Bhargavi: done already (Nov 28 10:47).** The planning session moved GATES Step 7's competitor detail to `docs-private/` and left a one-line note; the line naming other hackathons was neutralised. Commit GATES as it now is. |

## B. Required changes to the plan (from 07, which the plan predates)
1. **U1 becomes "Repo foundation"** per the updated spec U1: `uv` + `uv.lock`, `.python-version` 3.12, `.editorconfig`, `LICENSE` (MIT), `.pre-commit-config.yaml` (ruff, ruff-format, mypy, gitleaks, large files, forbid pdf/.env/sqlite), `.github/workflows/ci.yml` (backend jobs), mypy + pytest markers in `pyproject.toml`.
2. **L0 modules in U1:** `errors.py` (07 §4 hierarchy: `ConfigError, BudgetStop, EmberError/EmberHang, SchemaError, SealViolation, DirtyTree`, with exit codes in the CLI), `models.py` (dataclasses/TypedDicts for `FieldValue, Flag, ToolCall, SheetResult, ApiCallRow, CheckResult`), `logging_setup.py` (07 §5).
3. **Tests layout** per 07 §1.1: `tests/unit/`, `tests/integration/`, `tests/data/` (`@pytest.mark.data`), `tests/fixtures/`, `conftest.py` with `fake_ember`. The plan's flat `tests/test_*.py` files move into `unit/` (or `data/` when they need PHASE0_DIR: packet_text equality, manifest counts, the 369/381 regression, research copy).
4. **`tests/unit/test_layers.py`** (07 §2) in U1; every later unit must keep it green.
5. **Typing:** `mypy --strict backlog` green from U1 onwards; public signatures as 07 §2.1 (`agent.run_sheet`, `physics.physics_check`, `score.page_check`, …).
6. **Commands** everywhere as `uv run backlog …` (PowerShell). Dependency upgrades through `uv` (typer 0.9.0 is old; let uv resolve a current one).
7. **Definition of done** per unit = 07 §11 (tests, ruff, mypy, docstrings pointing to doc §, one Conventional Commit, short report).
8. Commit scopes from CLAUDE.md §5 (e.g. U1 is `chore(repo)` / `chore(ci)`, not `chore(docs)`).

## C. Not changing
Unit order, the tests named in your plan, the paid-command sequence and the risks section are good as written.

## D. GitHub remote
Bhargavi creates `datasheet-backlog` (public, empty, no README) and gives you the URL before the `agent-v3` tag.

Update `PHASE-1-plan.md` with B (mark changed lines), then stop for Bhargavi's approval.

## E. Review of Rev 2 (planning session, Nov 28 ~10:50 ET)
Rev 2 applies A and B1–B8 correctly. Remaining items:
1. **Q14 is closed**: competitor detail is already out of GATES and the PRD. Commit them as they are.
2. **Q15 approved and already applied** to 07 §2.1 (`sheet_sha=None`); don't edit 07 in U7.
3. **gitleaks fallback (Bhargavi's decision):** if pre-commit can't bootstrap gitleaks on Windows, keep secret scanning in CI only and add the local hook later; that is not a cut of scanning, CI still blocks.
4. **GitHub remote:** Bhargavi creates it now (public, empty); push at the end of U1.
5. pre-commit must exclude `research/` like ruff/mypy do (read-only research isn't reformatted).
6. Timeline: 6–7 h build means eval-dev lands this evening and Phase 2's build runs into Sunday. Report progress after each unit; if Phase 1 isn't at eval-dev by 7 PM ET, bring Bhargavi options (not cuts).
Verdict: ready for Bhargavi's approval with items 1–6.
