"""eval-sealed (Phase 2 U9; TRD §7, CLAUDE.md §2.5): fake seals, fake keys in the sealed file's shape (plan
review §A Q2), a fixture full run in a temp store. The real sealed key file is never touched.
"""

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from backlog import commands, config, normalise
from backlog.errors import SealViolation
from backlog.evals import eval_sealed
from backlog.models import SheetResult, Usage
from backlog.store import Store
from tests.conftest import write_text_pdf
from tests.unit.test_schema import good_final

CODES = ["AAA1", "BBB2"]
RUN = "full-abc1234"


def _product(code: str, frame: str) -> dict[str, Any]:
    return {
        "code": code,
        "description": "fake motor",
        "source": "fake",
        "retrieved": "2026-11-26",
        "attributes": [
            {"text": "Catalog Number", "values": [{"text": code}]},
            {"text": "Frame", "values": [{"text": frame}]},
            {"text": "Some Label The Scorer Does Not Map", "values": [{"text": "x"}]},
        ],
    }


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[config.Settings]:
    repo, phase0 = tmp_path / "repo", tmp_path / "phase0"
    (repo / "eval").mkdir(parents=True)
    (phase0 / "eval").mkdir(parents=True)
    keys = phase0 / "eval" / "eval_keys_200.json"
    keys.write_text(json.dumps({c: _product(c, "213T") for c in CODES}), encoding="utf-8")
    codes = repo / "eval" / "eval_codes.json"
    codes.write_text(json.dumps(CODES), encoding="utf-8")
    (repo / "eval" / "SEALS.md").write_text(
        "| File | What | SHA-256 |\n|---|---|---|\n"
        f"| `eval/eval_keys_200.json` | keys | `{_sha(keys)}` |\n"
        f"| `eval/eval_codes.json` | codes | `{_sha(codes)}` |\n",
        encoding="utf-8",
    )
    settings = config.load_settings(
        env_file=repo / ".env", environ={"PHASE0_DIR": str(phase0)}, repo_root=repo
    )
    config.use_settings(settings)
    monkeypatch.setattr(eval_sealed, "check_frozen", lambda *a, **k: None)  # git checks: tested in test_cli
    store = Store.open(settings.store_path)
    store.create_run(
        RUN, corpus="baldor", prompt_version=commands.FROZEN_TAG, effort="minimal", commit="abc1234"
    )
    for i, code in enumerate([*CODES, "CCC3"]):
        pdf = write_text_pdf(tmp_path / f"{code}.pdf", [f"CUSTOMER INFORMATION PACKET {code}\nFrame | 213T"])
        sid = store.upsert_sheet(RUN, sha256=f"{i}" * 64, path=pdf, catalog_file=code)
        final = good_final()
        final["fields"]["catalog_number"] = {"value": code, "page": 1}
        final["fields"]["frame"] = {"value": "213T", "page": 1}
        ok = code != "BBB2"  # BBB2 ends in error
        result = SheetResult(
            status="done" if ok else "error",
            final=final if ok else None,
            raw=None,  # type: ignore[arg-type]
            tool_calls=[],
            usage=Usage(input_tokens=100, cached_tokens=50, output_tokens=10, reasoning_tokens=2),
            cost_usd=0.001,
            seconds=4,
            turns=2,
            error=None if ok else "boom",
        )
        n = (
            normalise.normalise_sheet(final, fallback="AC", catalog_file=code, page_texts=["x"])
            if ok
            else None
        )  # type: ignore[arg-type]
        store.write_result(
            sid, result, fields=n.fields if n else None, sheet_extra=n.sheet_extra if n else None
        )
    store.set_run_status(RUN, "done")
    store.close()
    yield settings
    config.use_settings(None)


def _results(settings: config.Settings) -> str:
    return (settings.repo_root / "eval" / "sealed_results.md").read_text(encoding="utf-8")


