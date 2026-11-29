"""`backlog eval-dev` end to end with fake_ember (Phase 1 spec U10): no network, no API, temp folders only."""

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from backlog import config, ember
from backlog.cli import app
from backlog.evals import eval_dev
from tests.conftest import write_text_pdf
from tests.unit.test_agent import DRAFT, final_response, tool_response
from tests.unit.test_schema import good_final

CODES = ["AAA1", "BBB2"]


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[config.Settings]:
    """A fake repo + PHASE0_DIR with two dev sheets and keys; the real repo is never written."""
    repo, phase0 = tmp_path / "repo", tmp_path / "phase0"
    dev = phase0 / "data"
    dev.mkdir(parents=True)
    for code in CODES:
        write_text_pdf(
            dev / f"{code}.pdf", [f"CUSTOMER INFORMATION PACKET {code}\nSpeed | 1775 RPM", "Frame | 213T"]
        )
        (dev / f"{code}.json").write_text(
            json.dumps(
                {
                    "attributes": [
                        {"text": "Catalog Number", "values": [{"text": code}]},
                        {"text": "Enclosure", "values": [{"text": "XPFC"}]},
                    ]
                }
            ),
            encoding="utf-8",
        )
    repo.mkdir()
    settings = config.load_settings(
        env_file=repo / ".env", environ={"PHASE0_DIR": str(phase0)}, repo_root=repo
    )
    config.use_settings(settings)
    monkeypatch.setenv("MODEL_API_KEY", "test-key-0000")
    monkeypatch.setattr(eval_dev, "git_state", lambda repo: ("abc1234", False))
    yield settings
    config.use_settings(None)


def _final_for(code: str) -> dict[str, Any]:
    final = good_final()
    final["fields"]["catalog_number"] = {"value": code, "page": 1}
    return final_response(json.dumps(final))


def _fake(fake_ember: Callable[..., Any], codes: list[str]) -> Any:
    responses = {}
    for code in codes:
        responses[(code, 0)] = tool_response(("run_physics_check", DRAFT))
        responses[(code, 1)] = _final_for(code)
    return fake_ember(responses)


def _invoke(*args: str) -> Any:
    return CliRunner().invoke(app, ["eval-dev", *args])


