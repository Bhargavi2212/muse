"""`backlog eval-dev`: the agent on the 26 dev sheets, scored, reported (Phase 1 spec U10; 04-TRD §7; 03 §3).

Refuses to spend with uncommitted changes in backlog/ (results must tie to a commit) or when the estimate is
above the budget left. Writes DATA_DIR/runs/eval-dev-<commit>/ (one JSON per sheet + api_calls.jsonl) and
eval/dev_<commit>.md. Re-running the same commit resumes: sheets saved as done are not sent again; sheets that
ended in error are run again (03-APP-FLOW §1: error sheets are redone).
A sheet that ends in error is scored as all-missing (Phase 0 did the same when a reply wasn't JSON).
"""

import asyncio
import dataclasses
import json
import logging
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backlog import agent, config, ember, intake, score
from backlog.errors import BacklogError, BudgetStop, ConfigError, DirtyTree
from backlog.evals import report
from backlog.models import ApiCallRow

log = logging.getLogger(__name__)
Echo = Callable[[str], None]


@dataclass(frozen=True)
class DevSheet:
    code: str
    pdf: Path
    key: Path


def git_state(repo: Path) -> tuple[str, bool]:
    """(short commit hash, True if backlog/ has uncommitted changes)."""

    def git(*args: str) -> str:
        try:
            done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise ConfigError(f"git {' '.join(args)} failed in {repo}: {exc}") from exc
        return done.stdout.strip()

    return git("rev-parse", "--short", "HEAD"), bool(git("status", "--porcelain", "--", "backlog"))


def dev_sheets(settings: config.Settings, limit: int | None = None) -> list[DevSheet]:
    """`<catalog>.pdf` + `<catalog>.json` pairs in BACKLOG_DEV_DIR, sorted by catalog (TRD §1.3)."""
    dev = settings.require("dev_dir")
    sheets = [
        DevSheet(p.stem, p, p.with_suffix(".json"))
        for p in sorted(dev.glob("*.pdf"))
        if p.with_suffix(".json").is_file()
    ]
    if not sheets:
        raise ConfigError(f"no <catalog>.pdf + <catalog>.json pairs in {dev}")
    return sheets[:limit] if limit else sheets


def estimate_usd(n_sheets: int) -> float:
    """03-APP-FLOW §1: sheets * measured $/sheet * 10% margin for image pages and retries."""
    return n_sheets * config.EST_USD_PER_SHEET * config.ESTIMATE_MARGIN


def _done(path: Path) -> bool:
    """A saved result that finished; error results (and unreadable files) are run again."""
    try:
        return bool(json.loads(path.read_text(encoding="utf-8")).get("status") == "done")
    except (OSError, ValueError):
        return False


