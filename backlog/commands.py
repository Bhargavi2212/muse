"""What the CLI commands do (Phase 2 U8; TRD §1.2, spec U8), kept out of cli.py so they are testable.

`run` refuses (DirtyTree, exit 6) with uncommitted changes in backlog/, or if the files that decide what
Ember sees and what the check says changed since the frozen tag (`FROZEN_TAG`, plan Q3). Every count,
estimate and budget figure is printed before a run starts; a new run asks y/N unless --yes. Resume never
re-selects sheets: it rebuilds them from the store.
"""

import asyncio
import csv
import json
import random
import re
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from backlog import (
    agent,
    config,
    corpus,
    ember,
    explain_prompt,
    exports,
    intake,
    queue_view,
    register,
    replay,
    run_control,
    runner,
    sheet_info,
)
from backlog.errors import BudgetStop, ConfigError, DirtyTree, EmberError, EmberHang, SchemaError
from backlog.evals import eval_xvendor
from backlog.events import Bus
from backlog.logging_setup import setup_logging
from backlog.models import Selection, SheetRef
from backlog.store import Store, describe_commits, open_store

Echo = Callable[[str], None]
Confirm = Callable[[str], bool]
FROZEN_TAG = "agent-v4.1"  # CLAUDE.md §5 tags: the frozen prompt version
FROZEN_FILES = ("backlog/prompt.py", "backlog/tools.py", "backlog/physics.py", "backlog/intake.py")  # plan Q3
FROZEN_FILES_SEALED = (
    *FROZEN_FILES,
    "backlog/score.py",
)  # plan review §A Q3: eval-sealed also checks the scorer
CODES_FILE = "eval/eval_codes.json"


# --- provenance (plan Q3) ---------------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=False)
    except OSError as exc:
        raise ConfigError(f"git {' '.join(args)} failed in {repo}: {exc}") from exc


def commit_of(repo: Path) -> tuple[str, bool]:
    """(short HEAD, True if backlog/ has uncommitted changes): what a paid run ties to (CLAUDE.md §5)."""
    head = _git(repo, "rev-parse", "--short", "HEAD")
    status = _git(repo, "status", "--porcelain", "--", "backlog")
    if head.returncode or status.returncode:
        raise ConfigError(f"git failed in {repo}: {head.stderr or status.stderr}")
    return head.stdout.strip(), bool(status.stdout.strip())


def check_frozen(repo: Path, files: tuple[str, ...] = FROZEN_FILES, ref: str = "HEAD") -> None:
    """Plan Q3: PROMPT_VERSION is the tagged one and `files` are unchanged between the tag and `ref`."""
    if config.PROMPT_VERSION != FROZEN_TAG:
        raise DirtyTree(f"PROMPT_VERSION is {config.PROMPT_VERSION}, not the frozen {FROZEN_TAG}")
    if _git(repo, "rev-parse", "--verify", "--quiet", f"refs/tags/{FROZEN_TAG}").returncode:
        raise DirtyTree(f"tag {FROZEN_TAG} not found: Phase 1 must be tagged before a run")
    diff = _git(repo, "diff", "--quiet", FROZEN_TAG, ref, "--", *files)
    if diff.returncode == 1:
        changed = _git(repo, "diff", "--name-only", FROZEN_TAG, ref, "--", *files).stdout.split()
        raise DirtyTree(
            f"{', '.join(changed)} changed since {FROZEN_TAG}: that is a new prompt version (plan Q3)"
        )
    if diff.returncode:
        raise ConfigError(f"git diff against {FROZEN_TAG} failed: {diff.stderr.strip()}")


def require_clean(repo: Path) -> str:
    """The commit for a paid command, or DirtyTree (exit 6) per CLAUDE.md §5 and plan Q3."""
    commit, dirty = commit_of(repo)
    if dirty:
        raise DirtyTree("backlog/ has uncommitted changes: commit first so the results tie to a commit")
    check_frozen(repo)
    return commit


# --- choosing sheets (spec U3, U8) --------------------------------------------------------------------------
def select(
    settings: config.Settings,
    *,
    corpus_name: str | None,
    folder: Path | None,
    trial: int | None,
    seed: int,
    include_dc: int,
    exclude_sealed: bool,
    exclude_dev: bool,
) -> Selection:
    """Corpus `baldor` / `dev`, or `--folder`; optionally a deterministic trial (spec §4 R1)."""
    manifests = intake.load_manifests(settings.require("corpus_manifest"), settings.require("dc_manifest"))
    if folder is not None:
        found, name, check_motor = corpus.folder_corpus(folder, manifests), "folder", True
    elif corpus_name == "baldor":
        found, name, check_motor = (
            corpus.baldor_corpus(settings.require("corpus_dir"), manifests),
            "baldor",
            False,
        )
    elif corpus_name == "dev":
        found, name, check_motor = corpus.dev_corpus(settings.require("dev_dir"), manifests), "dev", False
    elif corpus_name == "xvendor":  # Phase 4 U2: the listed cross-vendor motor sheets (already classified)
        xv = corpus.xvendor_corpus(settings.repo_root / XV_MANIFEST, settings.require("phase0_dir"))
        found, name, check_motor = xv, "xvendor", False
    else:
        raise ConfigError("choose --corpus baldor|dev|xvendor or --folder <path>")
    refs, note = found.refs, ""
    if trial is not None:
        exclude: set[str] = set()
        if exclude_sealed:
            exclude |= corpus.load_codes(settings.repo_root / CODES_FILE)
        if exclude_dev:
            exclude |= {p.stem for p in settings.require("dev_dir").glob("*.pdf")}
        try:
            refs = corpus.select_trial(refs, trial, seed, include_dc, exclude)
        except ValueError as exc:
            raise ConfigError(str(exc)) from exc
        note = f"trial {trial} (seed {seed}, {include_dc} DC, {len(exclude)} catalogs excluded)"
    return Selection(corpus=name, refs=refs, missing=found.missing, check_motor=check_motor, trial=note)