def test_dry_run_makes_no_api_call(workspace: config.Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    async def forbidden(*a: Any, **k: Any) -> Any:
        raise AssertionError("dry run called the API")

    monkeypatch.setattr(ember, "call", forbidden)
    result = _invoke("--dry-run")
    assert result.exit_code == 0, result.output
    assert "2 dev sheets" in result.output and "dry run: no API call made" in result.output
    assert "estimate $0.0031" in result.output
    assert not workspace.runs_dir.exists()
    assert (
        not workspace.store_path.exists() and not workspace.logs_dir.exists()
    )  # U2: dry run creates nothing


def test_full_run_writes_results_and_report(
    workspace: config.Settings,
    monkeypatch: pytest.MonkeyPatch,
    fake_ember: Callable[..., Any],
    tmp_path: Path,
) -> None:
    fake = _fake(fake_ember, CODES)
    monkeypatch.setattr(ember, "call", fake.call)
    result = _invoke()
    assert result.exit_code == 0, result.output
    run_dir = workspace.runs_dir / "eval-dev-abc1234"
    assert sorted(p.name for p in run_dir.glob("*.json")) == ["AAA1.json", "BBB2.json"]
    saved = json.loads((run_dir / "AAA1.json").read_text(encoding="utf-8"))
    assert saved["status"] == "done" and saved["code"] == "AAA1" and len(saved["sha256"]) == 64
    md = (workspace.repo_root / "eval" / "dev_abc1234.md").read_text(encoding="utf-8")
    assert "## 1. Summary" in md and "## 6. Phase 1 done-when checks" in md
    assert "| catalog_number | 2/2 |" in md  # scored against the keys
    assert "| enclosure | 2/2 |" in md
    assert "report:" in result.output and "2/2 sheets scored" in result.output
    assert not (workspace.data_dir / "ledger.lock").exists()


def test_dirty_tree_refuses_with_exit_6(workspace: config.Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(eval_dev, "git_state", lambda repo: ("abc1234", True))

    async def forbidden(*a: Any, **k: Any) -> Any:
        raise AssertionError("must not spend with a dirty tree")

    monkeypatch.setattr(ember, "call", forbidden)
    result = _invoke()
    assert result.exit_code == 6 and "uncommitted" in result.output


def test_resume_skips_sheets_already_done(
    workspace: config.Settings, monkeypatch: pytest.MonkeyPatch, fake_ember: Callable[..., Any]
) -> None:
    monkeypatch.setattr(ember, "call", _fake(fake_ember, CODES).call)
    assert _invoke().exit_code == 0
    (workspace.runs_dir / "eval-dev-abc1234" / "BBB2.json").unlink()
    second = _fake(fake_ember, ["BBB2"])  # no responses for AAA1: calling it would fail
    monkeypatch.setattr(ember, "call", second.call)
    result = _invoke()
    assert result.exit_code == 0, result.output
    assert {c["sheet_id"] for c in second.calls} == {"BBB2"}


def test_limit_runs_only_the_first_sheets(
    workspace: config.Settings, monkeypatch: pytest.MonkeyPatch, fake_ember: Callable[..., Any]
) -> None:
    fake = _fake(fake_ember, CODES)
    monkeypatch.setattr(ember, "call", fake.call)
    result = _invoke("--limit", "1")
    assert result.exit_code == 0, result.output
    assert {c["sheet_id"] for c in fake.calls} == {"AAA1"} and "1/1 sheets scored" in result.output


def test_estimate_above_budget_left_is_refused(
    workspace: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    ember.Ledger(workspace.ledger_path)
    with workspace.ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(
            json.dumps({"kind": "api_call", "cost_usd": config.BUDGET_STOP_USD - config.OPENING_BALANCE_USD})
            + "\n"
        )
    result = _invoke()
    assert result.exit_code == 3 and "above" in result.output


def test_error_sheet_is_reported_then_retried(
    workspace: config.Settings, monkeypatch: pytest.MonkeyPatch, fake_ember: Callable[..., Any]
) -> None:
    """03-APP-FLOW §1: error sheets are redone. First run: BBB2's final is invalid; second run fixes it."""
    first = _fake(fake_ember, CODES)
    first.responses[("BBB2", 1)] = final_response('{"fields": {}}')
    monkeypatch.setattr(ember, "call", first.call)
    assert _invoke().exit_code == 0
    md = (workspace.repo_root / "eval" / "dev_abc1234.md").read_text(encoding="utf-8")
    assert "Sheets with errors" in md and "- BBB2:" in md
    assert "| 2/2 valid final answers" not in md
    second = _fake(fake_ember, ["BBB2"])  # AAA1 is done: calling it would fail
    monkeypatch.setattr(ember, "call", second.call)
    result = _invoke()
    assert result.exit_code == 0, result.output
    assert {c["sheet_id"] for c in second.calls} == {"BBB2"}
    saved = json.loads((workspace.runs_dir / "eval-dev-abc1234" / "BBB2.json").read_text(encoding="utf-8"))
    assert saved["status"] == "done"
    assert "Sheets with errors" not in (workspace.repo_root / "eval" / "dev_abc1234.md").read_text(
        encoding="utf-8"
    )


def test_budget_stop_mid_run_writes_the_report_and_names_what_did_not_run(
    workspace: config.Settings, monkeypatch: pytest.MonkeyPatch, fake_ember: Callable[..., Any]
) -> None:
    from backlog import agent
    from backlog.errors import BudgetStop

    real = agent.run_sheet

    async def stop_on_bbb2(pdf: Path, **kwargs: Any) -> Any:
        if kwargs["sheet_id"] == "BBB2":
            raise BudgetStop("at the stop")
        return await real(pdf, **kwargs)

    monkeypatch.setattr(ember, "call", _fake(fake_ember, ["AAA1"]).call)
    monkeypatch.setattr(agent, "run_sheet", stop_on_bbb2)
    result = _invoke()
    assert result.exit_code == 3, result.output
    md = (workspace.repo_root / "eval" / "dev_abc1234.md").read_text(encoding="utf-8")
    assert "Sheets not run (budget stop): BBB2" in md and "1/2 sheets scored" in result.output


def test_rejected_key_stops_the_run_with_exit_2(
    workspace: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Nov 28: a bad key sent one call per sheet. Now the first 401 stops the run; no more sheets start."""
    from backlog.errors import ConfigError

    started: list[str] = []

    async def rejected(*a: Any, **k: Any) -> Any:
        started.append(k["sheet_id"])
        raise ConfigError("Meta rejected MODEL_API_KEY (...0000) with HTTP 401")

    monkeypatch.setattr(config, "EVAL_DEV_CONCURRENCY", 1)
    monkeypatch.setattr(ember, "call", rejected)
    result = _invoke()
    assert result.exit_code == 2 and "rejected MODEL_API_KEY" in result.output
    assert started == ["AAA1"]  # BBB2 never started
    assert not list((workspace.runs_dir / "eval-dev-abc1234").glob("*.json"))


GOLDEN = Path(__file__).resolve().parents[1] / "fixtures" / "golden" / "dev_abc1234.md"


def test_report_is_byte_identical_to_the_golden_copy(
    workspace: config.Settings, monkeypatch: pytest.MonkeyPatch, fake_ember: Callable[..., Any]
) -> None:
    """Phase 2 U2: a fixed fake run's report is byte-identical to the copy made before the store existed.

    Written by this test (UPDATE_GOLDEN=1) at commit 8017005, before eval-dev used the store (re-written at
    agent-v4.1: only the prompt-version label in the title and summary row changed); stored with LF
    and compared up to the OS newline (write_text writes CRLF on Windows).
    """
    import os
    from types import SimpleNamespace

    from backlog import agent

    monkeypatch.setattr(agent, "time", SimpleNamespace(monotonic=lambda: 0.0))  # seconds and ms = 0
    fake = _fake(fake_ember, CODES)
    fake.responses[("BBB2", 1)] = final_response('{"fields": {}}')  # one error sheet in the report too
    monkeypatch.setattr(ember, "call", fake.call)
    assert _invoke().exit_code == 0
    md = (workspace.repo_root / "eval" / "dev_abc1234.md").read_bytes().replace(b"\r\n", b"\n")
    if os.environ.get("UPDATE_GOLDEN") == "1":
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_bytes(md)
    assert md == GOLDEN.read_bytes()
