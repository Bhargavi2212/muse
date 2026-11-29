"""`backlog eval-dev`: the agent on the 26 dev sheets, scored, reported (Phase 1 spec U10; 04-TRD §7; 03 §3).

Refuses to spend with uncommitted changes in backlog/ (results must tie to a commit) or when the estimate is
above the budget left. Writes DATA_DIR/runs/eval-dev-<commit>/ (one JSON per sheet + api_calls.jsonl) and
eval/dev_<commit>.md. Re-running the same commit resumes: sheets saved as done are not sent again; sheets that
ended in error are run again (03-APP-FLOW §1: error sheets are redone).
A sheet that ends in error is scored as all-missing (Phase 0 did the same when a reply wasn't JSON).
Since Phase 2 U2 the run also lives in the store (05 §3: eval-dev creates a run row with corpus=dev): a run
row, one sheets row per dev sheet, each result, and one api_calls row per ledger line. The agent still gets
the catalog as sheet id (logs and ledger stay readable); api_calls rows carry the store's sheet id.
Store writes here are synchronous on the event-loop thread (one connection, never awaited concurrently), so
they need no Writer task; the runner (U4), which serves readers and a live UI, uses `store.Writer`.
After the run the ledger lines of this run are checked against its api_calls rows (05 §3).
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

from backlog import agent, config, ember, flag_filters, intake, normalise, score
from backlog.errors import BacklogError, BudgetStop, ConfigError, DirtyTree
from backlog.evals import report
from backlog.logging_setup import setup_logging
from backlog.models import ApiCallRow, FieldRow, SheetResult
from backlog.store import Store, open_store

log = logging.getLogger(__name__)
Echo = Callable[[str], None]


@dataclass(frozen=True)
class DevSheet:
    code: str
    pdf: Path
    key: Path


DEV_VENDOR = "Baldor"
COST_TOLERANCE_USD = 1e-9  # float sums of the same costs
RESULT_KEYS = tuple(f.name for f in dataclasses.fields(SheetResult))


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


def corpus_sheets(settings: config.Settings, limit: int | None = None) -> list[DevSheet]:
    """The dev motors that are also in the corpus, with their CORPUS PDF and their dev key (Bhargavi, Nov 29:
    how agent-v4.1 reads the Common Crawl PDFs, scored against the same keys)."""
    corpus_dir = settings.require("corpus_dir")
    manifests = intake.load_manifests(settings.require("corpus_manifest"), settings.require("dc_manifest"))
    sheets = [DevSheet(s.code, corpus_dir / f"{s.code}.pdf", s.key) for s in dev_sheets(settings)]
    # a corpus motor is in a manifest (TRD §1.3), not just a file in CORPUS_DIR (e.g. ECTM3774T-G-AO)
    sheets = [
        s for s in sheets if s.pdf.is_file() and intake.manifest_motor_type(s.code, manifests) is not None
    ]
    if not sheets:
        raise ConfigError(f"none of the dev motors has a PDF in {corpus_dir}")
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


def _store_sheets(store: Store, run_id: str, sheets: list[DevSheet]) -> dict[str, int]:
    """One sheets row per dev sheet (vendor Baldor, pages, text layer); catalog → store sheet id."""
    ids = {}
    for s in sheets:
        pdf = intake.info(s.pdf)
        ids[s.code] = store.upsert_sheet(
            run_id,
            sha256=pdf.sha256,
            path=s.pdf,
            catalog_file=s.code,
            vendor=DEV_VENDOR,
            pages=pdf.pages,
            has_text=pdf.has_text,
        )
    return ids


def _store_result(store: Store, sheet_id: int, sheet: DevSheet, result: SheetResult, fallback: Any) -> None:
    """The result with normalised fields (Phase 2 U5), as the runner stores it."""
    if result.status != "done" or result.final is None:
        store.write_result(sheet_id, result)
        return
    pages = intake.page_texts(intake.packet_text(sheet.pdf))
    n = normalise.normalise_sheet(result.final, fallback=fallback, catalog_file=sheet.code, page_texts=pages)
    flags, blank = flag_filters.apply(result.final, n.sheet_extra["motor_type"])  # report reads the JSON
    fields = [
        FieldRow(**{**f, "value_raw": "", "value_norm": ""}) if f["field"] in blank else f for f in n.fields
    ]
    store.write_result(
        sheet_id,
        result,
        fields=fields,
        code_flags=n.code_flags,
        sheet_extra=n.sheet_extra,
        ember_flags=flags,
    )


def _sync_results(
    store: Store,
    run_id: str,
    ids: dict[str, int],
    run_dir: Path,
    sheets: list[DevSheet],
    fallbacks: dict[str, Any],
) -> None:
    """Saved results the store doesn't hold yet (e.g. a run resumed from before the store) are written."""
    stored = {row["id"]: row["status"] for row in store.sheets(run_id)}
    for sheet in sheets:
        path, sheet_id = run_dir / f"{sheet.code}.json", ids[sheet.code]
        if stored.get(sheet_id) not in ("done", "error") and path.is_file():
            saved = json.loads(path.read_text(encoding="utf-8"))
            result = SheetResult(**{k: saved[k] for k in RESULT_KEYS})
            _store_result(store, sheet_id, sheet, result, fallbacks[sheet.code])


