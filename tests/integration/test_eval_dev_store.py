"""eval-dev on the store (Phase 2 U2): the real `ember.call` over a mock transport, so ledger lines, the
`on_api_call` rows and the store are all exercised. No network, no API key, temp folders only.
"""

import contextlib
import json
import re
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from typer.testing import CliRunner

from backlog import config, ember
from backlog.cli import app
from backlog.errors import ConfigError
from backlog.store import Store
from tests.integration.test_eval_dev import CODES, _final_for, workspace  # noqa: F401  (fixture)
from tests.unit.test_agent import DRAFT, final_response, tool_response

RUN_ID = "eval-dev-abc1234"


def _handler(bad: set[str]) -> Any:
    """Turn 0: a physics-check call; turn 1: the final answer (an invalid one for sheets in `bad`)."""

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        text = json.dumps(body["input"])
        code = re.search(r"CUSTOMER INFORMATION PACKET (\w+)", text)
        assert code is not None
        turn = sum(1 for item in body["input"] if item.get("type") == "function_call_output")
        if turn == 0:
            return httpx.Response(200, json=tool_response(("run_physics_check", DRAFT)))
        if code.group(1) in bad:
            return httpx.Response(200, json=final_response('{"fields": {}}'))
        return httpx.Response(200, json=_final_for(code.group(1)))

    return handle


@pytest.fixture
def mock_api(monkeypatch: pytest.MonkeyPatch) -> Iterator[set[str]]:
    """ember.session with a MockTransport and a test key; yields the set of sheets that answer badly."""
    bad: set[str] = set()
    real = ember.session

    @contextlib.asynccontextmanager
    async def session(**kwargs: Any) -> AsyncIterator[ember.Session]:
        transport = httpx.MockTransport(_handler(bad))
        async with real(**kwargs, api_key="test-key-0000", transport=transport) as s:
            yield s

    monkeypatch.setattr(ember, "session", session)
    yield bad


def _invoke(*args: str) -> Any:
    return CliRunner().invoke(app, ["eval-dev", *args])


def _ledger_lines(settings: config.Settings) -> list[dict[str, Any]]:
    lines = settings.ledger_path.read_text(encoding="utf-8").splitlines()
    return [json.loads(x) for x in lines]


def _store(settings: config.Settings) -> Store:
    return Store.open(settings.store_path, readonly=True)


def test_run_row_sheets_and_results_are_stored(workspace: config.Settings, mock_api: set[str]) -> None:  # noqa: F811
    assert _invoke().exit_code == 0
    store = _store(workspace)
    run = store.run(RUN_ID)
    assert run is not None
    assert (run["corpus"], run["status"], run["commit_hash"], run["prompt_version"]) == (
        "dev", "done", "abc1234", config.PROMPT_VERSION
    )  # fmt: skip
    sheets = store.sheets(RUN_ID)
    assert [(s["catalog_file"], s["status"], s["vendor"]) for s in sheets] == [
        ("AAA1", "done", "Baldor"), ("BBB2", "done", "Baldor")
    ]  # fmt: skip
    for s in sheets:
        n = store.conn.execute("SELECT COUNT(*) FROM fields WHERE sheet_id = ?", (s["id"],)).fetchone()[0]
        assert n == 15  # 05 §3


def test_api_calls_match_the_ledger(workspace: config.Settings, mock_api: set[str]) -> None:  # noqa: F811
    """05 §3: one api_calls row per ledger line with the same cost; sum(ledger) == 0.1576 + sum(api_calls)."""
    assert _invoke().exit_code == 0
    store = _store(workspace)
    lines = _ledger_lines(workspace)
    run_lines = [x for x in lines if x.get("run_id") == RUN_ID]
    assert len(run_lines) == 4  # 2 sheets x 2 turns
    assert store.api_calls_total(RUN_ID) == pytest.approx(sum(x["cost_usd"] for x in run_lines))
    assert store.run(RUN_ID)["spent_usd"] == pytest.approx(store.api_calls_total(RUN_ID))  # type: ignore[index]
    assert sum(x["cost_usd"] for x in lines) == pytest.approx(
        config.OPENING_BALANCE_USD + store.api_calls_total()
    )
    sheet_ids = {s["id"] for s in store.sheets(RUN_ID)}
    stored = {r[0] for r in store.conn.execute("SELECT sheet_id FROM api_calls WHERE run_id = ?", (RUN_ID,))}
    assert stored == sheet_ids  # rows carry the store's sheet id, not the catalog
    assert {x["sheet_id"] for x in run_lines} == set(CODES)  # the ledger keeps the catalog