def run_id_for(selection: Selection, commit: str, trial: int | None, folder: Path | None) -> str:
    """Plan Q7: full-<commit>, trial-<commit>-<n>, dev-<commit>, folder-<commit>-<folder name>."""
    if trial is not None:  # a trial of another corpus never collides with a Baldor trial of the same size
        return (
            f"trial-{commit}-{trial}"
            if selection.corpus == "baldor"
            else f"trial-{selection.corpus}-{commit}-{trial}"
        )
    if folder is not None:
        return f"folder-{commit}-{folder.name}"
    return f"{'full' if selection.corpus == 'baldor' else selection.corpus}-{commit}"


# --- run / resume -------------------------------------------------------------------------------------------
def start(
    settings: config.Settings,
    selection: Selection,
    *,
    commit: str,
    run_id: str,
    concurrency: int,
    yes: bool,
    echo: Echo,
    confirm: Confirm,
) -> int:
    """`backlog run`, new run: print counts, estimate and budget, ask, then run; returns the exit code."""
    store = open_store(settings)
    try:
        existing = store.run(run_id)
        if existing is not None and not _intake_unfinished(store, existing):
            raise ConfigError(f"run {run_id} already exists: use `backlog run --resume {run_id}`")
        kept, duplicates = corpus.split_duplicates(selection.refs)
        unsupported = (
            [r for r, _ in kept if not corpus.is_motor_datasheet(r.pdf)] if selection.check_motor else []
        )
        n_sheets = len(kept) - len(unsupported)
        matched = sum(1 for r, _ in kept if store.register_rows(register.register_catalog(r.catalog)))
        est = n_sheets * config.EST_USD_PER_SHEET * config.ESTIMATE_MARGIN
        left = config.BUDGET_STOP_USD - ember.Ledger(settings.ledger_path).spent
        dc = sum(r.on_dc_list for r, _ in kept)
        echo(f"run {run_id} | corpus {selection.corpus}{' | ' + selection.trial if selection.trial else ''}")
        echo(
            f"found {len(selection.refs)}"
            f" | AC list {sum(r.motor_type_fallback == 'AC' for r, _ in kept)}"
            f" | DC-or-unclear {dc} | in no manifest {sum(r.motor_type_fallback is None for r, _ in kept)}"
        )
        echo(
            f"duplicates {len(duplicates)} | unsupported (not a motor datasheet) {len(unsupported)} | "
            f"register rows matched {matched} | missing PDFs {len(selection.missing)}"
        )
        echo(
            f"estimate ${est:.4f} ({n_sheets} x ${config.EST_USD_PER_SHEET} x {config.ESTIMATE_MARGIN}) | "
            f"budget left before the $8.00 stop ${left:.4f}"
        )
        for ref in duplicates:
            echo(f"  duplicate, skipped: {ref.pdf}")
        if est > left:
            raise BudgetStop(f"estimate ${est:.4f} is above the ${left:.4f} left")
        if not yes and not confirm("Start this run? It costs money."):
            echo("not started")
            return 0
        # n_found/n_sheets stay 0 until prepare() has stored every sheet: that marks intake as finished
        store.create_run(
            run_id,
            corpus=selection.corpus,
            prompt_version=config.PROMPT_VERSION,
            effort=config.EFFORT,
            commit=commit,
            est_usd=est,
        )
        prepared = runner.prepare(store, run_id, selection.refs, check_motor=selection.check_motor)
        return _go(settings, store, run_id, prepared.sheets, concurrency, echo, commit=commit)
    finally:
        store.close()


def resume(settings: config.Settings, run_id: str, *, concurrency: int, echo: Echo, commit: str = "") -> int:
    """`backlog run --resume RUN_ID`: redo queued/running/retrying/error sheets of the stored run (03 §1).

    At a commit other than the run's (frozen files already checked, plan Q3), every done sheet is then
    re-derived with this commit's code ($0) and runs.commits records both (Bhargavi, Nov 28).
    """
    store = open_store(settings)
    try:
        refs = run_control.resume_refs(settings, store, run_id)  # the screens' resume refuses the same way
        run = store.run(run_id) or {}
        echo(
            f"resuming {run_id}: "
            f"{sum(1 for s in store.sheets(run_id) if s['status'] in runner.RUNNABLE)} sheets to do"
        )
        code = _go(settings, store, run_id, refs, concurrency, echo, commit=commit)
        last = json.loads(run["commits"] or "{}").get("rederived", {}).get("commit") or run["commit_hash"]
        if commit and commit != last:  # the stored sheets were derived by other code: derive them all again
            n = runner.rederive(store, run_id, refs, commit=commit)
            echo(f"re-derived {n} done sheets with commit {commit} (they were derived by {last})")
        return code
    finally:
        store.close()


