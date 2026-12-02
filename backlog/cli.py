"""`backlog` command line (04-TRD §1.2): eval-dev (Phase 1); run, status, show, export, register-load,
register-compare (Phase 2 U8). The work is in backlog/commands.py; this file maps options and exit codes.

User-facing output goes through typer.echo (07 §5: no print elsewhere). BacklogError exit codes per 07 §4.
"""

import logging
from collections.abc import Callable
from pathlib import Path

import typer

from backlog import commands, config
from backlog.errors import BacklogError, ConfigError
from backlog.evals import eval_dev, eval_sealed
from backlog.logging_setup import setup_logging

app = typer.Typer(
    add_completion=False, no_args_is_help=True, help="Datasheet Backlog: one Muse Ember agent per sheet."
)


@app.callback()
def main() -> None:
    """Datasheet Backlog. Commands that cost money say so in their help."""


@app.command("eval-dev")
def eval_dev_command(
    limit: int | None = typer.Option(
        None, "--limit", min=1, help="Only the first N dev sheets (smoke test)."
    ),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show sheets, estimate and budget; no API call."),
    pdf_source: str = typer.Option(
        "dev", "--pdf-source", help="dev, or corpus: the dev motors that are in the corpus, from corpus PDFs."
    ),
    compare: str | None = typer.Option(
        None, "--compare", help="With --pdf-source corpus: the dev-PDF eval-dev run id to compare with."
    ),
) -> None:
    """Agent on the 26 dev sheets; writes eval/dev_<commit>.md. COSTS MONEY (~$0.03) unless --dry-run."""
    setup_logging(log_dir=None, run_id=None)  # console; eval-dev adds DATA_DIR/logs/<run_id>.jsonl (07 §5)
    try:
        code = eval_dev.run(
            limit=limit, dry_run=dry_run, echo=typer.echo, pdf_source=pdf_source, compare=compare
        )
    except BacklogError as exc:
        logging.getLogger(__name__).debug("eval-dev failed", exc_info=True)
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(exc.exit_code) from exc
    raise typer.Exit(code)


def _run_command(name: str, fn: Callable[[], int]) -> None:
    """Run a command; BacklogError → its exit code (07 §4) with the message on stderr."""
    setup_logging(log_dir=None, run_id=None)
    try:
        code = fn()
    except BacklogError as exc:
        logging.getLogger(__name__).debug("%s failed", name, exc_info=True)
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(exc.exit_code) from exc
    raise typer.Exit(code)


@app.command("run")
def run_command(
    corpus: str | None = typer.Option(
        None,
        "--corpus",
        help="baldor (3,433 motors), dev (26) or xvendor (cross-vendor, eval/xvendor/manifest.csv).",
    ),
    folder: Path | None = typer.Option(
        None, "--folder", help="Any folder of PDFs (non-motor PDFs: unsupported)."
    ),
    trial: int | None = typer.Option(None, "--trial", min=1, help="A deterministic trial of N sheets."),
    seed: int = typer.Option(20261128, "--seed", help="Trial seed."),
    include_dc: int = typer.Option(
        0, "--include-dc", min=0, help="Trial sheets from the DC-or-unclear list."
    ),
    exclude_sealed: bool = typer.Option(
        False, "--exclude-sealed", help="Trial: leave out the 200 sealed motors."
    ),
    exclude_dev: bool = typer.Option(False, "--exclude-dev", help="Trial: leave out the 26 dev motors."),
    resume: str | None = typer.Option(
        None, "--resume", help="Resume RUN_ID (done sheets are never re-sent)."
    ),
    concurrency: int = typer.Option(config.CONCURRENCY, "--concurrency", min=1, help="Sheets at a time."),
    yes: bool = typer.Option(False, "--yes", help="Don't ask before starting."),
) -> None:
    """Run the agent on a corpus or folder. COSTS MONEY: prints the estimate and asks first (unless --yes)."""
    settings = config.get_settings()

    def go() -> int:
        commit = commands.require_clean(settings.repo_root)
        if resume is not None and (corpus or folder or trial is not None):
            raise ConfigError(
                "--resume takes no --corpus/--folder/--trial: the run's sheets are in the store"
            )
        if resume is not None:
            return commands.resume(settings, resume, concurrency=concurrency, echo=typer.echo, commit=commit)
        selection = commands.select(
            settings,
            corpus_name=corpus,
            folder=folder,
            trial=trial,
            seed=seed,
            include_dc=include_dc,
            exclude_sealed=exclude_sealed,
            exclude_dev=exclude_dev,
        )
        run_id = commands.run_id_for(selection, commit, trial, folder)
        return commands.start(
            settings,
            selection,
            commit=commit,
            run_id=run_id,
            concurrency=concurrency,
            yes=yes,
            echo=typer.echo,
            confirm=typer.confirm,
        )

    _run_command("run", go)