def _write_atomic(path: Path, text: str) -> None:
    """Write via a temp file so a crash can't leave a half-written result."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _fallbacks(settings: config.Settings, sheets: list[DevSheet]) -> dict[str, Any]:
    if not (settings.corpus_manifest.is_file() and settings.dc_manifest.is_file()):
        return {s.code: None for s in sheets}
    manifests = intake.load_manifests(settings.corpus_manifest, settings.dc_manifest)
    return {s.code: intake.manifest_motor_type(s.code, manifests) for s in sheets}


async def _run_all(sheets: list[DevSheet], *, run_id: str, run_dir: Path, settings: config.Settings) -> bool:
    """Run the agent on every sheet without a saved result. Returns True if the budget stop was hit."""
    todo = [s for s in sheets if not _done(run_dir / f"{s.code}.json")]
    fallbacks = _fallbacks(settings, todo)
    calls_file = run_dir / "api_calls.jsonl"

    def on_api_call(row: ApiCallRow) -> None:
        with calls_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")

    semaphore = asyncio.Semaphore(config.EVAL_DEV_CONCURRENCY)
    stopped = False
    fatal: list[BacklogError] = []  # run-level error (bad key, ledger not writable): start no more sheets

    async def one(sheet: DevSheet) -> None:
        nonlocal stopped
        async with semaphore:
            if stopped or fatal:
                return
            try:
                result = await agent.run_sheet(
                    sheet.pdf, run_id=run_id, sheet_id=sheet.code, motor_type_fallback=fallbacks[sheet.code]
                )
            except BudgetStop:
                stopped = True
                log.warning("budget stop reached; %s not run", sheet.code, extra={"event": "budget_stop"})
                return
            except ConfigError as exc:
                fatal.append(exc)
                return
            record = {"code": sheet.code, "sha256": intake.sha256(sheet.pdf), **dataclasses.asdict(result)}
            _write_atomic(run_dir / f"{sheet.code}.json", json.dumps(record, indent=1))

    async with ember.session(run_id=run_id, on_api_call=on_api_call):
        await asyncio.gather(*(one(s) for s in todo))
    if fatal:
        raise fatal[0]
    return stopped


def _record(sheet: DevSheet, saved: dict[str, Any]) -> report.SheetRecord:
    """Score one saved result (strict scorer + page check), as Phase 0's report() did."""
    final = saved.get("final")
    fields = (final or {}).get("fields", {})
    pred = {f: str((fields.get(f) or {}).get("value", "")) for f in score.FIELDS}
    key, unknown = score.load_key(sheet.key)
    scored = score.score_sheet(pred, key, intake.plain_text(sheet.pdf), unknown_key_labels=unknown)
    pages = intake.page_texts(intake.packet_text(sheet.pdf))
    from_image = {f.get("field") for f in (final or {}).get("flags", []) if f.get("type") == "image_read"}
    checks = []
    for name in score.FIELDS:
        entry = fields.get(name) or {}
        ok = score.page_check(
            str(entry.get("value", "")), int(entry.get("page", 0) or 0), pages, name in from_image
        )
        if ok is not None:
            checks.append(ok)
    return report.SheetRecord(
        code=sheet.code,
        status=str(saved.get("status")),
        final=final,
        error=saved.get("error"),
        tool_calls=list(saved.get("tool_calls", [])),
        cost_usd=float(saved.get("cost_usd", 0.0)),
        seconds=float(saved.get("seconds", 0.0)),
        turns=int(saved.get("turns", 0)),
        usage=dict(saved.get("usage", {})),
        scores=[(r.field, r.result, r.result_mapped) for r in scored.rows],
        unknown_key_labels=scored.unknown_key_labels,
        page_checks=checks,
    )


def run(*, limit: int | None, dry_run: bool, echo: Echo, eval_dir: Path | None = None) -> int:
    """The eval-dev command. Returns the exit code (0 ok, 3 budget stop); raises BacklogError otherwise."""
    settings = config.get_settings()
    commit, dirty = git_state(settings.repo_root)
    sheets = dev_sheets(settings, limit)
    ledger = ember.Ledger(settings.ledger_path)
    est = estimate_usd(len(sheets))
    left = config.BUDGET_STOP_USD - ledger.spent
    echo(f"eval-dev on {len(sheets)} dev sheets from {settings.dev_dir}")
    echo(f"commit {commit}{' (backlog/ has uncommitted changes)' if dirty else ''} | {config.PROMPT_VERSION}")
    echo(f"estimate ${est:.4f} | spent so far ${ledger.spent:.4f} | left before the $8.00 stop ${left:.4f}")
    if dry_run:
        echo("dry run: no API call made")
        return 0
    if dirty:
        raise DirtyTree("backlog/ has uncommitted changes: commit first so the results tie to a commit")
    if est > left:
        raise BudgetStop(f"estimate ${est:.4f} is above the ${left:.4f} left")
    run_id = f"eval-dev-{commit}"
    run_dir = settings.runs_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    stopped = asyncio.run(_run_all(sheets, run_id=run_id, run_dir=run_dir, settings=settings))
    saved = {
        s.code: json.loads((run_dir / f"{s.code}.json").read_text(encoding="utf-8"))
        for s in sheets
        if (run_dir / f"{s.code}.json").is_file()
    }
    records = [_record(s, saved[s.code]) for s in sheets if s.code in saved]
    out_dir = eval_dir or settings.repo_root / "eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"dev_{commit}.md"
    not_run = [s.code for s in sheets if s.code not in saved]
    path.write_text(
        report.build(
            records, commit=commit, ledger_total=ember.Ledger(settings.ledger_path).spent, not_run=not_run
        ),
        encoding="utf-8",
    )
    s = report.summarise(records)
    echo(
        f"{len(records)}/{len(sheets)} sheets scored | strict {s.accuracy:.1%} | "
        f"${sum(r.cost_usd for r in records):.4f}"
    )
    echo(f"report: {path}")
    if stopped:
        echo("budget stop reached before every sheet ran")
        return BudgetStop.exit_code
    return 0