def _intake_unfinished(store: Store, run: dict[str, Any]) -> bool:
    """See run_control.intake_unfinished."""
    return run_control.intake_unfinished(store, run)


def _open_readonly(settings: config.Settings, run_id: str) -> Store:
    """The store read-only, refusing (exit 2) when there is no store or no such run."""
    if not settings.store_path.exists():
        raise ConfigError(f"no store at {settings.store_path}: nothing has run yet")
    store = Store.open(settings.store_path, readonly=True)
    if store.run(run_id) is None:
        store.close()
        raise ConfigError(f"no run {run_id} in the store")
    return store


def _go(
    settings: config.Settings,
    store: Store,
    run_id: str,
    sheets: dict[int, SheetRef],
    concurrency: int,
    echo: Echo,
    *,
    commit: str,
) -> int:
    setup_logging(log_dir=settings.logs_dir, run_id=run_id)  # 07 §5
    bus = Bus(runner.events_path(settings.runs_dir, run_id))
    summary = asyncio.run(
        runner.run(run_id, sheets, concurrency=concurrency, store=store, bus=bus, commit=commit)
    )
    echo(
        f"{run_id}: {summary.status} | {summary.by_status} | ${summary.spent_usd:.4f} spent | "
        f"${summary.per_sheet_usd:.5f}/sheet | {summary.cached_share:.0%} cached"
    )
    if summary.paused_reason:
        echo(f"paused: {summary.paused_reason}")
    return BudgetStop.exit_code if summary.status == "paused_budget" else 0


# --- read-only commands -------------------------------------------------------------------------------------
def status(settings: config.Settings, run_id: str | None, echo: Echo) -> int:
    """`backlog status [RUN_ID]`: read-only, safe from a second terminal during a run (plan B2)."""
    if not settings.store_path.exists():
        echo("no runs yet")
        return 0
    store = Store.open(settings.store_path, readonly=True)
    try:
        if run_id is None:
            for r in store.rows(
                "SELECT id, status, corpus, spent_usd, started_at FROM runs ORDER BY started_at"
            ):
                echo(f"{r['id']} | {r['status']} | {r['corpus']} | ${r['spent_usd']:.4f} | {r['started_at']}")
            return 0
        run = store.run(run_id)
        if run is None:
            raise ConfigError(f"no run {run_id} in the store")
        s = store.run_summary(run_id)
        echo(f"{run_id} | {run['status']} | commit {run['commit_hash']} | {run['prompt_version']}")
        echo(f"commits: {describe_commits(run)}")
        echo(
            f"sheets {s['by_status']} | ${s['spent_usd']:.4f} spent | ${s['per_sheet_usd']:.5f}/sheet | "
            f"{s['cached_share']:.0%} cached"
        )
        for f in s["flags"]:
            echo(f"  {f['type']} / {f['cause']} / {f['status']}: {f['n']}")
        return 0
    finally:
        store.close()


def export(settings: config.Settings, run_id: str, *, include_queued: bool, echo: Echo) -> int:
    """`backlog export RUN_ID`: every TRD §4 export into DATA_DIR/exports/<run_id>/ ($0)."""
    store = _open_readonly(settings, run_id)
    try:
        out = exports.export_dir(settings, run_id)
        for path in exports.write_all(
            run_id, out, store=store, traces_dir=settings.traces_dir, include_queued=include_queued
        ):
            echo(str(path))
        return 0
    finally:
        store.close()


REPLAY_WARN_BYTES = 100_000_000  # plan U11: over ~100 MB, ask before the Phase 4 deploy


def replay_export(
    settings: config.Settings,
    run_id: str,
    *,
    demo_list: Path,
    out: Path,
    preview_motor: str | None,
    echo: Echo,
    values_only: bool = False,
    make_default: bool = False,
    start_only: bool = False,
) -> int:
    """`backlog replay-export RUN_ID`: one run's replay files (TRD §6) into `out/runs/RUN_ID/`, and
    `out/index.json` ($0). `start_only`: only that run's start.json (Phase 4 U12), other files untouched."""
    demo_list = demo_list if demo_list.is_absolute() else settings.repo_root / demo_list
    out = out if out.is_absolute() else settings.repo_root / out
    if start_only:
        folder = out / replay.RUNS / run_id
        if not (folder / "run.json").is_file():
            raise ConfigError(f"{folder} holds no exported run: export it first")
        store = _open_readonly(settings, run_id)
        try:
            replay.write_json(folder / "start.json", replay.start_info(settings, store, run_id))
        finally:
            store.close()
        echo(f"written {folder / 'start.json'}")
        return 0
    if not values_only and not demo_list.is_file():
        raise ConfigError(f"{demo_list} is missing: it lists the demo sheets that get page renders")
    store = _open_readonly(settings, run_id)
    try:
        demo = [] if values_only else replay.read_list(demo_list)
        counts = replay.export_replay(
            settings, store, run_id, out, demo, preview_motor=preview_motor or None,
            values_only=values_only, make_default=make_default,
        )  # fmt: skip
    finally:
        store.close()
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    echo(" | ".join(f"{k} {v}" for k, v in counts.items()) + f" | {size / 1e6:.1f} MB in {out}")
    if size > REPLAY_WARN_BYTES:
        echo(f"over {REPLAY_WARN_BYTES / 1e6:.0f} MB: ask Bhargavi before deploying (plan U11)")
    return 0