@app.command("status")
def status_command(run_id: str | None = typer.Argument(None, help="A run id; omit to list runs.")) -> None:
    """Run status (read-only; works from a second terminal during a run). $0."""
    _run_command("status", lambda: commands.status(config.get_settings(), run_id, typer.echo))


@app.command("show")
def show_command(
    run_id: str = typer.Argument(..., help="The run to inspect."),
    motor_type: str | None = typer.Option(None, "--motor-type", help="AC, DC or unknown."),
    sample: int | None = typer.Option(None, "--sample", min=1, help="A random sample of N sheets."),
    seed: int = typer.Option(20261128, "--seed", help="Sample seed."),
    out: Path | None = typer.Option(None, "--out", help="Write markdown to this file."),
) -> None:
    """Per sheet: fields, flags, tool calls and cost, for checking against the PDFs. $0."""
    _run_command(
        "show",
        lambda: commands.show(
            config.get_settings(),
            run_id,
            motor_type=motor_type,
            sample=sample,
            seed=seed,
            out=out,
            echo=typer.echo,
        ),
    )


@app.command("export")
def export_command(
    run_id: str = typer.Argument(...),
    include_queued: bool = typer.Option(
        False,
        "--include-queued",
        help=(
            "Also write maximo_incl_unverified.csv/.xlsx (queued values too, REVIEW_STATUS column);"
            " a snapshot: the API keeps its own copy."
        ),
    ),
) -> None:
    """Register CSV/XLSX, Maximo CSV, queue CSV, report.md, public trace into DATA_DIR/exports/RUN_ID. $0."""
    _run_command(
        "export",
        lambda: commands.export(
            config.get_settings(), run_id, include_queued=include_queued, echo=typer.echo
        ),
    )


@app.command("replay-export")
def replay_export_command(
    run_id: str = typer.Argument(...),
    pages: Path = typer.Option(
        Path("replay/pages.txt"), "--pages", help="Demo sheets with page renders (repo-relative)."
    ),
    out: Path = typer.Option(
        Path("web/public/replay"), "--out", help="Where the replay files go, replaced (repo-relative)."
    ),
    preview_motor: str = typer.Option(
        "CEBM3710T", "--preview-motor", help="The Export preview's motor ('' for none)."
    ),
    values_only: bool = typer.Option(
        False, "--values-only", help="No renders, source lines or traces (the cross-vendor run, 02 §5)."
    ),
    make_default: bool = typer.Option(False, "--default", help="The run the replay opens on."),
    start_only: bool = typer.Option(
        False, "--start-only", help="Only the run's start.json (the Start screen's numbers), into its folder."
    ),
) -> None:
    """One run's replay files (TRD §6) into OUT/runs/RUN_ID/ + OUT/index.json: events, sheets, queue,
    exports, demo pages. Other runs already there are kept. $0."""

    def go() -> int:  # settings read inside, so a bad .env is reported like every other command's error
        settings = config.get_settings()
        return commands.replay_export(
            settings, run_id, demo_list=pages, out=out, preview_motor=preview_motor, echo=typer.echo,
            values_only=values_only, make_default=make_default, start_only=start_only,
        )  # fmt: skip

    _run_command("replay-export", go)


@app.command("xvendor-list")
def xvendor_list_command() -> None:
    """Cross-vendor motor sheets by the written rule, the keyed draw and the WEG demo card into
    eval/xvendor/manifest.csv (Phase 4 U2). $0, no Ember."""
    _run_command("xvendor-list", lambda: commands.xvendor_list(config.get_settings(), echo=typer.echo))


@app.command("xvendor-urls")
def xvendor_urls_command(run_id: str = typer.Argument(...)) -> None:
    """A cross-vendor run's vendor PDF URLs from eval/xvendor/manifest.csv into the store (the replay links
    them; Phase 4 U6b). Only source_url changes. $0, no Ember."""
    _run_command("xvendor-urls", lambda: commands.xvendor_urls(config.get_settings(), run_id, typer.echo))


@app.command("xvendor-templates")
def xvendor_templates_command() -> None:
    """An empty key per keyed cross-vendor sheet, with the pages showing each field's labels. $0."""
    _run_command(
        "xvendor-templates", lambda: commands.xvendor_templates(config.get_settings(), echo=typer.echo)
    )