def test_scores_once_and_writes_results_and_lock(ws: config.Settings) -> None:
    results, lock = eval_sealed.run(ws, RUN)
    text = _results(ws)
    assert "# Sealed eval: 2 sealed motors" in text  # CCC3 is not sealed: not scored
    assert "- BBB2: boom" in text  # error sheet listed...
    assert "| frame | 1 | 2 | 50.0% |" in text  # ...and scored all-missing
    assert (
        "Some Label The Scorer Does Not Map" in text
    )  # unknown key labels are shown, never dropped silently
    data = json.loads(lock.read_text(encoding="utf-8"))
    assert (data["run_id"], data["commit"], data["prompt_version"]) == (RUN, "abc1234", commands.FROZEN_TAG)
    assert data["results_sha256"] == _sha(results)
    with pytest.raises(SealViolation, match="already scored"):
        eval_sealed.run(ws, RUN)  # never twice


def test_wrong_hash_is_refused_before_scoring(ws: config.Settings) -> None:
    ws.sealed_keys.write_text(json.dumps({}), encoding="utf-8")  # changed after sealing
    with pytest.raises(SealViolation, match="does not match its seal"):
        eval_sealed.run(ws, RUN)
    assert not (ws.repo_root / "eval" / "sealed.lock").exists()


def test_codes_file_hash_is_checked_too(ws: config.Settings) -> None:
    (ws.repo_root / "eval" / "eval_codes.json").write_text(json.dumps(["AAA1"]), encoding="utf-8")
    with pytest.raises(SealViolation, match=r"eval_codes\.json"):
        eval_sealed.run(ws, RUN)


def test_run_missing_codes_is_refused(ws: config.Settings) -> None:
    store = Store.open(ws.store_path)
    store.conn.execute(
        "DELETE FROM fields WHERE sheet_id IN (SELECT id FROM sheets WHERE catalog_file = 'AAA1')"
    )
    store.conn.execute(
        "DELETE FROM flags WHERE sheet_id IN (SELECT id FROM sheets WHERE catalog_file = 'AAA1')"
    )
    store.conn.execute("DELETE FROM sheets WHERE catalog_file = 'AAA1'")
    store.conn.commit()
    with pytest.raises(SealViolation, match="missing 1 sealed"):
        eval_sealed.run(ws, RUN)


@pytest.mark.parametrize(
    ("column", "value", "match"),
    [("corpus", "dev", "not a full"), ("prompt_version", "agent-v3", "agent-v3")],
)
def test_wrong_run_is_refused(ws: config.Settings, column: str, value: str, match: str) -> None:
    store = Store.open(ws.store_path)
    store.conn.execute(f"UPDATE runs SET {column} = ? WHERE id = ?", (value, RUN))
    store.conn.commit()
    with pytest.raises(SealViolation, match=match):
        eval_sealed.run(ws, RUN)


def test_the_frozen_check_includes_the_scorer(ws: config.Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Any] = []
    monkeypatch.setattr(eval_sealed, "check_frozen", lambda repo, files, ref: seen.append((files, ref)))
    eval_sealed.run(ws, RUN)
    assert seen == [(commands.FROZEN_FILES_SEALED, "abc1234")] and "backlog/score.py" in seen[0][0]


def test_a_reviewed_field_is_scored_as_ember_read_it(ws: config.Settings) -> None:
    """A reviewer's later edit must not move the sealed number: Ember's stored answer is scored."""
    store = Store.open(ws.store_path)
    store.conn.execute("UPDATE fields SET value_raw = '999X' WHERE field = 'frame'")  # a reviewer's edit
    store.conn.commit()
    eval_sealed.run(ws, RUN)
    assert "| frame | 1 | 2 | 50.0% |" in _results(ws)  # AAA1 still correct (213T), BBB2 missing


def test_results_show_the_commits(ws: config.Settings) -> None:
    eval_sealed.run(ws, RUN)
    assert "Commits: Ember calls by" in _results(ws)