def test_error_sheet_is_stored_then_redone(workspace: config.Settings, mock_api: set[str]) -> None:  # noqa: F811
    mock_api.add("BBB2")
    assert _invoke().exit_code == 0
    assert {s["catalog_file"]: s["status"] for s in _store(workspace).sheets(RUN_ID)}["BBB2"] == "error"
    mock_api.clear()
    assert _invoke().exit_code == 0
    store = _store(workspace)
    assert [s["status"] for s in store.sheets(RUN_ID)] == ["done", "done"]
    assert store.run(RUN_ID)["spent_usd"] == pytest.approx(store.api_calls_total(RUN_ID))  # type: ignore[index]


def test_resume_after_a_pre_store_run_writes_the_saved_results(
    workspace: config.Settings,  # noqa: F811
    mock_api: set[str],
) -> None:
    """A run whose JSON files exist but whose store rows don't (a pre-store run) is filled from the files."""
    assert _invoke().exit_code == 0
    workspace.store_path.unlink()
    for suffix in ("-wal", "-shm"):
        Path(str(workspace.store_path) + suffix).unlink(missing_ok=True)
    assert _invoke().exit_code == 0  # no API call needed: both sheets are saved as done
    store = _store(workspace)
    assert [s["status"] for s in store.sheets(RUN_ID)] == ["done", "done"]


def test_log_file_is_named_by_run_id(workspace: config.Settings, mock_api: set[str]) -> None:  # noqa: F811
    assert _invoke().exit_code == 0
    assert (workspace.logs_dir / f"{RUN_ID}.jsonl").is_file()  # 07 §5
    assert not (workspace.logs_dir / "eval-dev.jsonl").exists()