@app.command("xvendor-seal")
def xvendor_seal_command() -> None:
    """Refuse unfinished keys; else write eval/xvendor/SEALS.md (once). $0."""
    _run_command("xvendor-seal", lambda: commands.xvendor_seal(config.get_settings(), echo=typer.echo))


@app.command("register-load")
def register_load_command(
    source: str | None = typer.Argument(None, help="dev, csv (then FILE) or run (then RUN_ID)."),
    target: str | None = typer.Argument(
        None, help="The CSV (catalog,field,value,source), or the run whose accepted values load."
    ),
    sealed: bool = typer.Option(
        False, "--sealed", help="The 200 sealed keys; refused without eval/sealed.lock."
    ),
) -> None:
    """Load register rows: dev keys, a plant CSV, a run's accepted values, or (after the seal lock) the
    sealed keys. $0."""
    which = "sealed" if sealed else (source or "")
    _run_command(
        "register-load", lambda: commands.register_load(config.get_settings(), which, target, typer.echo)
    )


@app.command("explain-mismatches")
def explain_mismatches_command(
    run: str = typer.Option(..., "--run", help="The run whose register mismatches Ember explains."),
    yes: bool = typer.Option(False, "--yes", help="Don't ask before starting."),
) -> None:
    """F12: one Ember call per register mismatch (explain-v1). COSTS MONEY: prints the estimate, asks first
    (unless --yes), stops at $0.25 for the command."""
    settings = config.get_settings()

    def go() -> int:
        commands.require_clean(settings.repo_root)  # the explanations tie to a commit (CLAUDE.md §5)
        return commands.explain_mismatches(settings, run, yes=yes, echo=typer.echo, confirm=typer.confirm)

    _run_command("explain-mismatches", go)


@app.command("baseline")
def baseline_command(
    dev_run: str = typer.Option(..., "--dev-run", help="The saved eval-dev run whose answers are compared."),
    sealed_run: str = typer.Option(..., "--sealed-run", help="The full run eval-sealed scored."),
) -> None:
    """The template parser (no model) vs the agent on dev + sealed, same keys and scorer. $0."""
    _run_command(
        "baseline",
        lambda: commands.baseline(
            config.get_settings(), dev_run=dev_run, sealed_run=sealed_run, echo=typer.echo
        ),
    )


@app.command("flag-sample")
def flag_sample_command(
    run: str = typer.Option(..., "--run", help="The run whose queued flags are sampled (TRD §7)."),
    score: bool = typer.Option(False, "--score", help="Score the marked eval/flag_sample.csv instead."),
) -> None:
    """Draw 30 queued flags once for hand-checking, or score the marked sample. $0."""
    _run_command(
        "flag-sample",
        lambda: commands.flag_sample(config.get_settings(), run, score=score, echo=typer.echo),
    )


@app.command("register-compare")
def register_compare_command(
    run_id: str = typer.Argument(...),
    source: str | None = typer.Option(
        None, "--source", help="Only this register source, e.g. run:full-42060e7 (revisions)."
    ),
) -> None:
    """Re-run the register compare on a run's stored results (code only). $0."""
    _run_command(
        "register-compare",
        lambda: commands.register_compare(config.get_settings(), run_id, typer.echo, source),
    )


@app.command("eval-sealed")
def eval_sealed_command(
    run: str = typer.Option(..., "--run", help="The full run (full-<commit>) to score."),
) -> None:
    """Score the full run on the 200 sealed keys ONCE: eval/sealed_results.md + eval/sealed.lock. $0."""
    settings = config.get_settings()

    def go() -> int:
        commands.require_clean(settings.repo_root)  # the scorer that runs is HEAD's: clean and frozen
        commands.check_frozen(settings.repo_root, commands.FROZEN_FILES_SEALED)  # HEAD's score.py too
        results, lock = eval_sealed.run(settings, run)
        typer.echo(f"written {results} and {lock}; commit both with the key file (CLAUDE.md §2.4), then push")
        return 0

    _run_command("eval-sealed", go)


@app.command("eval-xvendor")
def eval_xvendor_command(
    run: str = typer.Option(..., "--run", help="The cross-vendor run (xvendor-<commit>) to score."),
) -> None:
    """Score the cross-vendor run on the 50 sealed keys ONCE: eval/xvendor_results.md + eval/xvendor.lock.
    $0, no Ember."""
    from backlog.evals import xvendor_score

    settings = config.get_settings()

    def go() -> int:
        commands.require_clean(settings.repo_root)  # the scorer that runs is HEAD's: clean and frozen
        commands.check_frozen(settings.repo_root, commands.FROZEN_FILES_SEALED)
        results, lock = xvendor_score.run(settings, run)
        typer.echo(f"written {results} and {lock}; commit both, then push")
        return 0

    _run_command("eval-xvendor", go)