def register_load(settings: config.Settings, source: str, target: str | None, echo: Echo) -> int:
    """`backlog register-load dev | csv <file> | run <run_id> | --sealed` (TRD §2.6)."""
    store = open_store(settings)
    try:
        if source == "dev":
            rows = register.load_dev(settings.require("dev_dir"))
        elif source == "csv":
            if not target:
                raise ConfigError("register-load csv needs a file")
            rows = register.load_csv(Path(target))
        elif source == "run":
            if not target:
                raise ConfigError("register-load run needs a run id")
            rows = register.load_run(store, target)
        elif source == "sealed":
            rows = register.load_sealed(settings)  # refuses without eval/sealed.lock
        else:
            raise ConfigError(
                f"unknown register source {source!r}: dev, csv <file>, run <run_id> or --sealed"
            )
        n = store.add_register_rows(rows, sealed_lock=settings.sealed_lock)
    finally:
        store.close()
    echo(f"{n} register rows loaded ({source}) for {len({r['catalog'] for r in rows})} catalogs")
    return 0


BACKFILL_PROGRESS_EVERY = 250  # sheets between progress lines (~30 s on the full run)


def backfill_sheet_info(settings: config.Settings, run_id: str, echo: Echo) -> int:
    """`backlog backfill-sheet-info RUN_ID`: sheets.description, text_source and source_url from the PDFs,
    `PHASE0_DIR/cc/catalog_kinds.json` and the Common Crawl index ($0, no Ember call; Phase 3 U1)."""
    cc = settings.require("phase0_dir") / "cc"
    kinds_file, index_dir = cc / "catalog_kinds.json", cc / "index"
    kinds = json.loads(kinds_file.read_text(encoding="utf-8")) if kinds_file.is_file() else {}
    lines = (
        ln for f in sorted(index_dir.glob("*__products.jsonl")) for ln in f.read_text("utf-8").splitlines()
    )
    urls = sheet_info.source_urls(lines) if index_dir.is_dir() else {}
    if not kinds:
        echo(f"no {kinds_file}: descriptions come from the packet header only")
    if not urls:
        echo(f"no Common Crawl index in {index_dir}: source_url stays empty")
    store = open_store(settings)
    counts: dict[str, int] = {}
    try:
        if store.run(run_id) is None:
            raise ConfigError(f"no run {run_id} in the store")
        sheets = store.sheets(run_id)
        for n, s in enumerate(sheets, 1):
            pdf = Path(s["path"])
            if not pdf.is_file():
                counts["pdf missing"] = counts.get("pdf missing", 0) + 1
                continue
            packet = intake.packet_text(pdf)
            source = sheet_info.text_source(pdf, packet)
            url = urls.get(s["catalog_file"])
            store.set_sheet_info(
                s["id"],
                description=sheet_info.description(packet, s["catalog_file"], kinds),
                text_source=source,
                source_url=url,
            )
            counts[source] = counts.get(source, 0) + 1
            counts["with url"] = counts.get("with url", 0) + (url is not None)
            if n % BACKFILL_PROGRESS_EVERY == 0:
                echo(f"  {n}/{len(sheets)} sheets")
    finally:
        store.close()
    echo(f"{run_id}: {', '.join(f'{k} {v}' for k, v in counts.items())} ($0, no Ember call)")
    return 0


def rederive(settings: config.Settings, run_id: str, *, commit: str, echo: Echo) -> int:
    """`backlog rederive RUN_ID`: normalise, flag filters and register compare again on the stored answers,
    with this commit's code ($0, no Ember call); runs.commits records it (Bhargavi, Nov 29)."""
    store = open_store(settings)
    try:
        run = store.run(run_id)
        if run is None:
            raise ConfigError(f"no run {run_id} in the store")
        manifests = intake.load_manifests(
            settings.require("corpus_manifest"), settings.require("dc_manifest")
        )
        refs = {
            s["id"]: SheetRef(
                s["catalog_file"], Path(s["path"]), intake.manifest_motor_type(s["catalog_file"], manifests)
            )
            for s in store.sheets(run_id)
            if s["status"] != "unsupported"
        }
        n = runner.rederive(store, run_id, refs, commit=commit)
    finally:
        store.close()
    echo(f"{run_id}: {n} done sheets re-derived with commit {commit} ($0, no Ember call)")
    return 0


def register_compare(settings: config.Settings, run_id: str, echo: Echo, source: str | None = None) -> int:
    """`backlog register-compare RUN_ID [--source S]`: rules 1-4 again on stored results, code only ($0,
    TRD §2.6); with --source only that register's rows (revisions: `run:<run_id>`)."""
    store = open_store(settings)
    try:
        if store.run(run_id) is None:
            raise ConfigError(f"no run {run_id} in the store")
        if source is not None and not store.rows("SELECT 1 FROM register WHERE source = ? LIMIT 1", source):
            raise ConfigError(f"no register rows with source {source!r}: load them first (register-load)")
        sheets, flags = register.compare_run(store, run_id, source)
    finally:
        store.close()
    against = f" against {source}" if source else ""
    echo(f"{run_id}: {sheets} sheets compared{against}, {flags} register flags")
    return 0