def test_only_eval_sealed_and_register_read_the_sealed_keys() -> None:
    """CLAUDE.md §2.5 / spec U9: nothing else in the package mentions sealed_keys."""
    package = Path(__file__).resolve().parents[2] / "backlog"
    for needle, allowed in (
        ("sealed_keys", ["config.py", "evals/eval_sealed.py", "register.py"]),
        ("SEALED_KEYS", ["config.py", "evals/eval_sealed.py"]),
        ("eval_keys_200", ["config.py", "evals/eval_sealed.py"]),
    ):
        users = sorted(
            p.relative_to(package).as_posix()
            for p in package.rglob("*.py")
            if needle in p.read_text(encoding="utf-8")
        )
        assert users == allowed, needle


def test_cli_scores_once_then_refuses(ws: config.Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    from typer.testing import CliRunner

    from backlog.cli import app
    from backlog.errors import DirtyTree

    monkeypatch.setattr(commands, "require_clean", lambda repo: "abc1234")
    monkeypatch.setattr(commands, "check_frozen", lambda *a, **k: None)
    first = CliRunner().invoke(app, ["eval-sealed", "--run", RUN])
    assert first.exit_code == 0 and "sealed.lock" in first.output, first.output
    again = CliRunner().invoke(app, ["eval-sealed", "--run", RUN])
    assert again.exit_code == 5 and "already scored" in again.output  # SealViolation

    def dirty(repo: Path) -> str:
        raise DirtyTree("backlog/ has uncommitted changes")

    monkeypatch.setattr(commands, "require_clean", dirty)
    assert CliRunner().invoke(app, ["eval-sealed", "--run", RUN]).exit_code == 6


@pytest.mark.parametrize("status", ["running", "paused", "paused_budget", "failed"])
def test_an_unfinished_run_is_refused(ws: config.Settings, status: str) -> None:
    """Review U9 blocker: scoring a paused run would burn the seal on sheets that never ran."""
    store = Store.open(ws.store_path)
    store.set_run_status(RUN, status)  # type: ignore[arg-type]
    store.close()
    with pytest.raises(SealViolation, match="not done"):
        eval_sealed.run(ws, RUN)
    assert not (ws.repo_root / "eval" / "sealed.lock").exists()


def test_a_sealed_sheet_that_never_ran_is_refused(ws: config.Settings) -> None:
    store = Store.open(ws.store_path)
    store.conn.execute("UPDATE sheets SET status = 'queued' WHERE catalog_file = 'AAA1'")
    store.conn.commit()
    with pytest.raises(SealViolation, match="not finished"):
        eval_sealed.run(ws, RUN)


def test_two_sheets_for_one_sealed_motor_are_refused(ws: config.Settings, tmp_path: Path) -> None:
    store = Store.open(ws.store_path)
    store.upsert_sheet(
        RUN, sha256="9" * 64, path=tmp_path / "aaa 1.pdf", catalog_file="aaa 1"
    )  # same catalog
    store.close()
    with pytest.raises(SealViolation, match="more than one sheet"):
        eval_sealed.run(ws, RUN)


def test_results_without_a_lock_are_refused(ws: config.Settings) -> None:
    (ws.repo_root / "eval" / "sealed_results.md").write_text("half", encoding="utf-8")
    with pytest.raises(SealViolation, match="without"):
        eval_sealed.run(ws, RUN)


def test_every_commit_that_touched_the_run_is_checked(
    ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store.open(ws.store_path)
    commits = {"ember": {"abc1234": 2, "def5678": 1}, "rederived": {"commit": "fff9999", "at": "t"}}
    store.conn.execute("UPDATE runs SET commits = ? WHERE id = ?", (json.dumps(commits), RUN))
    store.conn.commit()
    seen: list[str] = []
    monkeypatch.setattr(eval_sealed, "check_frozen", lambda repo, files, ref: seen.append(ref))
    eval_sealed.run(ws, RUN)
    assert seen == ["abc1234", "def5678", "fff9999"]