@app.command("cost-summary")
def cost_summary_command(
    full_run: str = typer.Option("full-42060e7", "--full-run", help="The full run for $/sheet."),
) -> None:
    """eval/cost.md from the ledger: project total, per run, tokens by type, $/sheet and per 1,000. $0."""
    from backlog.evals import cost_summary

    settings = config.get_settings()

    def go() -> int:
        typer.echo(f"written {cost_summary.write(settings, full_run)}")
        return 0

    _run_command("cost-summary", go)


@app.command("page-citations")
def page_citations_command(
    dev_run: str = typer.Option("eval-dev-c7ac409", "--dev-run", help="The saved eval-dev run to measure."),
) -> None:
    """eval/page_citations.md: is each cited value visibly printed on the cited page (dev, flag sample).

    $0."""

    from backlog.evals import page_citations

    settings = config.get_settings()

    def go() -> int:

        typer.echo(f"written {page_citations.write(settings, dev_run)}")

        return 0

    _run_command("page-citations", go)


@app.command("phase0-record")
def phase0_record_command() -> None:
    """eval/ablations.md + eval/physics_tests.md, copied from research/phase0 and GATES with their
    SHA-256. $0."""
    from backlog.evals import phase0_record

    settings = config.get_settings()

    def go() -> int:
        for path in phase0_record.write(settings.repo_root):
            typer.echo(f"written {path}")
        return 0

    _run_command("phase0-record", go)


@app.command("evidence-export")
def evidence_export_command() -> None:
    """Write web/public/replay/evidence.json (= GET /evidence) from the committed eval files. $0."""
    from backlog import evidence

    settings = config.get_settings()

    def go() -> int:
        out = settings.repo_root / "web" / "public" / "replay" / "evidence.json"
        data = evidence.build(settings.repo_root)
        out.write_text(data.model_dump_json(indent=1) + "\n", encoding="utf-8")
        typer.echo(f"written {out} ({len(data.sections)} sections, {len(data.sources)} source files)")
        return 0

    _run_command("evidence-export", go)


@app.command("baseline-xvendor")
def baseline_xvendor_command(
    run: str = typer.Option(..., "--run", help="The cross-vendor run eval-xvendor scored."),
) -> None:
    """The Baldor template parser vs the agent on the 50 cross-vendor keyed sheets, same sealed keys and
    rules: eval/baseline_xvendor_results.md + eval/baseline/xvendor/. $0, no model."""
    from backlog.evals import baseline_xvendor

    settings = config.get_settings()

    def go() -> int:
        commands.require_clean(settings.repo_root)
        items = baseline_xvendor.score_run(settings, run)
        results = baseline_xvendor.write(settings, run, items)
        for reader in ("baseline", "agent"):
            c = baseline_xvendor._totals(items, reader)
            printed, _ = baseline_xvendor._split(items, reader)
            typer.echo(f"{reader}: printed fields {printed} | all fields {c['ok']}/{c.total()}")
        typer.echo(f"written {results} and {len(items)} sheet files; commit both, then push")
        return 0

    _run_command("baseline-xvendor", go)


@app.command("serve")
def serve_command(port: int = typer.Option(8000, "--port", help="Port on 127.0.0.1.")) -> None:
    """Start the local API for the web screens on 127.0.0.1 (never another interface; Phase 3 spec §2)."""
    from backlog.api.serve import serve

    settings = config.get_settings()
    setup_logging(log_dir=settings.data_dir / "logs", run_id="api")
    serve(settings, port)


@app.command("backfill-sheet-info")
def backfill_sheet_info_command(run_id: str = typer.Argument(...)) -> None:
    """Fill each sheet's description, text-layer path and source URL from the PDFs (code only). $0."""
    settings = config.get_settings()
    _run_command("backfill-sheet-info", lambda: commands.backfill_sheet_info(settings, run_id, typer.echo))


@app.command("rederive")
def rederive_command(run_id: str = typer.Argument(...)) -> None:
    """Re-run normalise, flag filters and register compare on a run's stored answers (code only). $0."""
    settings = config.get_settings()

    def go() -> int:
        commit = commands.require_clean(settings.repo_root)  # results tie to a commit
        return commands.rederive(settings, run_id, commit=commit, echo=typer.echo)

    _run_command("rederive", go)