def show(
    settings: config.Settings,
    run_id: str,
    *,
    motor_type: str | None,
    sample: int | None,
    seed: int,
    out: Path | None,
    echo: Echo,
) -> int:
    """`backlog show RUN_ID` (plan B1): per sheet, what Ember read and why, for hand inspection ($0)."""
    store = _open_readonly(settings, run_id)
    try:
        sheets = [s for s in store.sheets(run_id) if motor_type is None or s["motor_type"] == motor_type]
        if sample is not None and sample < len(sheets):
            sheets = sorted(random.Random(seed).sample(sheets, sample), key=lambda s: s["id"])
        text = sheet_markdown(store, run_id, sheets, motor_type=motor_type, sample=sample, seed=seed)
    finally:
        store.close()
    if out is not None:
        out.write_text(text, encoding="utf-8")
        echo(f"{len(sheets)} sheets written to {out}")
    else:
        echo(text)
    return 0


def sheet_markdown(
    store: Store,
    run_id: str,
    sheets: list[dict[str, Any]],
    *,
    motor_type: str | None,
    sample: int | None,
    seed: int,
) -> str:
    """Markdown for `show`: catalog, motor type + source, the 15 fields, every flag, the tool calls, cost."""
    head = f"# {run_id}: {len(sheets)} sheets" + (f", motor type {motor_type}" if motor_type else "")
    head += f", random sample of {sample} (seed {seed})" if sample is not None else ""
    out = [head, ""]
    for s in sheets:
        out += [
            f"## {s['catalog_file']} (sheet {s['id']}, {s['status']})",
            "",
            f"- PDF: `{s['path']}` | pages {s['pages']} | text layer {s['has_text']}",
            f"- motor type **{s['motor_type']}** (source {s['motor_type_source']}) | explosion-proof "
            f"{s['explosion_proof']} | catalog read {s['catalog_extracted']}",
            f"- {s['turns']} turns, {s['n_tool_calls']} tool calls, ${(s['cost_usd'] or 0):.5f}, "
            f"{s['seconds']} s" + (f" | error: {s['error']}" if s["error"] else ""),
            "",
            "| field | value (as read) | normalised | unit | page | state | image | judged | register |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for f in store.rows("SELECT * FROM fields WHERE sheet_id = ? ORDER BY field", s["id"]):
            out.append(
                f"| {f['field']} | {f['value_raw']} | {f['value_norm']} | {f['unit']} | {f['page']} | "
                f"{f['state']} | {'yes' if f['from_image'] else ''} | {'yes' if f['judgement'] else ''} | "
                f"{f['register_value'] or ''} |"
            )
        flags = store.rows("SELECT * FROM flags WHERE sheet_id = ? ORDER BY id", s["id"])
        out += ["", "Flags:" if flags else "Flags: none"]
        out += [
            f"- {f['type']} / {f['cause']} ({f['status']}, {f['source']}) on {f['field']}: chosen "
            f"{f['chosen_value']!r} (p{f['chosen_page']}) vs {f['other_value']!r} (p{f['other_page']}) — "
            f"{f['detail']}"
            for f in flags
        ]
        calls = store.rows("SELECT turn, tool, note FROM tool_calls WHERE sheet_id = ? ORDER BY id", s["id"])
        out += [
            "",
            "Tool calls: " + ("; ".join(f"t{c['turn']} {c['tool']}: {c['note']}" for c in calls) or "none"),
            "",
        ]
    return "\n".join(out) + "\n"


# --- cross-vendor set (Phase 4 U2) --------------------------------------------------------------------------
XV_MANIFEST = eval_xvendor.MANIFEST
XV_COLUMNS = ("code", "layout", "brand", "keyed", "demo_card", "intake_ok", "pages", "sha256", "url", "path")


def xvendor_urls(settings: config.Settings, run_id: str, echo: Echo) -> int:
    """`backlog xvendor-urls RUN_ID`: sheets.source_url of a cross-vendor run from eval/xvendor/manifest.csv
    (each vendor PDF's own URL, recorded by xvendor-list), so the replay links it (02 §5). Only source_url
    changes. $0, no Ember."""
    store = open_store(settings)
    try:
        run = store.run(run_id)
        if run is None or run["corpus"] != "xvendor":
            raise ConfigError(f"{run_id} is not a cross-vendor run in the store")
        manifest = settings.repo_root / XV_MANIFEST
        if not manifest.is_file():
            raise ConfigError(f"{XV_MANIFEST} is missing: run `backlog xvendor-list` first")
        with manifest.open(encoding="utf-8", newline="") as fh:
            rows = list(csv.DictReader(fh))
        names = corpus.xvendor_run_names(rows)
        urls = {name: r["url"] for r, name in zip(rows, names, strict=True) if r["url"]}
        sheets = store.sheets(run_id)
        missing = [s["catalog_file"] for s in sheets if s["catalog_file"] not in urls]
        if missing:
            raise ConfigError(f"no URL in {XV_MANIFEST} for {len(missing)} sheets: {', '.join(missing[:5])}")
        for s in sheets:
            store.set_source_url(s["id"], urls[s["catalog_file"]])
    finally:
        store.close()
    echo(f"{run_id}: source_url set on {len(sheets)} sheets from {XV_MANIFEST} ($0, no Ember call)")
    return 0


def xvendor_list(settings: config.Settings, echo: Echo) -> int:
    """`backlog xvendor-list`: the cross-vendor motor sheets by the written rule (corpus.classify_xvendor),
    the keyed draw and the WEG demo card (seed 20261130), into eval/xvendor/manifest.csv ($0, no Ember).
    Problems that need Bhargavi stop it before any draw or write."""
    phase0 = settings.require("phase0_dir")
    extra = phase0 / "cc" / "extra"
    index_lines: list[str] = []
    for index in sorted((phase0 / "cc" / "index").glob("*__extra_*.jsonl")):
        index_lines += index.read_text(encoding="utf-8").splitlines()
    urls = sheet_info.extra_urls(index_lines)  # the newest capture per file, across every crawl
    rows: dict[str, dict[str, Any]] = {}
    unreadable = 0
    for pdf, digest in intake.dedupe(sorted(extra.rglob("*.pdf", case_sensitive=False))):
        window = corpus.XV_PAGES_TECO if pdf.parent.name.upper() == "TECO" else corpus.XV_PAGES
        text = corpus.first_pages_text(pdf, window)
        if not text:
            unreadable += 1
            continue
        sheet = corpus.classify_xvendor(pdf.parent.name, pdf.stem, text)
        if sheet is None:
            continue
        if sheet.key in rows:  # one motor can have a cut sheet and a data sheet: keys differ by layout
            echo(f"duplicate {sheet.key}: {pdf.name} skipped, {rows[sheet.key]['path']} kept")
            continue
        rows[sheet.key] = {
            "sheet": sheet,
            "pages": intake.info(pdf).pages,
            "sha256": digest,
            "url": urls.get(pdf.name.lower(), ""),
            "path": pdf.relative_to(phase0).as_posix(),
        }
    perf = corpus.teco_perf_duplicates(r["sheet"] for r in rows.values())
    for key in sorted(perf):
        echo(f"dropped {key}: repeats page 2 of its TECO submittal (same motor)")
        del rows[key]
    for r in rows.values():  # can the frozen intake read the packet Ember would get? (all its pages)
        r["intake_ok"] = _intake_reads(phase0 / r["path"])
    not_read = frozenset(k for k, r in rows.items() if not r["intake_ok"])
    sheets = [r["sheet"] for r in rows.values()]
    weg_with_url = [k for k, r in rows.items() if r["sheet"].layout == "weg" and r["url"]]
    problems = corpus.xvendor_problems(sheets) + ([] if weg_with_url else ["no WEG sheet has a vendor URL"])
    if problems:
        raise ConfigError("ask Bhargavi before keying (nothing written): " + "; ".join(problems))
    keyed = corpus.draw_keyed(sheets, unreadable=not_read)
    demo = corpus.pick_demo_card(weg_with_url)
    out = settings.repo_root / XV_MANIFEST
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh, lineterminator="\n")
        writer.writerow(XV_COLUMNS)
        for key in sorted(rows, key=lambda k: (rows[k]["sheet"].layout, rows[k]["sheet"].brand, k)):
            r, sh = rows[key], rows[key]["sheet"]
            flags = ["y" if key in keyed else "", "y" if key == demo else "", "y" if r["intake_ok"] else "n"]
            writer.writerow(
                [sh.code, sh.layout, sh.brand, *flags, r["pages"], r["sha256"], r["url"], r["path"]]
            )
    counts: dict[tuple[str, str], list[int]] = {}
    for sh in sheets:
        c = counts.setdefault((sh.layout, sh.brand), [0, 0])
        c[0] += 1
        c[1] += sh.key in keyed
    for (layout, brand), (n, k) in sorted(counts.items()):
        echo(f"{layout:13} {brand:13} {n:3} sheets, {k:2} keyed")
    echo(f"total {len(rows)} sheets, {len(keyed)} keyed, {len(weg_with_url)} WEG with a vendor URL; "
         f"{unreadable} PDFs unreadable (skipped); WEG demo card {demo}")  # fmt: skip
    for layout in sorted({sh.layout for sh in sheets}):
        bad = sorted(rows[k]["sheet"].code for k in not_read if rows[k]["sheet"].layout == layout)
        n = sum(1 for sh in sheets if sh.layout == layout)
        if bad:
            read = f"{n - len(bad)}/{n}"
            echo(f"frozen intake reads {read} {layout}; not read (run, never keyed): {', '.join(bad)}")
    echo(f"dropped {len(perf)} TECO PERF duplicates; wrote {out}")
    return 0


