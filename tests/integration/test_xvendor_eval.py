"""eval-xvendor (Phase 4 U6; CLAUDE.md §2.5, TRD §7): sealed keys in a temp repo, a fixture cross-vendor run
in a temp store. Scored once; every seal hash, the scoring code, the run and the commits are checked first."""

import json
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

from backlog import commands, config, score
from backlog.errors import SealViolation
from backlog.evals import eval_xvendor as xv
from backlog.evals import xvendor_score as xs
from backlog.models import SheetResult, Usage
from backlog.store import Store
from tests.integration.test_xvendor_keys import _fill, _repo, _template
from tests.unit.test_schema import good_final

RUN = "xvendor-abc1234"


def _sheet(store: Store, name: str, i: int, values: dict[str, str] | None) -> None:
    sid = store.upsert_sheet(RUN, sha256=f"{i}" * 64, path=Path(f"{name}.pdf"), catalog_file=name)
    final = good_final()
    for f in score.FIELDS:
        final["fields"][f] = {"value": (values or {}).get(f, "1"), "page": 1}
    ok = values is not None or name != "B2"
    store.write_result(
        sid,
        SheetResult(
            status="done" if ok else "error",
            final=final if ok else None,
            raw=None,  # type: ignore[arg-type]
            tool_calls=[],
            usage=Usage(input_tokens=100, cached_tokens=50, output_tokens=10, reasoning_tokens=2),
            cost_usd=0.001,
            seconds=4,
            turns=2,
            error=None if ok else "boom",
        ),
    )


@pytest.fixture
def ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[config.Settings]:
    """Keyed A1 (Ember right except frame) and B2 (an error sheet; its key marks nema_design_code not
    printed); UNKEYED ran too. Sealed, then run."""
    settings = _repo(tmp_path, ["A1", "B2"])
    keys = settings.repo_root / xv.KEYS_DIR
    keys.mkdir(parents=True)
    _fill(_template(keys, "A1"))
    _fill(_template(keys, "B2"), nema_design_code={"value": "", "not_printed": True})
    xv.seal(settings)
    monkeypatch.setattr(xs, "seal_commit", lambda repo: "f" * 40)  # git: tested below on a real repo
    monkeypatch.setattr(xs, "check_scoring_code", lambda repo, at: None)
    monkeypatch.setattr(xs, "_after_seal", lambda repo, at, commit: True)
    monkeypatch.setattr(commands, "check_frozen", lambda *a, **k: None)
    monkeypatch.setattr(commands, "require_clean", lambda repo: "abc1234")
    store = Store.open(settings.store_path)
    store.create_run(
        RUN, corpus="xvendor", prompt_version=commands.FROZEN_TAG, effort="minimal", commit="abc1234"
    )
    _sheet(store, "A1", 1, {"frame": "999"})
    _sheet(store, "B2", 2, None)
    _sheet(store, "UNKEYED", 3, {})
    store.set_run_status(RUN, "done")
    store.close()
    yield settings


def _results(settings: config.Settings) -> str:
    return (settings.repo_root / xs.RESULTS).read_text(encoding="utf-8")


def test_scores_once_per_layout_and_writes_the_lock(ws: config.Settings) -> None:
    xs.run(ws, RUN)
    out = _results(ws)
    assert "**Strict accuracy on the keyed sheets: 15 of 30 fields (50.0%)**; missing 14, wrong 1" in out
    # the error sheet: missing everywhere except its not-printed field, where blank is correct (rule 2)
    assert "| WEG data sheet | 2 | 30 | 15 | 14 | 1 | 0 | 50.0% | 14/29 (48.3%) | 1/1 |" in out
    assert "Printed fields: 14/29 (48.3%) correct; fields the key marks not printed" in out
    assert "frame (wrong): Ember `999`, key `1`" in out and "Keyed sheets in error: B2." in out
    assert "| teco / TECO | 1 | 1 | 0 |" in out  # the unkeyed sheet: run, not scored
    assert xv.PROVENANCE in out
    lock = json.loads((ws.repo_root / xs.LOCK).read_text(encoding="utf-8"))
    assert lock["run_id"] == RUN and lock["seal_commit"] == "f" * 40 and len(lock["keys_sha256"]) == 64
    with pytest.raises(SealViolation, match="already scored"):
        xs.run(ws, RUN)


def test_results_without_a_lock_are_refused(ws: config.Settings) -> None:
    (ws.repo_root / xs.RESULTS).write_text("half", encoding="utf-8")
    with pytest.raises(SealViolation, match="exists without"):
        xs.run(ws, RUN)