async def _run_all(
    sheets: list[DevSheet], *, run_id: str, run_dir: Path, settings: config.Settings, store: Store
) -> bool:
    """Run the agent on every sheet without a saved result. Returns True if the budget stop was hit."""
    todo = [s for s in sheets if not _done(run_dir / f"{s.code}.json")]
    fallbacks = _fallbacks(settings, sheets)
    calls_file = run_dir / "api_calls.jsonl"
    ids = _store_sheets(store, run_id, sheets)
    _sync_results(store, run_id, ids, run_dir, sheets, fallbacks)

    def on_api_call(row: ApiCallRow) -> None:
        """Store row first (05 §3), then api_calls.jsonl; either failing stops the run (it was billed)."""
        try:
            store.add_api_call(row, sheet_id=ids.get(str(row["sheet_id"])))
            with calls_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")
        except Exception as exc:
            raise ConfigError(
                f"could not record a billed call ({exc}); add this row by hand before running again: "
                f"{json.dumps(row)}"
            ) from exc

    semaphore = asyncio.Semaphore(config.EVAL_DEV_CONCURRENCY)
    stopped = False
    fatal: list[BacklogError] = []  # run-level error (bad key, ledger not writable): start no more sheets

    async def one(sheet: DevSheet) -> None:
        nonlocal stopped
        async with semaphore:
            if stopped or fatal:
                return
            store.set_sheet_status(ids[sheet.code], "running")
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
            _store_result(store, ids[sheet.code], sheet, result, fallbacks[sheet.code])

    async with ember.session(run_id=run_id, on_api_call=on_api_call):
        await asyncio.gather(*(one(s) for s in todo))
    if fatal:
        raise fatal[0]
    return stopped


def _ledger_gap(settings: config.Settings, store: Store, run_id: str) -> str | None:
    """05 §3 for this run: ledger lines and api_calls rows agree in count and cost (None), or a message."""
    lines = [
        json.loads(x) for x in settings.ledger_path.read_text(encoding="utf-8").splitlines() if x.strip()
    ]
    ledger = [x for x in lines if x.get("kind") == "api_call" and x.get("run_id") == run_id]
    rows = store.conn.execute(
        "SELECT COUNT(*), COALESCE(SUM(cost_usd), 0) FROM api_calls WHERE run_id = ?", (run_id,)
    ).fetchone()
    cost = sum(x["cost_usd"] for x in ledger)
    if len(ledger) == rows[0] and abs(cost - rows[1]) < COST_TOLERANCE_USD:
        return None
    return (
        f"ledger and store disagree for {run_id}: {len(ledger)} ledger lines (${cost:.5f}) vs "
        f"{rows[0]} api_calls rows (${rows[1]:.5f}); add the missing rows before trusting store totals"
    )


def _compare_records(
    settings: config.Settings, compare: str, sheets: list[DevSheet]
) -> list[report.SheetRecord]:
    """The same sheets from a saved dev-PDF run, scored the same way (on their dev PDFs)."""
    out = []
    for s in sheets:
        path = settings.runs_dir / compare / f"{s.code}.json"
        if not path.is_file():
            raise ConfigError(f"{compare} has no saved result for {s.code}")
        dev_sheet = DevSheet(s.code, settings.dev_dir / f"{s.code}.pdf", s.key)
        out.append(_record(dev_sheet, json.loads(path.read_text(encoding="utf-8"))))
    return out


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