def _intake_reads(pdf: Path) -> bool:
    """True if the frozen intake builds this PDF's packet (a pypdf error makes it an error sheet in a run)."""
    try:
        intake.packet_text(pdf)
    except Exception:  # any intake failure means "not readable", reported per sheet
        return False
    return True


def xvendor_templates(settings: config.Settings, echo: Echo) -> int:
    """`backlog xvendor-templates`: an empty key per keyed cross-vendor sheet, with label pages ($0)."""
    written = eval_xvendor.write_templates(settings)
    total = len(eval_xvendor.keyed_rows(settings.repo_root))
    echo(f"{len(written)} templates written, {total - len(written)} already there; {total} keyed sheets")
    echo(f"fill them in {settings.repo_root / eval_xvendor.KEYS_DIR}, then run `backlog xvendor-seal`")
    return 0


def xvendor_seal(settings: config.Settings, echo: Echo) -> int:
    """`backlog xvendor-seal`: refuse unfinished keys, else write eval/xvendor/SEALS.md once ($0)."""
    digest, n = eval_xvendor.seal(settings)
    echo(f"sealed {n} keys: SHA-256 {digest}")
    echo("commit and push eval/xvendor/keys/ and eval/xvendor/SEALS.md before the cross-vendor run")
    return 0


# --- F12: Ember explains each register mismatch (TRD §2.7, Phase 4 U9) --------------------------------------
EXPLAIN_STOP_USD = 0.25  # hard stop for one explain-mismatches command (Phase 4 plan U9)
EST_USD_PER_EXPLAIN = (
    0.002  # one call, the whole packet in, two sentences out; rounded up (plan: 62 ≈ $0.10-0.15)
)
REGISTER_IN_DETAIL = re.compile(r"register \((.+?)\) says")  # register._compare_source's detail