def test_store_write_failure_stops_the_run(
    workspace: config.Settings,  # noqa: F811
    mock_api: set[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(self: Store, row: Any, **kwargs: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(Store, "add_api_call", broken)
    result = _invoke()
    assert result.exit_code == ConfigError.exit_code and "could not record a billed call" in result.output
    assert Store.open(workspace.store_path, readonly=True).run(RUN_ID)["status"] == "failed"  # type: ignore[index]


def test_budget_stop_marks_the_run_paused_budget(
    workspace: config.Settings,  # noqa: F811
    mock_api: set[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backlog import agent
    from backlog.errors import BudgetStop

    real = agent.run_sheet

    async def stop_on_bbb2(pdf: Path, **kwargs: Any) -> Any:
        if kwargs["sheet_id"] == "BBB2":
            raise BudgetStop("at the stop")
        return await real(pdf, **kwargs)

    monkeypatch.setattr(agent, "run_sheet", stop_on_bbb2)
    assert _invoke().exit_code == 3
    assert _store(workspace).run(RUN_ID)["status"] == "paused_budget"  # type: ignore[index]


def test_eval_dev_uses_the_public_session_signature() -> None:
    """The mock above wraps ember.session by keyword; guard that eval-dev passes only keywords."""
    import inspect

    params = inspect.signature(ember.session).parameters
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in params.values())


def test_redo_does_not_resend_done_sheets(workspace: config.Settings, mock_api: set[str]) -> None:  # noqa: F811
    mock_api.add("BBB2")
    assert _invoke().exit_code == 0
    before = _store(workspace).conn.execute("SELECT sheet_id, COUNT(*) FROM api_calls GROUP BY 1").fetchall()
    mock_api.clear()
    assert _invoke().exit_code == 0
    after = dict(
        _store(workspace).conn.execute("SELECT sheet_id, COUNT(*) FROM api_calls GROUP BY 1").fetchall()
    )
    aaa1 = next(s["id"] for s in _store(workspace).sheets(RUN_ID) if s["catalog_file"] == "AAA1")
    assert after[aaa1] == dict(before)[aaa1] == 2  # AAA1 was done: never sent again


def test_interrupt_marks_the_run_failed(
    workspace: config.Settings,  # noqa: F811
    mock_api: set[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Review U2: Ctrl+C (or any non-Backlog error) must not leave the run row 'running'."""
    from backlog import agent

    async def interrupted(pdf: Path, **kwargs: Any) -> Any:
        raise KeyboardInterrupt

    monkeypatch.setattr(agent, "run_sheet", interrupted)
    CliRunner().invoke(app, ["eval-dev"])
    assert _store(workspace).run(RUN_ID)["status"] == "failed"  # type: ignore[index]


def test_a_ledger_line_without_a_store_row_is_reported(
    workspace: config.Settings,  # noqa: F811
    mock_api: set[str],
) -> None:
    assert _invoke().exit_code == 0  # the store exists and holds this run
    with workspace.ledger_path.open("a", encoding="utf-8") as fh:  # a billed line the store never saw
        fh.write(json.dumps({"kind": "api_call", "run_id": RUN_ID, "cost_usd": 0.001}) + "\n")
    result = _invoke()  # resumes with no new call, then checks
    assert result.exit_code == 0 and "ledger and store disagree" in result.output


def test_eval_dev_rows_are_normalised(workspace: config.Settings, mock_api: set[str]) -> None:  # noqa: F811
    """Plan U2/U5: eval-dev stores normalised fields like the runner."""
    assert _invoke().exit_code == 0
    store = _store(workspace)
    sid = store.sheets(RUN_ID)[0]["id"]
    row = store.conn.execute(
        "SELECT value_raw, value_norm FROM fields WHERE sheet_id = ? AND field = 'enclosure'", (sid,)
    ).fetchone()
    assert tuple(row) == ("XPFC", "TEFC")
    assert store.sheets(RUN_ID)[0]["motor_type"] == "AC"


def test_corpus_pdf_mode_scores_the_same_motors_and_compares(
    workspace: config.Settings,  # noqa: F811
    mock_api: set[str],
) -> None:
    """Bhargavi, Nov 29: the dev motors in the corpus, read from corpus PDFs, compared with a dev-PDF run."""
    from tests.conftest import write_text_pdf

    assert _invoke().exit_code == 0  # the dev-PDF run to compare with: eval-dev-abc1234
    corpus = workspace.corpus_dir
    corpus.mkdir(parents=True, exist_ok=True)
    write_text_pdf(
        corpus / "AAA1.pdf", ["CUSTOMER INFORMATION PACKET AAA1\nSpeed | 1775 RPM", "Frame | 213T"]
    )
    write_text_pdf(corpus / "BBB2.pdf", ["CUSTOMER INFORMATION PACKET BBB2"])  # a file, but in no manifest
    workspace.corpus_manifest.parent.mkdir(parents=True, exist_ok=True)
    workspace.corpus_manifest.write_text("AAA1\n", encoding="utf-8")
    workspace.dc_manifest.write_text("", encoding="utf-8")
    assert _invoke("--pdf-source", "corpus").exit_code == 2  # --compare is required
    assert _invoke("--pdf-source", "corpus", "--compare", "nope").exit_code == 2
    result = _invoke("--pdf-source", "corpus", "--compare", "eval-dev-abc1234")
    assert result.exit_code == 0, result.output
    assert "eval-dev on 1 dev sheets" in result.output  # only AAA1 has a corpus PDF
    md = (workspace.repo_root / "eval" / "dev_corpus_abc1234.md").read_text(encoding="utf-8")
    assert "| corpus | `eval-dev-corpus-abc1234` | 1 |" in md and "| dev | `eval-dev-abc1234` | 1 |" in md
    assert "## Every field that differs (0)" in md
    assert _store(workspace).run("eval-dev-corpus-abc1234") is not None