def run(
    *,
    limit: int | None,
    dry_run: bool,
    echo: Echo,
    eval_dir: Path | None = None,
    pdf_source: str = "dev",
    compare: str | None = None,
) -> int:
    """The eval-dev command. Returns the exit code (0 ok, 3 budget stop); raises BacklogError otherwise.

    `pdf_source="corpus"`: the dev motors that are in the corpus, read from their corpus PDFs, scored
    against the dev keys and compared field by field with the same sheets of the dev-PDF run `compare`.
    """
    settings = config.get_settings()
    commit, dirty = git_state(settings.repo_root)
    if pdf_source not in ("dev", "corpus"):
        raise ConfigError(f"--pdf-source must be dev or corpus, not {pdf_source!r}")
    on_corpus = pdf_source == "corpus"
    if on_corpus and not compare:
        raise ConfigError(
            "--pdf-source corpus needs --compare <eval-dev run id> (the dev-PDF run to compare with)"
        )
    if on_corpus and not (settings.runs_dir / str(compare)).is_dir():
        raise ConfigError(f"no saved run {compare} in {settings.runs_dir}")
    sheets = corpus_sheets(settings, limit) if on_corpus else dev_sheets(settings, limit)
    ledger = ember.Ledger(settings.ledger_path)
    est = estimate_usd(len(sheets))
    left = config.BUDGET_STOP_USD - ledger.spent
    source_dir = settings.corpus_dir if on_corpus else settings.dev_dir
    echo(f"eval-dev on {len(sheets)} dev sheets from {source_dir}")
    echo(f"commit {commit}{' (backlog/ has uncommitted changes)' if dirty else ''} | {config.PROMPT_VERSION}")
    echo(f"estimate ${est:.4f} | spent so far ${ledger.spent:.4f} | left before the $8.00 stop ${left:.4f}")
    if dry_run:
        echo("dry run: no API call made")
        return 0
    if dirty:
        raise DirtyTree("backlog/ has uncommitted changes: commit first so the results tie to a commit")
    if est > left:
        raise BudgetStop(f"estimate ${est:.4f} is above the ${left:.4f} left")
    run_id = f"eval-dev-corpus-{commit}" if on_corpus else f"eval-dev-{commit}"
    setup_logging(log_dir=settings.logs_dir, run_id=run_id)  # 07 §5: DATA_DIR/logs/<run_id>.jsonl
    run_dir = settings.runs_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    store = open_store(settings)
    try:
        store.create_run(
            run_id,
            corpus="dev-corpus" if on_corpus else "dev",
            prompt_version=config.PROMPT_VERSION,
            effort=config.EFFORT,
            commit=commit,
            n_found=len(sheets),
            n_sheets=len(sheets),
            est_usd=est,
        )
        store.set_run_status(run_id, "running")
        try:
            stopped = asyncio.run(
                _run_all(sheets, run_id=run_id, run_dir=run_dir, settings=settings, store=store)
            )
        except BaseException:  # run-level error, Ctrl+C or a bug: the run row never stays "running"
            store.set_run_status(run_id, "failed")  # 05 runs.status (plan Q18)
            raise
        store.set_run_status(run_id, "paused_budget" if stopped else "done")
        gap = _ledger_gap(settings, store, run_id)
    finally:
        store.close()
    if gap:
        log.error("%s", gap, extra={"event": "ledger_gap"})
        echo(f"WARNING: {gap}")
    saved = {
        s.code: json.loads((run_dir / f"{s.code}.json").read_text(encoding="utf-8"))
        for s in sheets
        if (run_dir / f"{s.code}.json").is_file()
    }
    records = [_record(s, saved[s.code]) for s in sheets if s.code in saved]
    out_dir = eval_dir or settings.repo_root / "eval"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / (f"dev_corpus_{commit}.md" if on_corpus else f"dev_{commit}.md")
    not_run = [s.code for s in sheets if s.code not in saved]
    ledger_total = ember.Ledger(settings.ledger_path).spent
    if on_corpus:
        dev_records = _compare_records(settings, str(compare), [s for s in sheets if s.code in saved])
        text = report.compare_sources(
            records,
            dev_records,
            commit=commit,
            compare=str(compare),
            ledger_total=ledger_total,
            not_run=not_run,
        )
    else:
        text = report.build(records, commit=commit, ledger_total=ledger_total, not_run=not_run)
    path.write_text(text, encoding="utf-8")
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