def explain_mismatches(
    settings: config.Settings, run_id: str, *, yes: bool, echo: Echo, confirm: Confirm
) -> int:
    """`backlog explain-mismatches --run RUN_ID`: one Ember call per register_mismatch flag of the run with
    no explanation yet (not the info ones: register_partial / enclosure_naming agree with the register).
    COSTS MONEY: prints the count and estimate, asks unless --yes, stops before a call that could pass $0.25
    for this command. Refused if any flag was explained with another prompt text.
    Exit 0 = all explained; 3 = stopped at the $0.25 or the $8.00 limit; 4 = a hang ended it, or some flags
    failed (each is retried by the next command)."""
    tag = explain_prompt.explain_version_tag()
    store = open_store(settings)
    try:
        if store.run(run_id) is None:
            raise ConfigError(f"no run {run_id} in the store")
        flags = store.rows(
            "SELECT f.id, f.field, f.chosen_value, f.chosen_page, f.other_value, f.detail, f.explain_version,"
            " s.path FROM flags f JOIN sheets s ON s.id = f.sheet_id WHERE s.run_id = ?"
            " AND f.type = 'register_mismatch' AND f.status != 'info' ORDER BY f.id",
            run_id,
        )
        other = sorted({f["explain_version"] for f in flags if f["explain_version"] not in (None, tag)})
        if other:
            raise ConfigError(
                f"{run_id} has explanations from {', '.join(other)}, not {tag}: a changed prompt can't resume"
            )
        todo = [f for f in flags if f["explain_version"] is None]
        est = len(todo) * EST_USD_PER_EXPLAIN
        left = config.BUDGET_STOP_USD - ember.Ledger(settings.ledger_path).spent
        echo(
            f"explain {run_id} | {explain_prompt.EXPLAIN_VERSION} sha256 {explain_prompt.explain_sha()[:12]}"
            f" | register mismatches {len(flags)} | explained already {len(flags) - len(todo)}"
            f" | to explain {len(todo)}"
        )
        echo(
            f"estimate ${est:.4f} ({len(todo)} x ${EST_USD_PER_EXPLAIN}) | stop for this command"
            f" ${EXPLAIN_STOP_USD:.2f} | budget left before the $8.00 stop ${left:.4f}"
        )
        if not todo:
            echo("nothing to explain")
            return 0
        if min(est, EXPLAIN_STOP_USD) > left:
            raise BudgetStop(f"estimate ${est:.4f} is above the ${left:.4f} left")
        if not yes and not confirm("Explain these mismatches? It costs money."):
            echo("not started")
            return 0
        setup_logging(log_dir=settings.logs_dir, run_id=run_id)
        done, failed, spent, stop = asyncio.run(_explain_all(store, run_id, todo, echo))
    finally:
        store.close()
    left_over = len(todo) - done - failed
    echo(f"{run_id}: {done} explained, {failed} failed, {left_over} not tried | ${spent:.4f} spent")
    if stop is not None:
        return stop
    return EmberError.exit_code if failed else 0


async def _explain_all(
    store: Store, run_id: str, todo: list[dict[str, Any]], echo: Echo
) -> tuple[int, int, float, int | None]:
    """(explained, failed, spent, exit code if it stopped early)."""
    done, failed, stop = 0, 0, None
    async with ember.session(run_id=run_id) as s:
        for f in todo:
            spent = sum(s.by_sheet.values())
            found = REGISTER_IN_DETAIL.search(f["detail"] or "")
            source = queue_view.source_label(store.conn, found.group(1)) if found else "register"
            try:
                result = await agent.explain_mismatch(
                    run_id=run_id,
                    flag_id=f["id"],
                    field=f["field"],
                    sheet_value=f["chosen_value"],
                    sheet_page=f["chosen_page"],
                    register_value=f["other_value"],
                    register_source=source,
                    pdf=Path(f["path"]),
                    max_usd=EXPLAIN_STOP_USD - spent,
                )
            except BudgetStop as exc:  # the $0.25 for this command, or the project's $8.00 (ember.call)
                echo(f"stopped before flag {f['id']}: {exc}")
                stop = BudgetStop.exit_code
                break
            except EmberHang as exc:  # two timeouts in a row: the API is down; don't wait out every flag
                failed += 1
                echo(f"stopped at flag {f['id']}: {exc}")
                stop = EmberHang.exit_code
                break
            except (EmberError, SchemaError, OSError) as exc:  # this flag only (OSError: its PDF is gone)
                failed += 1
                echo(f"flag {f['id']}: not explained ({exc})")
                continue
            store.set_explanation(f["id"], result)
            done += 1
            check = "verified" if result["verified"] else "unverified"
            echo(f"flag {f['id']} {f['field']}: {result['reason']} (page {result['page']}, {check})")
        return done, failed, sum(s.by_sheet.values()), stop


