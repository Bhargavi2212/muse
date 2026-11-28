"""`backlog` command line (04-TRD §1.2). Phase 1 ships eval-dev; later phases add their commands here.

User-facing output goes through typer.echo (07 §5: no print elsewhere). BacklogError exit codes per 07 §4.
"""

import logging

import typer

from backlog import config
from backlog.errors import BacklogError
from backlog.evals import eval_dev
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
) -> None:
    """Agent on the 26 dev sheets; writes eval/dev_<commit>.md. COSTS MONEY (~$0.03) unless --dry-run."""
    settings = config.get_settings()
    setup_logging(log_dir=None if dry_run else settings.logs_dir, run_id=None if dry_run else "eval-dev")
    try:
        code = eval_dev.run(limit=limit, dry_run=dry_run, echo=typer.echo)
    except BacklogError as exc:
        logging.getLogger(__name__).debug("eval-dev failed", exc_info=True)
        typer.echo(f"error: {exc}", err=True)
        raise typer.Exit(exc.exit_code) from exc
    raise typer.Exit(code)
