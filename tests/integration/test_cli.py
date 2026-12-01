"""CLI (Phase 2 U8): every command's happy path and refusal path through Typer's CliRunner, exit codes per
07 §4. The API is a MockTransport behind the real ember.call (ledger + store rows); temp folders only.
"""

import contextlib
import json
import re
import subprocess
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from backlog import commands, config, ember
from backlog.cli import app
from backlog.errors import DirtyTree
from backlog.store import Store
from tests.conftest import write_text_pdf
from tests.integration.test_eval_dev import _final_for
from tests.unit.test_agent import DRAFT, tool_response

AC = ["AAA1", "BBB2", "CCC3"]
DC = ["DDD4", "EEE5"]


def _handler(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    found = re.search(r"CUSTOMER INFORMATION PACKET (\w+)", json.dumps(body["input"]))
    assert found is not None
    if not any(i.get("type") == "function_call_output" for i in body["input"]):
        return httpx.Response(200, json=tool_response(("run_physics_check", DRAFT)))
    return httpx.Response(200, json=_final_for(found.group(1)))


@pytest.fixture
def ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[config.Settings]:
    """A fake repo + PHASE0_DIR: corpus of 3 AC + 2 DC motors, 2 dev sheets with keys, the codes file."""
    repo, phase0 = tmp_path / "repo", tmp_path / "phase0"
    (phase0 / "cc" / "pdf").mkdir(parents=True)
    (phase0 / "data").mkdir()
    for code in AC + DC:
        write_text_pdf(
            phase0 / "cc" / "pdf" / f"{code}.pdf", [f"CUSTOMER INFORMATION PACKET {code}\n5 HP 1750 RPM"]
        )
    (phase0 / "cc" / "manifest_ac_motors.txt").write_text("\n".join(AC) + "\n", encoding="utf-8")
    (phase0 / "cc" / "manifest_unsupported.txt").write_text(
        "".join(f"{c}|DC motor\n" for c in DC), encoding="utf-8"
    )
    for code in ("AAA1", "ZZZ9"):
        write_text_pdf(phase0 / "data" / f"{code}.pdf", [f"CUSTOMER INFORMATION PACKET {code}\n5 HP"])
        key = {"attributes": [{"text": "Catalog Number", "values": [{"text": code}]},
                              {"text": "Frame", "values": [{"text": "213T"}]}]}  # fmt: skip
        (phase0 / "data" / f"{code}.json").write_text(json.dumps(key), encoding="utf-8")
    (repo / "eval").mkdir(parents=True)
    (repo / "eval" / "eval_codes.json").write_text(json.dumps(["BBB2"]), encoding="utf-8")
    settings = config.load_settings(
        env_file=repo / ".env", environ={"PHASE0_DIR": str(phase0)}, repo_root=repo
    )
    config.use_settings(settings)
    monkeypatch.setattr(commands, "require_clean", lambda repo: "abc1234")
    real = ember.session

    @contextlib.asynccontextmanager
    async def session(**kwargs: Any) -> AsyncIterator[ember.Session]:
        async with real(**kwargs, api_key="test-key-0000", transport=httpx.MockTransport(_handler)) as s:
            yield s

    monkeypatch.setattr(ember, "session", session)
    yield settings
    config.use_settings(None)


def _cli(*args: str, input: str | None = None) -> Any:
    return CliRunner().invoke(app, list(args), input=input)


def _store(settings: config.Settings) -> Store:
    return Store.open(settings.store_path, readonly=True)


def test_run_full_corpus_prints_counts_and_stores_the_run(ws: config.Settings) -> None:
    result = _cli("run", "--corpus", "baldor", "--yes", "--concurrency", "2")
    assert result.exit_code == 0, result.output
    assert "found 5 | AC list 3 | DC-or-unclear 2" in result.output and "estimate $0.0077" in result.output
    run = _store(ws).run("full-abc1234")
    assert run is not None and run["status"] == "done" and run["n_sheets"] == 5
    assert (ws.runs_dir / "full-abc1234" / "events.jsonl").is_file()  # plan [D] Q19
    assert (ws.logs_dir / "full-abc1234.jsonl").is_file()


def test_run_asks_first_and_no_means_nothing_happens(ws: config.Settings) -> None:
    result = _cli("run", "--corpus", "dev", input="n\n")
    assert result.exit_code == 0 and "not started" in result.output
    assert not ws.store_path.exists() or _store(ws).run("dev-abc1234") is None


def test_trial_excludes_sealed_and_dev_and_has_the_dc_count(ws: config.Settings) -> None:
    result = _cli(
        "run",
        "--corpus",
        "baldor",
        "--trial",
        "2",
        "--include-dc",
        "1",
        "--exclude-sealed",
        "--exclude-dev",
        "--yes",
    )
    assert result.exit_code == 0, result.output
    catalogs = {s["catalog_file"] for s in _store(ws).sheets("trial-abc1234-2")}
    assert len(catalogs) == 2 and not catalogs & {"BBB2", "AAA1"}  # BBB2 sealed, AAA1 dev
    assert len(catalogs & set(DC)) == 1
    too_big = _cli(
        "run",
        "--corpus",
        "baldor",
        "--trial",
        "3",
        "--include-dc",
        "1",
        "--exclude-sealed",
        "--exclude-dev",
        "--yes",
    )
    assert too_big.exit_code == 2 and "only" in too_big.output  # pools too small: refused before any call


def test_resume_makes_no_new_calls_for_done_sheets(ws: config.Settings) -> None:
    assert _cli("run", "--corpus", "baldor", "--yes").exit_code == 0
    calls = _store(ws).api_calls_count()
    result = _cli("run", "--resume", "full-abc1234")
    assert result.exit_code == 0 and "0 sheets to do" in result.output
    assert _store(ws).api_calls_count() == calls


def test_run_refusals(ws: config.Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _cli("run", "--corpus", "baldor", "--yes").exit_code == 0
    again = _cli("run", "--corpus", "baldor", "--yes")
    assert again.exit_code == 2 and "--resume" in again.output  # run id exists
    assert _cli("run", "--yes").exit_code == 2  # no corpus chosen
    assert _cli("run", "--resume", "nope").exit_code == 2

    def dirty(repo: Path) -> str:
        raise DirtyTree("backlog/ has uncommitted changes")

    monkeypatch.setattr(commands, "require_clean", dirty)
    assert _cli("run", "--corpus", "dev", "--yes").exit_code == 6


def test_estimate_above_the_budget_is_refused(ws: config.Settings) -> None:
    ember.Ledger(ws.ledger_path)
    with ws.ledger_path.open("a", encoding="utf-8") as fh:
        spent = config.BUDGET_STOP_USD - config.OPENING_BALANCE_USD
        line = {
            "kind": "api_call",
            "cost_usd": spent,
            "ts": "t",
            "run_id": None,
            "purpose": "other",
            "turn": None,
            "http_status": 200,
            "usage": {},
            "assumed_billed": False,
            "trace_ref": "",
        }
        fh.write(json.dumps(line) + "\n")
    result = _cli("run", "--corpus", "baldor", "--yes")
    assert result.exit_code == 3 and "above" in result.output


def test_status_show_export(ws: config.Settings, tmp_path: Path) -> None:
    assert "no runs yet" in _cli("status").output
    assert _cli("run", "--corpus", "baldor", "--yes").exit_code == 0
    assert "full-abc1234 | done" in _cli("status").output
    one = _cli("status", "full-abc1234")
    assert one.exit_code == 0 and "'done': 5" in one.output
    assert _cli("status", "nope").exit_code == 2
    out = tmp_path / "dc.md"
    shown = _cli("show", "full-abc1234", "--motor-type", "AC", "--out", str(out))  # fake Ember says AC
    assert shown.exit_code == 0 and "5 sheets written" in shown.output
    text = out.read_text(encoding="utf-8")
    assert (
        "## DDD4" in text and "| enclosure | XPFC | TEFC |" in text and "t0 run_physics_check: check:" in text
    )
    assert "0 sheets written" in _cli("show", "full-abc1234", "--motor-type", "DC", "--out", str(out)).output
    a = _cli("show", "full-abc1234", "--sample", "2", "--seed", "7").output
    assert a == _cli("show", "full-abc1234", "--sample", "2", "--seed", "7").output  # deterministic
    exported = _cli("export", "full-abc1234")
    assert exported.exit_code == 0 and "maximo.csv" in exported.output
    assert "maximo_incl_unverified" not in exported.output
    both = _cli("export", "full-abc1234", "--include-queued").output
    assert all(
        f in both
        for f in ("maximo.csv", "maximo.xlsx", "maximo_incl_unverified.csv", "maximo_incl_unverified.xlsx")
    )
    assert (ws.data_dir / "exports" / "full-abc1234" / "register.xlsx").is_file()


def test_status_reads_while_a_writer_is_mid_transaction(ws: config.Settings) -> None:
    """Plan B2: `backlog status` from a second terminal works while the run's writer holds a write lock."""
    assert _cli("run", "--corpus", "dev", "--yes").exit_code == 0
    writer = Store.open(ws.store_path)
    writer.conn.execute("BEGIN IMMEDIATE")
    writer.conn.execute("UPDATE runs SET spent_usd = spent_usd WHERE id = 'dev-abc1234'")
    result = _cli("status", "dev-abc1234")
    writer.conn.rollback()
    assert result.exit_code == 0 and "dev-abc1234 | done" in result.output


def test_register_load_and_compare(ws: config.Settings, tmp_path: Path) -> None:
    loaded = _cli("register-load", "dev")
    assert loaded.exit_code == 0 and "for 2 catalogs" in loaded.output
    csv_file = tmp_path / "plant.csv"
    csv_file.write_text("catalog,field,value,source\nBBB2,frame,215T,plant CMMS\n", encoding="utf-8")
    assert _cli("register-load", "csv", str(csv_file)).exit_code == 0
    assert _cli("register-load", "--sealed").exit_code == 5  # no eval/sealed.lock (CLAUDE.md §2.5)
    assert _cli("register-load", "nope").exit_code == 2
    assert _cli("run", "--corpus", "baldor", "--yes").exit_code == 0
    compared = _cli("register-compare", "full-abc1234")
    assert compared.exit_code == 0 and "5 sheets compared" in compared.output
    assert _cli("register-compare", "nope").exit_code == 2
    # revisions (Phase 4 U4): the run's accepted values become a register; compared alone, the same sheets
    # match themselves, so nothing is flagged (dev and plant rows ignored)
    assert _cli("register-load", "run").exit_code == 2
    assert (
        _cli("register-compare", "full-abc1234", "--source", "run:full-abc1234").exit_code == 2
    )  # not loaded
    from_run = _cli("register-load", "run", "full-abc1234")
    assert from_run.exit_code == 0 and "register rows loaded (run)" in from_run.output
    again = _cli("register-compare", "full-abc1234", "--source", "run:full-abc1234")
    assert again.exit_code == 0 and "against run:full-abc1234, 0 register flags" in again.output


# --- the frozen-file check (plan Q3), in a throwaway git repo -----------------------------------------------
def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "g"
    (repo / "backlog").mkdir(parents=True)
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    _git(repo, "config", "commit.gpgsign", "false")
    _git(repo, "config", "tag.gpgsign", "false")
    for name in ("prompt.py", "tools.py", "physics.py", "intake.py", "score.py", "agent.py"):
        (repo / "backlog" / name).write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "frozen")
    _git(repo, "tag", commands.FROZEN_TAG)
    return repo


def test_check_frozen_passes_and_refuses(git_repo: Path) -> None:
    commands.check_frozen(git_repo)
    (git_repo / "backlog" / "agent.py").write_text("x = 2\n", encoding="utf-8")  # not a frozen file
    _git(git_repo, "commit", "-qam", "hook")
    commands.check_frozen(git_repo)
    (git_repo / "backlog" / "score.py").write_text("x = 2\n", encoding="utf-8")
    _git(git_repo, "commit", "-qam", "scorer")
    commands.check_frozen(git_repo)  # `run` doesn't check the scorer...
    with pytest.raises(DirtyTree, match=r"score\.py"):
        commands.check_frozen(git_repo, commands.FROZEN_FILES_SEALED)  # ...eval-sealed does (review §A Q3)
    (git_repo / "backlog" / "prompt.py").write_text("x = 2\n", encoding="utf-8")
    _git(git_repo, "commit", "-qam", "prompt")
    with pytest.raises(DirtyTree, match=r"prompt\.py"):
        commands.check_frozen(git_repo)


def test_check_frozen_needs_the_tag_and_the_version(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _git(git_repo, "tag", "-d", commands.FROZEN_TAG)
    with pytest.raises(DirtyTree, match="not found"):
        commands.check_frozen(git_repo)
    _git(git_repo, "tag", commands.FROZEN_TAG)
    monkeypatch.setattr(config, "PROMPT_VERSION", "agent-v5")
    with pytest.raises(DirtyTree, match="agent-v5"):
        commands.check_frozen(git_repo)


def test_require_clean_refuses_uncommitted_backlog(git_repo: Path) -> None:
    (git_repo / "backlog" / "agent.py").write_text("x = 3\n", encoding="utf-8")
    with pytest.raises(DirtyTree, match="uncommitted"):
        commands.require_clean(git_repo)


def test_interrupted_intake_is_redone_not_resumed(
    ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review U8: a crash while prepare() stores sheets must not resume as a partial corpus."""
    from backlog import runner

    real = runner.prepare

    def crash(*a: Any, **k: Any) -> Any:
        raise KeyboardInterrupt

    monkeypatch.setattr(runner, "prepare", crash)
    _cli("run", "--corpus", "baldor", "--yes")
    resumed = _cli("run", "--resume", "full-abc1234")
    assert resumed.exit_code == 2 and "intake of full-abc1234 did not finish" in resumed.output
    monkeypatch.setattr(runner, "prepare", real)
    again = _cli("run", "--corpus", "baldor", "--yes")  # the original command works again
    assert again.exit_code == 0, again.output
    assert _store(ws).run("full-abc1234")["n_sheets"] == 5  # type: ignore[index]


def test_show_export_refuse_bad_input(ws: config.Settings) -> None:
    assert _cli("export", "full-abc1234").exit_code == 2  # no store yet
    assert _cli("show", "full-abc1234").exit_code == 2
    assert _cli("run", "--corpus", "dev", "--yes").exit_code == 0
    assert _cli("show", "typo").exit_code == 2 and _cli("export", "typo").exit_code == 2
    assert _cli("run", "--resume", "dev-abc1234", "--corpus", "dev").exit_code == 2  # resume takes no corpus


def test_resume_at_a_new_commit_rederives_and_records_both(
    ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backlog import runner

    real = runner.Runner.finish_sheet
    done: list[int] = []

    def stop_after_two(self: Any, item: Any) -> Any:
        out = real(self, item)
        done.append(1)
        if len(done) == 2:
            self.pause("test")
        return out

    monkeypatch.setattr(runner.Runner, "finish_sheet", stop_after_two)
    assert _cli("run", "--corpus", "baldor", "--yes", "--concurrency", "1").exit_code == 0
    monkeypatch.setattr(commands, "require_clean", lambda repo: "fff9999")  # a fix was committed
    resumed = _cli("run", "--resume", "full-abc1234", "--concurrency", "1")
    assert (
        resumed.exit_code == 0
        and "re-derived 5 done sheets with commit fff9999 (they were derived by abc1234)" in resumed.output
    )
    status = _cli("status", "full-abc1234").output
    assert (
        "Ember calls by abc1234 (2 sheets), fff9999 (3 sheets)" in status
        and "re-derived by fff9999" in status
    )
    assert _cli("export", "full-abc1234").exit_code == 0
    report = (ws.data_dir / "exports" / "full-abc1234" / "report.md").read_text(encoding="utf-8")
    assert "re-derived by fff9999" in report
    monkeypatch.setattr(commands, "require_clean", lambda repo: "abc1234")  # back at the first commit
    back = _cli("run", "--resume", "full-abc1234")
    assert "re-derived 5 done sheets with commit abc1234 (they were derived by fff9999)" in back.output


def test_resume_refuses_a_run_of_another_prompt_version(ws: config.Settings) -> None:
    assert _cli("run", "--corpus", "dev", "--yes").exit_code == 0
    store = Store.open(ws.store_path)
    store.conn.execute(
        "UPDATE runs SET prompt_version = 'agent-v4', status = 'paused' WHERE id = 'dev-abc1234'"
    )
    store.conn.commit()
    store.close()
    result = _cli("run", "--resume", "dev-abc1234")
    assert result.exit_code == 2 and "start a new run" in result.output


def test_rederive_command(ws: config.Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _cli("rederive", "full-abc1234").exit_code == 2  # no store, no run
    assert _cli("run", "--corpus", "baldor", "--yes").exit_code == 0
    calls = _store(ws).api_calls_count()
    monkeypatch.setattr(commands, "require_clean", lambda repo: "fff9999")
    result = _cli("rederive", "full-abc1234")
    assert result.exit_code == 0 and "5 done sheets re-derived with commit fff9999" in result.output
    assert _store(ws).api_calls_count() == calls  # $0
    assert "re-derived by fff9999" in _cli("status", "full-abc1234").output


def test_backfill_sheet_info_command(ws: config.Settings) -> None:
    """Phase 3 U1: description, text_source and source_url from the PDFs + Phase 0's CC files ($0)."""
    assert _cli("backfill-sheet-info", "full-abc1234").exit_code == 2  # no run
    assert _cli("run", "--corpus", "baldor", "--yes").exit_code == 0
    cc = ws.phase0_dir / "cc"
    kinds = {"AAA1": {"kind": "motor", "desc": "5HP MOTOR"}}
    (cc / "catalog_kinds.json").write_text(json.dumps(kinds), "utf-8")
    (cc / "index").mkdir()
    row = {"url": "https://www.baldor.com/api/products/AAA1/infopacket", "status": "200", "timestamp": "1"}
    (cc / "index" / "CC-1__products.jsonl").write_text(json.dumps(row) + "\n", "utf-8")
    before = _store(ws)
    calls = before.api_calls_count()
    keep = [{k: v for k, v in dict(r).items() if k not in ("description", "text_source", "source_url")}
            for r in before.sheets("full-abc1234")]  # fmt: skip
    before.close()
    result = _cli("backfill-sheet-info", "full-abc1234")
    assert result.exit_code == 0 and "layout 5" in result.output and "with url 1" in result.output
    after = _store(ws)
    rows = {r["catalog_file"]: r for r in after.sheets("full-abc1234")}
    assert (rows["AAA1"]["description"], rows["AAA1"]["source_url"]) == (
        "5HP MOTOR",
        "https://www.baldor.com/api/products/AAA1/infopacket",
    )
    assert rows["BBB2"]["description"] is None and rows["BBB2"]["source_url"] is None
    assert {r["text_source"] for r in rows.values()} == {"layout"}
    unchanged = [{k: v for k, v in dict(r).items() if k not in ("description", "text_source", "source_url")}
                 for r in after.sheets("full-abc1234")]  # fmt: skip
    assert unchanged == keep and after.api_calls_count() == calls  # only the three columns; $0