# --- baseline (Phase 4 U5) ---------------------------------------------------------------------------------
AGENT_CODE = (*FROZEN_FILES, "backlog/agent.py", "backlog/config.py")  # what shapes the agent's requests


def agent_run_label(repo: Path, run_id: str) -> tuple[str, str]:
    """A saved eval-dev run's prompt version, verified (Bhargavi, Nov 30): its commit (`eval-dev-<commit>`)
    must hold PROMPT_VERSION = a tag whose prompt, tools, physics, intake, agent and config are
    byte-identical to the commit's. Returns (label, how it was checked)."""
    commit = run_id.removeprefix("eval-dev-")
    config_py = _git(repo, "show", f"{commit}:backlog/config.py")
    found = re.search(r'^PROMPT_VERSION = "([^"]+)"', config_py.stdout, re.MULTILINE)
    if config_py.returncode or not found:
        return "prompt version not verified", f"no PROMPT_VERSION readable at commit {commit}"
    tag = found.group(1)

    def blob(ref: str, f: str) -> str | None:
        found = _git(repo, "rev-parse", f"{ref}:{f}")
        return None if found.returncode else found.stdout.strip()

    differ = [f for f in AGENT_CODE if blob(commit, f) is None or blob(tag, f) != blob(commit, f)]
    if differ:
        return "prompt version not verified", f"{', '.join(differ)} at {commit} differ from tag {tag}"
    return f"{tag}, one run", (
        f"commit {commit} has PROMPT_VERSION {tag}; {', '.join(AGENT_CODE)} are byte-identical"
        f" (git blob ids) to tag {tag}"
    )


def baseline(settings: config.Settings, *, dev_run: str, sealed_run: str, echo: Echo) -> int:
    """`backlog baseline --dev-run R --sealed-run R`: the template parser vs the agent on dev + sealed, same
    keys and scorer; writes eval/baseline/<code>.json and eval/baseline_results.md. $0, no model."""
    from backlog.evals import eval_baseline  # here: eval_baseline → eval_sealed → commands (FROZEN_FILES)

    dev = eval_baseline.score_dev(settings, dev_run)
    store = Store.open(settings.store_path, readonly=True)
    try:
        sealed = eval_baseline.score_sealed(settings, store, sealed_run)
    finally:
        store.close()
    dev_label, dev_check = agent_run_label(settings.repo_root, dev_run)
    sealed_label = f"{eval_baseline.sealed_prompt(settings, sealed_run)}, the run eval-sealed scored"
    checks = [
        f"- dev `{dev_run}`: {dev_check}",
        f"- sealed `{sealed_run}`: the run named in eval/sealed.lock; eval-sealed verified its frozen files.",
    ]
    results, n = eval_baseline.write(
        settings, {"dev": dev, "sealed": sealed}, {"dev": dev_label, "sealed": sealed_label}, checks
    )
    for name, items in (("dev", dev), ("sealed", sealed)):
        total, ok, *_ = eval_baseline.totals([i.baseline_labels for i in items])
        a_total, a_ok, *_ = eval_baseline.totals([i.agent_labels for i in items])
        if not total:
            raise ConfigError(f"{name}: no field scored")
        echo(f"{name}: {len(items)} sheets | baseline {ok}/{total} ({ok / total:.1%})"
             f" | agent {a_ok}/{a_total} ({a_ok / a_total:.1%})")  # fmt: skip
    echo(f"{n} sheet files in {eval_baseline.OUT_DIR}/ | {results}")
    return 0


# --- flag precision sample (Phase 4 U7, TRD §7) ------------------------------------------------------------
def flag_sample(settings: config.Settings, run_id: str, *, score: bool, echo: Echo) -> int:
    """`backlog flag-sample --run R`: draw the 30 flags once (eval/flag_sample.csv + .md);
    `--score`: precision from the marked CSV (eval/flag_precision.md). $0, no model."""
    from backlog.evals import flag_sample as fs

    repo = settings.repo_root
    if score:
        store = Store.open(settings.store_path, readonly=True)
        try:
            finding = fs.finding_text(store, run_id)
        finally:
            store.close()
        real, marked, sampled = fs.write_score(repo, run_id, finding)
        share = f" ({real / marked:.0%})" if marked else ""
        left = sampled - marked
        echo(f"{real} of {marked} marked flags are real{share} | {left} unmarked | {fs.RESULTS_NAME}")
        return 0
    store = Store.open(settings.store_path, readonly=True)
    try:
        commit, _dirty = commit_of(repo)
        pool, n = fs.write_sample(repo, store, run_id, commit)
    finally:
        store.close()
    echo(
        f"{n} of {pool} queued flags drawn (seed {fs.SEED}) | {fs.CSV_NAME} (mark `real` y/n) | {fs.MD_NAME}"
    )
    return 0
