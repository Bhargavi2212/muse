# ruff: noqa: F811  (the `ws` fixture is imported from test_cli and requested by name)
"""Run control and review actions (Phase 3 U5): estimate, start/pause/resume refusals, resolve, register.

Uses test_cli's workspace: a 5-sheet fake corpus (3 AC + 2 DC) and a mocked Meta API, so a run started
here makes no real call.
"""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backlog import commands, config, intake, run_control
from backlog.api.app import create_app
from backlog.errors import ConfigError, DirtyTree
from backlog.store import Store
from tests.integration.test_cli import _cli, ws  # noqa: F401 (the workspace fixture)

RUN = "full-abc1234"


@pytest.fixture
def client(ws: config.Settings, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr(commands, "commit_of", lambda repo: ("abc1234", False))  # the workspace isn't a repo
    return TestClient(create_app(ws), base_url="http://127.0.0.1", headers={"X-Backlog": "1"})


def _wait(client: TestClient, run_id: str) -> None:
    client.app.state.runs.join(run_id, timeout=60)  # type: ignore[attr-defined]


def test_estimate_matches_the_cli_and_is_cached(
    client: TestClient,
    ws: config.Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cli = _cli("run", "--corpus", "baldor", input="n\n").output
    assert "found 5 | AC list 3 | DC-or-unclear 2" in cli and "estimate $0.0077" in cli
    est = client.post("/runs/estimate", json={"corpus": "baldor"}).json()
    assert (est["found"], est["ac_list"], est["dc_or_unclear"], est["n_sheets"]) == (5, 3, 2, 5)
    assert round(est["est_usd"], 4) == 0.0077 and est["run_id"] == RUN and not est["over_budget"]
    assert (est["with_text"], est["without_text"], est["duplicates"]) == (5, 0, 0)
    assert (est["usd_per_sheet"], est["margin"]) == (0.0014, 1.10)  # the screen shows the formula
    calls: list[str] = []
    real = intake.info
    monkeypatch.setattr(intake, "info", lambda pdf: calls.append(pdf.name) or real(pdf))
    again = client.post("/runs/estimate", json={"corpus": "baldor"}).json()
    assert again == est and calls == []  # plan D18: the scan is cached
    assert client.post("/runs/estimate", json={}).status_code == 422
    assert client.post("/runs/estimate", json={"folder": "Z:/no/such/folder"}).status_code == 422


def test_start_runs_in_process_and_finishes(client: TestClient, ws: config.Settings) -> None:
    r = client.post("/runs", json={"corpus": "baldor", "concurrency": 2})
    assert r.status_code == 202 and r.json()["run_id"] == RUN
    _wait(client, RUN)
    blocked = client.post("/runs/estimate", json={"corpus": "baldor"}).json()["blocked"]
    assert blocked == f"run {RUN} already exists: resume it instead"  # the button says so before confirming
    store = Store.open(ws.store_path, readonly=True)
    assert store.run(RUN)["status"] == "done"  # type: ignore[index]
    assert store.api_calls_count() == 10  # 5 sheets x 2 turns, through ember.py (mocked)
    assert (ws.runs_dir / RUN / "events.jsonl").is_file()
    assert client.post("/runs", json={"corpus": "baldor"}).status_code == 409  # exists: resume instead


def test_start_is_refused_like_the_cli(
    client: TestClient,
    ws: config.Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    lock = ws.ledger_path.with_suffix(".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("4242", encoding="utf-8")  # a CLI run spending in another process
    refused = client.post("/runs", json={"corpus": "baldor"})
    assert refused.status_code == 409 and "pid 4242" in refused.json()["detail"]
    lock.unlink()

    def dirty(repo: Any) -> str:
        raise DirtyTree("backlog/ has uncommitted changes")

    monkeypatch.setattr(commands, "require_clean", dirty)
    assert client.post("/runs", json={"corpus": "baldor"}).status_code == 409
    monkeypatch.setattr(commands, "require_clean", lambda repo: "abc1234")
    monkeypatch.setattr(config, "BUDGET_STOP_USD", 0.16)  # $0.1576 spent: $0.0024 left < $0.0077
    over = client.post("/runs", json={"corpus": "baldor"})
    assert over.status_code == 409 and "above" in over.json()["detail"]
    assert not ws.store_path.exists() or Store.open(ws.store_path, readonly=True).run(RUN) is None


def test_estimate_names_what_would_refuse_a_start(
    client: TestClient,
    ws: config.Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert client.post("/runs/estimate", json={"corpus": "baldor"}).json()["blocked"] is None
    lock = ws.ledger_path.with_suffix(".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("4242", encoding="utf-8")
    assert "pid 4242" in client.post("/runs/estimate", json={"corpus": "baldor"}).json()["blocked"]
    lock.unlink()

    def dirty(repo: Any) -> str:
        raise DirtyTree("backlog/ has uncommitted changes: commit first")

    monkeypatch.setattr(commands, "require_clean", dirty)
    est = client.post("/runs/estimate", json={"corpus": "baldor"})
    assert est.status_code == 200 and est.json()["blocked"].startswith("backlog/ has uncommitted changes")


def test_pause_resume_and_their_refusals(
    client: TestClient, ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time

    import tests.integration.test_cli as cli_tests

    real = cli_tests._handler
    monkeypatch.setattr(
        cli_tests, "_handler", lambda request: time.sleep(0.15) or real(request)
    )  # ~1.5 s run
    assert client.post(f"/runs/{RUN}/pause").status_code == 409  # not running here
    assert client.post("/runs", json={"corpus": "baldor", "concurrency": 1}).status_code == 202
    assert client.post(f"/runs/{RUN}/pause").status_code == 202
    _wait(client, RUN)
    store = Store.open(ws.store_path, readonly=True)
    assert store.run(RUN)["status"] == "paused"  # type: ignore[index]
    done_before = sum(s["status"] == "done" for s in store.sheets(RUN))
    assert done_before < 5
    assert client.post(f"/runs/{RUN}/resume").status_code == 202
    _wait(client, RUN)
    store = Store.open(ws.store_path, readonly=True)
    assert store.run(RUN)["status"] == "done"  # type: ignore[index]
    assert store.api_calls_count() == 10  # done sheets were never sent again (03 §1)
    store = Store.open(ws.store_path)
    store.set_run_status(RUN, "paused_budget")
    store.close()
    refused = client.post(f"/runs/{RUN}/resume")
    assert refused.status_code == 409 and "budget" in refused.json()["detail"]
    assert client.post("/runs/nope/resume").status_code == 404


def test_resolve_resolves_the_whole_item_with_one_audit_row_per_flag(
    client: TestClient,
    ws: config.Settings,
) -> None:
    from tests.integration.test_api_read import RUN as READ_RUN
    from tests.integration.test_api_read import _flag, _sheet

    store = Store.open(ws.store_path)
    store.create_run(
        READ_RUN, corpus="baldor", prompt_version="agent-v4.1", effort="minimal", commit="abc1234"
    )
    sid = _sheet(store, "CCPX1")
    a = _flag(store, sid, "enclosure", "contradiction", "perf_header_enclosure")
    b = _flag(store, sid, "enclosure", "contradiction", "perf_header_enclosure", other_page=8)
    other = _flag(store, sid, "frame", "contradiction", "nameplate_vs_spec")
    store.conn.commit()
    store.close()
    r = client.post(f"/flags/{b}/resolve", json={"action": "accept"})
    assert r.status_code == 200 and r.json() == {
        "flag_ids": [a, b],
        "status": "accepted",
        "value_after": "XPFC",
    }
    check = Store.open(ws.store_path, readonly=True)
    audit = check.conn.execute("SELECT flag_id, action, before, after FROM audit ORDER BY id").fetchall()
    assert [tuple(x) for x in audit] == [(a, "accept", "XPFC", "XPFC"), (b, "accept", "XPFC", "XPFC")]
    assert check.conn.execute("SELECT status FROM flags WHERE id = ?", (other,)).fetchone()[0] == "open"
    assert client.post(f"/flags/{a}/resolve", json={"action": "accept"}).status_code == 409  # already done
    assert (
        client.post(f"/flags/{other}/resolve", json={"action": "edit"}).status_code == 422
    )  # edit needs a value
    edited = client.post(f"/flags/{other}/resolve", json={"action": "edit", "value": "215T"}).json()
    assert edited["status"] == "edited" and edited["value_after"] == "215T"
    assert client.post("/flags/99999/resolve", json={"action": "accept"}).status_code == 404
    assert client.post(f"/flags/{other}/skip").status_code in (404, 405)  # Skip is UI-only (03 §2)


def test_pattern_action_and_undo_through_the_api(client: TestClient, ws: config.Settings) -> None:
    from tests.integration.test_api_read import RUN as READ_RUN
    from tests.integration.test_api_read import _flag, _sheet

    store = Store.open(ws.store_path)
    store.create_run(
        READ_RUN, corpus="baldor", prompt_version="agent-v4.1", effort="minimal", commit="abc1234"
    )
    s1, s2 = _sheet(store, "CCPX1"), _sheet(store, "CCPX2")
    _flag(store, s1, "enclosure", "contradiction", "perf_header_enclosure")
    _flag(store, s1, "enclosure", "contradiction", "perf_header_enclosure", other_page=8)
    _flag(store, s2, "enclosure", "contradiction", "perf_header_enclosure")
    other = _flag(store, s2, "frame", "contradiction", "nameplate_vs_spec")
    store.conn.commit()
    store.close()
    body = {"run": READ_RUN, "type": "contradiction", "cause": "perf_header_enclosure", "action": "accept"}
    done = client.post("/patterns/resolve", json=body)
    assert done.status_code == 200 and (done.json()["n_items"], done.json()["n_flags"]) == (2, 3)
    bulk_id = done.json()["bulk_id"]
    queue = client.get("/queue", params={"run": READ_RUN}).json()
    causes = {c["cause"]: c for g in queue["groups"] for c in g["causes"]}
    applied = causes["perf_header_enclosure"]  # still listed with no open card: "applied to 2 · Undo"
    assert applied["n_items"] == 0
    assert applied["applied"] == {"bulk_id": bulk_id, "n_items": 2, "n_flags": 3, "undoable": True}
    assert causes["nameplate_vs_spec"]["applied"] is None
    assert client.post("/patterns/resolve", json=body).status_code == 409  # nothing open left
    undone = client.post("/patterns/undo", json={"bulk_id": bulk_id})
    assert undone.status_code == 200 and undone.json() == {"bulk_id": bulk_id, "n_flags": 3}
    queue = client.get("/queue", params={"run": READ_RUN}).json()
    causes = {c["cause"]: c for g in queue["groups"] for c in g["causes"]}
    assert (
        causes["perf_header_enclosure"]["n_items"] == 2 and causes["perf_header_enclosure"]["applied"] is None
    )
    assert client.post("/patterns/undo", json={"bulk_id": bulk_id}).status_code == 409  # undone already
    check = Store.open(ws.store_path, readonly=True)
    rows = check.conn.execute(
        "SELECT action, COUNT(*) FROM audit WHERE bulk_id = ? GROUP BY action", (bulk_id,)
    )
    assert dict(rows.fetchall()) == {"accept": 3, "undo": 3}
    assert check.conn.execute("SELECT status FROM flags WHERE id = ?", (other,)).fetchone()[0] == "open"
    bad = {**body, "action": "edit"}
    assert client.post("/patterns/resolve", json=bad).status_code == 422  # no edit for a whole pattern
    no_header = TestClient(client.app, base_url="http://127.0.0.1")
    assert no_header.post("/patterns/resolve", json=body).status_code == 403  # writes need X-Backlog


def test_register_load_dev_and_csv_never_sealed(client: TestClient, ws: config.Settings) -> None:
    dev = client.post("/register/load", data={"source": "dev"})
    assert dev.status_code == 200 and dev.json()["rows"] >= 2
    good = "catalog,field,value,source\nAAA1,frame,213T,Plant CMMS\n"
    up = client.post("/register/load", data={"source": "csv"}, files={"file": ("r.csv", good, "text/csv")})
    assert up.json() == {"source": "csv", "rows": 1, "catalogs": 1}
    bad = client.post(
        "/register/load", data={"source": "csv"}, files={"file": ("r.csv", "a,b\n1,2\n", "text/csv")}
    )
    assert bad.status_code == 422 and "columns" in bad.json()["detail"]
    sealed = "catalog,field,value,source\nAAA1,frame,213T,sealed\n"
    assert client.post("/register/load", data={"source": "csv"},
                       files={"file": ("r.csv", sealed, "text/csv")}).status_code == 422  # fmt: skip
    assert client.post("/register/load", data={"source": "sealed"}).status_code == 422  # CLI only
    rows = (
        Store.open(ws.store_path, readonly=True)
        .conn.execute("SELECT COUNT(*) FROM register WHERE source = 'sealed'")
        .fetchone()[0]
    )
    assert rows == 0
    sources = {r["source"]: r for r in client.get("/register").json()}
    assert sources["Plant CMMS"] == {"source": "Plant CMMS", "rows": 1, "catalogs": 1}
    assert "sealed" not in sources and len(sources) >= 2  # the dev rows' source(s) too


def test_other_websites_cannot_write(ws: config.Settings) -> None:
    """Review U5 (CSRF): a cross-site form POST can't resume, start or load; only this machine's screens."""
    bare = TestClient(create_app(ws), base_url="http://127.0.0.1")
    assert bare.post(f"/runs/{RUN}/resume").status_code == 403  # no X-Backlog header (a plain form POST)
    evil = {"X-Backlog": "1", "Origin": "https://evil.example"}
    assert bare.post(f"/runs/{RUN}/resume", headers=evil).status_code == 403
    assert bare.post("/register/load", data={"source": "dev"}, headers=evil).status_code == 403
    local = {"X-Backlog": "1", "Origin": "http://localhost:5173"}
    assert bare.post("/register/load", data={"source": "dev"}, headers=local).status_code == 200
    assert bare.get("/budget").status_code == 200  # reads need nothing


def test_concurrency_must_be_positive(client: TestClient) -> None:
    assert client.post("/runs", json={"corpus": "baldor", "concurrency": 0}).status_code == 422


def test_one_run_at_a_time_even_on_a_double_click(
    client: TestClient, ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review U5: the slot is reserved atomically; the second start is refused, not silently lost."""
    import time

    import tests.integration.test_cli as cli_tests

    real = cli_tests._handler
    monkeypatch.setattr(cli_tests, "_handler", lambda request: time.sleep(0.1) or real(request))
    runs = client.app.state.runs  # type: ignore[attr-defined]
    assert client.post("/runs", json={"corpus": "baldor", "concurrency": 1}).status_code == 202
    with pytest.raises(run_control.RunConflict):
        runs.start_new(commands.select(ws, corpus_name="dev", folder=None, trial=None, seed=1, include_dc=0,
                                       exclude_sealed=False, exclude_dev=False),
                       run_id="dev-abc1234", commit="abc1234", concurrency=1, est_usd=0.0)  # fmt: skip
    assert client.post("/runs", json={"corpus": "dev"}).status_code == 409
    _wait(client, RUN)


def test_a_run_that_never_starts_spending_is_marked_failed(
    client: TestClient, ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review U5: a CLI run takes the ledger lock between the check and the thread: failed, not "running"."""
    from backlog import ember

    def taken(**_: Any) -> Any:
        raise ConfigError("another backlog session is spending (lock ..., pid 9)")

    monkeypatch.setattr(ember, "session", taken)
    assert client.post("/runs", json={"corpus": "baldor"}).status_code == 202
    _wait(client, RUN)
    store = Store.open(ws.store_path, readonly=True)
    assert store.run(RUN)["status"] == "failed"  # type: ignore[index]
    events = (ws.runs_dir / RUN / "events.jsonl").read_text(encoding="utf-8")
    assert '"status": "failed"' in events  # the Live screen sees it end
    assert client.app.state.runs.running() == []  # type: ignore[attr-defined]


def test_shutdown_pauses_then_cancels_and_releases_the_ledger(
    client: TestClient, ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review U5: stopping `backlog serve` mid-run leaves no billed call off the ledger and no lock behind."""
    import time

    import tests.integration.test_cli as cli_tests

    real = cli_tests._handler
    monkeypatch.setattr(cli_tests, "_handler", lambda request: time.sleep(0.15) or real(request))
    assert client.post("/runs", json={"corpus": "baldor", "concurrency": 2}).status_code == 202
    time.sleep(0.2)
    client.app.state.runs.shutdown(pause_grace_s=5, cancel_grace_s=5)  # type: ignore[attr-defined]
    assert client.app.state.runs.running() == []  # type: ignore[attr-defined]
    assert not ws.ledger_path.with_suffix(".lock").exists()
    store = Store.open(ws.store_path, readonly=True)
    assert store.run(RUN)["status"] == "paused"  # type: ignore[index]
    ledger_lines = len(ws.ledger_path.read_text(encoding="utf-8").splitlines())
    assert ledger_lines == 1 + store.api_calls_count()  # opening line + one per call (05 §3)


def test_shutdown_cancels_calls_in_flight_and_bills_them_as_hangs(
    client: TestClient, ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review U5: calls that never answer are cancelled after the pause grace; each gets its ledger line
    as a billed hang ($0.002, CLAUDE.md §2.3), the lock goes, and the run can be resumed."""
    import asyncio
    import time

    import httpx

    import tests.integration.test_cli as cli_tests

    async def never(request: httpx.Request) -> httpx.Response:
        await asyncio.Event().wait()  # Ember never answers
        raise AssertionError("unreachable")

    monkeypatch.setattr(cli_tests, "_handler", never)
    assert client.post("/runs", json={"corpus": "baldor", "concurrency": 2}).status_code == 202
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:  # wait until two sheets have a call in flight
        if ws.store_path.is_file():
            store = Store.open(ws.store_path, readonly=True)
            running = sum(s["status"] == "running" for s in store.sheets(RUN))
            store.close()
            if running == 2:
                break
        time.sleep(0.05)
    time.sleep(0.2)
    client.app.state.runs.shutdown(pause_grace_s=0.3, cancel_grace_s=10)  # type: ignore[attr-defined]
    assert client.app.state.runs.running() == []  # type: ignore[attr-defined]
    assert not ws.ledger_path.with_suffix(".lock").exists()
    lines = [json.loads(x) for x in ws.ledger_path.read_text(encoding="utf-8").splitlines()][1:]
    assert len(lines) == 2 and all(
        x["assumed_billed"] and x["cost_usd"] == config.HANG_COST_USD for x in lines
    )
    store = Store.open(ws.store_path, readonly=True)
    assert store.api_calls_count() == 2  # the same two calls, in the store too (05 §3)
    assert store.run(RUN)["status"] == "paused"  # type: ignore[index]  (resumable, not failed)


def test_the_first_ctrl_c_starts_the_run_shutdown_and_ends_streams(ws: config.Settings) -> None:
    """Review U5: uvicorn waits for open streams and a second Ctrl+C skips the app's shutdown hook, so
    the first exit signal itself starts RunManager.shutdown on a thread that outlives a force quit."""
    import signal

    import uvicorn

    from backlog.api.serve import SafeServer

    app = create_app(ws)
    calls: list[int] = []
    app.state.runs.shutdown = lambda: calls.append(1)
    server = SafeServer(uvicorn.Config(app), app)
    server.handle_exit(signal.SIGINT, None)
    assert server.stopper is not None and not server.stopper.daemon
    server.stopper.join(5)
    assert calls == [1] and app.state.shutting_down is True and server.should_exit
    server.handle_exit(signal.SIGINT, None)  # the second Ctrl+C: force quit, shutdown not started twice
    assert server.force_exit and calls == [1]


async def test_event_streams_end_when_the_api_shuts_down(ws: config.Settings) -> None:
    from backlog.api.sse import stream_events

    path = ws.runs_dir / RUN / "events.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text('{"t": 0.1, "type": "status", "status": "paused"}\n', encoding="utf-8")  # not final
    Store.open(ws.store_path).close()

    async def connected() -> bool:
        return False

    out = [m async for m in stream_events(path, ws.store_path, is_disconnected=connected, poll_s=0.01,
                                          should_stop=lambda: True)]  # fmt: skip
    assert out[0].startswith("retry:") and len(out) == 2  # retry + the one event, then it ends


def test_a_resume_that_loses_the_lock_never_marks_the_run_failed(
    client: TestClient, ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review U5: a CLI `--resume` may hold the lock and be spending on this very run."""
    from backlog import ember

    assert client.post("/runs", json={"corpus": "baldor"}).status_code == 202
    _wait(client, RUN)
    store = Store.open(ws.store_path)
    store.set_run_status(RUN, "running")  # as the CLI's resume would have set it
    store.close()

    def taken(**_: Any) -> Any:
        raise ConfigError("another backlog session is spending (lock ..., pid 9)")

    monkeypatch.setattr(ember, "session", taken)
    assert client.post(f"/runs/{RUN}/resume").status_code == 202
    _wait(client, RUN)
    assert Store.open(ws.store_path, readonly=True).run(RUN)["status"] == "running"  # type: ignore[index]


def test_estimate_scan_cache_survives_changes_corruption_and_bad_pdfs(
    client: TestClient, ws: config.Settings
) -> None:
    first = client.post("/runs/estimate", json={"corpus": "baldor"}).json()
    cache = ws.data_dir / "cache" / "scan.json"
    cache.write_text("[1, 2]", encoding="utf-8")  # valid JSON, wrong shape: rebuilt
    assert client.post("/runs/estimate", json={"corpus": "baldor"}).json() == first
    pdf = ws.phase0_dir / "cc" / "pdf" / "AAA1.pdf"
    pdf.write_bytes(pdf.read_bytes() + b"\n% changed\n")  # changed file: rescanned, not served stale
    assert json.loads(cache.read_text(encoding="utf-8"))[str(pdf)]["stamp"][0] != pdf.stat().st_size
    client.post("/runs/estimate", json={"corpus": "baldor"})
    assert json.loads(cache.read_text(encoding="utf-8"))[str(pdf)]["stamp"][0] == pdf.stat().st_size
    pdf.write_bytes(b"%PDF-1.4 not really a pdf")  # pypdf can't read it: hashed anyway, no 500
    broken = client.post("/runs/estimate", json={"corpus": "baldor"})
    assert broken.status_code == 200 and broken.json()["without_text"] == 1


def test_no_run_starts_once_shutdown_has_begun(client: TestClient) -> None:
    """Review U5: a POST /runs that finishes after Ctrl+C must not start spending."""
    client.app.state.runs.shutdown()  # type: ignore[attr-defined]
    refused = client.post("/runs", json={"corpus": "baldor"})
    assert refused.status_code == 409 and "shutting down" in refused.json()["detail"]