@pytest.mark.parametrize(
    "tamper",
    [
        "keys/weg__A1.json",
        "keys_a/weg__A1.json",
        "keys_b/weg__A1.json",
        "audit.json",
        "KEYING_RULES.md",
        "disagreements.md",
        "manifest.csv",
        "keys/weg__EXTRA.json",
        "SEALS.md",
    ],
)
def test_every_sealed_file_is_checked_before_scoring(ws: config.Settings, tamper: str) -> None:
    path = ws.repo_root / xv.XV_DIR / tamper
    if tamper == "SEALS.md":
        path.unlink()
    else:
        path.write_bytes((path.read_bytes() if path.exists() else b"{}") + b" ")
    with pytest.raises(SealViolation):
        xs.run(ws, RUN)
    assert not (ws.repo_root / xs.RESULTS).exists() and not (ws.repo_root / xs.LOCK).exists()


@pytest.mark.parametrize(
    ("column", "value", "match"),
    [("corpus", "baldor", "not the cross-vendor"), ("prompt_version", "agent-v3", "not agent"),
     ("status", "running", "not done")],
)  # fmt: skip
def test_the_wrong_run_is_refused(ws: config.Settings, column: str, value: str, match: str) -> None:
    store = Store.open(ws.store_path)
    store.conn.execute(f"UPDATE runs SET {column} = ? WHERE id = ?", (value, RUN))
    store.conn.commit()
    store.close()
    with pytest.raises(SealViolation, match=match):
        xs.run(ws, RUN)
    assert not (ws.repo_root / xs.RESULTS).exists() and not (ws.repo_root / xs.LOCK).exists()


def test_ember_called_before_the_seal_is_refused(
    ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(xs, "_after_seal", lambda repo, at, commit: False)
    with pytest.raises(SealViolation, match="before the keys were sealed"):
        xs.run(ws, RUN)
    assert not (ws.repo_root / xs.RESULTS).exists()


def test_every_ember_commit_is_checked_frozen(ws: config.Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    store = Store.open(ws.store_path)
    store.conn.execute(
        "UPDATE runs SET commits = ? WHERE id = ?", ('{"ember": {"abc1234": 2, "def5678": 1}}', RUN)
    )
    store.conn.commit()
    store.close()
    seen: list[tuple[tuple[str, ...], str]] = []
    monkeypatch.setattr(commands, "check_frozen", lambda repo, files, ref: seen.append((files, ref)))
    xs.run(ws, RUN)
    assert seen == [(commands.FROZEN_FILES_SEALED, "abc1234"), (commands.FROZEN_FILES_SEALED, "def5678")]


def test_two_sheets_for_a_keyed_sheet_or_an_unfinished_one_are_refused(ws: config.Settings) -> None:
    store = Store.open(ws.store_path)
    store.conn.execute("UPDATE sheets SET catalog_file = 'A1' WHERE catalog_file = 'UNKEYED'")
    store.conn.commit()
    with pytest.raises(SealViolation, match="2 sheets for keyed sheet A1"):
        xs.run(ws, RUN)
    store.conn.execute("UPDATE sheets SET catalog_file = 'UNKEYED' WHERE sha256 = ?", ("3" * 64,))
    store.conn.execute("UPDATE sheets SET status = 'running' WHERE catalog_file = 'B2'")
    store.conn.commit()
    store.close()
    with pytest.raises(SealViolation, match="B2 is running, not finished"):
        xs.run(ws, RUN)


def test_cli_scores_once_then_refuses(ws: config.Settings) -> None:
    from typer.testing import CliRunner

    from backlog.cli import app

    config.use_settings(ws)
    try:
        first = CliRunner().invoke(app, ["eval-xvendor", "--run", RUN])
        assert first.exit_code == 0 and "xvendor.lock" in first.output, first.output
        again = CliRunner().invoke(app, ["eval-xvendor", "--run", RUN])
        assert again.exit_code == 5 and "already scored" in again.output
    finally:
        config.use_settings(None)


def test_a_keyed_sheet_missing_from_the_run_is_refused(ws: config.Settings) -> None:
    store = Store.open(ws.store_path)
    store.conn.execute("UPDATE sheets SET catalog_file = 'B2-renamed' WHERE catalog_file = 'B2'")
    store.conn.commit()
    store.close()
    with pytest.raises(SealViolation, match="0 sheets for keyed sheet B2"):
        xs.run(ws, RUN)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def test_seal_commit_and_scoring_code_on_a_real_repo(tmp_path: Path) -> None:
    repo = tmp_path / "g"
    for rel in (*xs.SCORING_CODE, xv.SEALS.as_posix()):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text("v1\n", encoding="utf-8")
    _git(repo, "init", "-q")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "seal")
    sealed_at = xs.seal_commit(repo)
    xs.check_scoring_code(repo, sealed_at)  # unchanged: passes
    assert xs._after_seal(repo, sealed_at, "HEAD")  # the seal commit itself counts as at the seal
    (repo / "backlog/score.py").write_text("v2\n", encoding="utf-8")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-am", "scorer changed")
    with pytest.raises(SealViolation, match="changed since the seal commit"):
        xs.check_scoring_code(repo, sealed_at)
    assert not xs._after_seal(repo, "HEAD", sealed_at)  # a commit before the seal is refused
