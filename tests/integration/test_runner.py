"""Runner + events (Phase 2 U4): the real `ember.call` over an async MockTransport with seeded latencies, so
ledger lines, api_calls rows, the ledger lock and events.jsonl all behave as in a run. No network, no key.
"""

import asyncio
import contextlib
import json
import logging
import random
import re
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from backlog import agent, config, ember, runner
from backlog.errors import BudgetStop
from backlog.events import Bus, read_events
from backlog.models import SheetRef
from backlog.store import Store
from tests.conftest import write_text_pdf
from tests.integration.test_eval_dev import _final_for
from tests.unit.test_agent import DRAFT, final_response, tool_response

RUN = "full-test"


class Api:
    """Turn 0: a physics-check call; turn 1: the final (invalid for catalogs in `bad`). Seeded latencies."""

    def __init__(self, seed: int = 1) -> None:
        self.bad: set[str] = set()
        self.rng = random.Random(seed)
        self.block = asyncio.Event()
        self.block.set()

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(self.rng.uniform(0, 0.01))
        await self.block.wait()
        body = json.loads(request.content)
        found = re.search(r"CUSTOMER INFORMATION PACKET (\w+)", json.dumps(body["input"]))
        assert found is not None
        code = found.group(1)
        turn = sum(1 for item in body["input"] if item.get("type") == "function_call_output")
        if turn == 0:
            return httpx.Response(200, json=tool_response(("run_physics_check", DRAFT)))
        if code in self.bad:
            return httpx.Response(200, json=final_response('{"fields": {}}'))
        return httpx.Response(200, json=_final_for(code))


@pytest.fixture
def api(settings: config.Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[Api]:
    handler = Api()
    real = ember.session

    @contextlib.asynccontextmanager
    async def session(**kwargs: Any) -> AsyncIterator[ember.Session]:
        async with real(**kwargs, api_key="test-key-0000", transport=httpx.MockTransport(handler)) as s:
            yield s

    monkeypatch.setattr(ember, "session", session)
    yield handler


def _sheets(tmp_path: Path, n: int) -> list[SheetRef]:
    folder = tmp_path / "pdfs"
    folder.mkdir()
    refs = []
    for i in range(n):
        code = f"C{i:03d}"
        pdf = write_text_pdf(
            folder / f"{code}.pdf", [f"CUSTOMER INFORMATION PACKET {code}\nSpeed | 1775 RPM"]
        )
        refs.append(SheetRef(code, pdf, "AC"))
    return refs


def _setup(settings: config.Settings, tmp_path: Path, n: int) -> tuple[Store, runner.Prepared]:
    store = Store.open(settings.store_path, ledger=settings.ledger_path)
    store.create_run(
        RUN, corpus="baldor", prompt_version=config.PROMPT_VERSION, effort=config.EFFORT, commit="abc1234"
    )
    return store, runner.prepare(store, RUN, _sheets(tmp_path, n), check_motor=False)


def _calls_per_sheet(store: Store) -> dict[int, int]:
    rows = store.conn.execute("SELECT sheet_id, COUNT(*) FROM api_calls WHERE run_id = ? GROUP BY 1", (RUN,))
    return {r[0]: r[1] for r in rows}


def _statuses(store: Store) -> dict[str, str]:
    return {s["catalog_file"]: s["status"] for s in store.sheets(RUN)}


def _bus(settings: config.Settings) -> Bus:
    ticks = iter(range(10**6))
    return Bus(runner.events_path(settings.runs_dir, RUN), clock=lambda: float(next(ticks)))


async def test_50_sheets_finish_with_the_right_statuses(
    settings: config.Settings, api: Api, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    api.bad = {"C007", "C031"}
    store, prep = _setup(settings, tmp_path, 50)
    caplog.set_level(logging.INFO, logger="backlog")
    summary = await runner.Runner(store, RUN, concurrency=8, bus=_bus(settings)).run(prep.sheets)
    statuses = _statuses(store)
    assert summary.status == "done" and summary.by_status == {"done": 48, "error": 2}
    assert statuses["C007"] == statuses["C031"] == "error"
    calls = _calls_per_sheet(store)
    bad_ids = {s["id"] for s in store.sheets(RUN) if s["catalog_file"] in api.bad}
    assert all(calls[i] == 4 for i in bad_ids)  # 2 turns, tried twice: once more at the end of the run
    assert all(n == 2 for i, n in calls.items() if i not in bad_ids)
    assert store.run(RUN)["spent_usd"] == pytest.approx(store.api_calls_total(RUN))  # type: ignore[index]
    assert sum(1 for r in caplog.records if getattr(r, "event", "") == "progress") == 1  # plan B2: at 50
    assert not (settings.data_dir / "ledger.lock").exists()


async def test_events_are_ordered_with_one_sheet_done_per_finished_sheet(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    store, prep = _setup(settings, tmp_path, 12)
    await runner.Runner(store, RUN, concurrency=4, bus=_bus(settings)).run(prep.sheets)
    events = read_events(runner.events_path(settings.runs_dir, RUN))
    times = [e["t"] for e in events]
    assert times == sorted(times)
    done = [e for e in events if e["type"] == "sheet_done"]
    assert sorted(e["row"]["catalog"] for e in done) == [f"C{i:03d}" for i in range(12)]
    tool_calls = [e for e in events if e["type"] == "tool_call"]
    assert len(tool_calls) == 12 and tool_calls[0]["note"].startswith("check:")
    assert {e["type"] for e in events} == {"status", "tool_call", "sheet_done", "cost"}
    assert [e["status"] for e in events if e["type"] == "status"] == ["running", "done"]


async def test_pause_then_resume_makes_no_repeat_calls_for_done_sheets(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    store, prep = _setup(settings, tmp_path, 20)
    first = runner.Runner(store, RUN, concurrency=4, bus=_bus(settings))
    first.bus.subscribe(lambda e: first.pause("test") if e["type"] == "sheet_done" else None)
    summary = await first.run(prep.sheets)
    assert summary.status == "paused" and 0 < summary.by_status.get("done", 0) < 20
    before = {i: n for i, n in _calls_per_sheet(store).items() if _sheet_status(store, i) == "done"}
    resumed = await runner.Runner(store, RUN, concurrency=4, bus=_bus(settings)).run(prep.sheets)
    assert resumed.status == "done" and resumed.by_status == {"done": 20}
    after = _calls_per_sheet(store)
    assert all(after[i] == n for i, n in before.items())  # zero repeat calls for done sheets
    assert not (settings.data_dir / "ledger.lock").exists()


def _sheet_status(store: Store, sheet_id: int) -> str:
    return str(store.conn.execute("SELECT status FROM sheets WHERE id = ?", (sheet_id,)).fetchone()[0])


async def test_second_ctrl_c_cancels_running_sheets_and_resume_redoes_them(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    store, prep = _setup(settings, tmp_path, 6)
    api.block.clear()  # every call waits: all running sheets are mid-call
    r = runner.Runner(store, RUN, concurrency=3, bus=_bus(settings))
    task = asyncio.create_task(r.run(prep.sheets))
    await asyncio.sleep(0.05)
    presses = iter([100.0, 102.0])  # a deliberate second press, 2 s later
    r.clock = lambda: next(presses)
    r.on_sigint()  # first: pause
    r.on_sigint()  # second: cancel the running sheets
    summary = await task
    assert summary.status == "paused"
    assert sorted(_statuses(store).values()) == ["queued"] * 3 + ["running"] * 3
    hangs = store.conn.execute("SELECT COUNT(*) FROM api_calls WHERE assumed_billed = 1").fetchone()[0]
    assert hangs == 3  # each cancelled call recorded as a billed hang (CLAUDE.md §2.3)
    assert not (settings.data_dir / "ledger.lock").exists()
    api.block.set()
    resumed = await runner.Runner(store, RUN, concurrency=3, bus=_bus(settings)).run(prep.sheets)
    assert resumed.by_status == {"done": 6}


async def test_one_ctrl_c_delivered_twice_only_pauses(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    """R1 re-trial, Nov 29: on Windows one key press reached the runner twice and cancelled 15 sheets."""
    store, prep = _setup(settings, tmp_path, 6)
    api.block.clear()
    r = runner.Runner(store, RUN, concurrency=3, bus=_bus(settings))
    task = asyncio.create_task(r.run(prep.sheets))
    await asyncio.sleep(0.05)
    presses = iter([100.0, 100.2])  # the same press, 0.2 s apart
    r.clock = lambda: next(presses)
    r.on_sigint()
    r.on_sigint()
    api.block.set()  # in-flight calls now finish
    summary = await task
    assert summary.status == "paused" and summary.by_status.get("done") == 3  # running sheets finished
    assert store.conn.execute("SELECT COUNT(*) FROM api_calls WHERE assumed_billed = 1").fetchone()[0] == 0


async def test_budget_stop_is_final(
    settings: config.Settings, api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, prep = _setup(settings, tmp_path, 5)
    real = agent.run_sheet

    async def stop_on_c002(pdf: Path, **kwargs: Any) -> Any:
        if pdf.stem == "C002":
            raise BudgetStop("at the stop")
        return await real(pdf, **kwargs)

    monkeypatch.setattr(agent, "run_sheet", stop_on_c002)
    summary = await runner.Runner(store, RUN, concurrency=1, bus=_bus(settings)).run(prep.sheets)
    assert summary.status == "paused_budget" and _statuses(store)["C002"] == "queued"
    with pytest.raises(BudgetStop, match="can't be resumed"):
        await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)


async def test_run_level_error_marks_the_run_failed(
    settings: config.Settings, api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backlog.errors import ConfigError

    store, prep = _setup(settings, tmp_path, 3)

    async def rejected(pdf: Path, **kwargs: Any) -> Any:
        raise ConfigError("Meta rejected MODEL_API_KEY")

    monkeypatch.setattr(agent, "run_sheet", rejected)
    with pytest.raises(ConfigError):
        await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)
    assert store.run(RUN)["status"] == "failed"  # type: ignore[index]


@pytest.mark.parametrize(("bad", "paused"), [(3, True), (2, False)])  # 6% vs 4% of 50 (plan B3)
async def test_sanity_stop_on_error_rate(
    settings: config.Settings,
    api: Api,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    bad: int,
    paused: bool,
) -> None:
    monkeypatch.setattr(runner, "SANITY_AFTER", 50)
    api.bad = {f"C{i:03d}" for i in range(bad)}
    store, prep = _setup(settings, tmp_path, 60)
    summary = await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)
    assert (summary.status == "paused") is paused
    assert ("errors" in (summary.paused_reason or "")) is paused
    if paused:  # resumable
        api.bad = set()
        assert (await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)).status == "done"


@pytest.mark.parametrize(("factor", "paused"), [(0.93, True), (1.07, False)])  # $/sheet just over / under
async def test_sanity_stop_on_cost(
    settings: config.Settings,
    api: Api,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    factor: float,
    paused: bool,
) -> None:
    per_sheet = 2 * ember.cost(tool_response()["usage"])  # every sheet: 2 calls of the same usage
    monkeypatch.setattr(runner, "SANITY_AFTER", 10)
    monkeypatch.setattr(runner, "SANITY_MAX_USD_PER_SHEET", per_sheet * factor)
    store, prep = _setup(settings, tmp_path, 15)
    summary = await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)
    assert (summary.status == "paused") is paused


async def test_prepare_skips_duplicates_and_marks_non_motor_pdfs(
    settings: config.Settings, tmp_path: Path
) -> None:
    store = Store.open(settings.store_path)
    store.create_run(RUN, corpus="folder", prompt_version="agent-v4", effort="minimal", commit="abc1234")
    motor = write_text_pdf(tmp_path / "m.pdf", ["CUSTOMER INFORMATION PACKET M\n5 HP 1750 RPM"])
    copy = write_text_pdf(tmp_path / "m_copy.pdf", ["CUSTOMER INFORMATION PACKET M\n5 HP 1750 RPM"])
    encoder = write_text_pdf(tmp_path / "enc.pdf", ["Encoder manual\nResolution 1024"])
    refs = [SheetRef(p.stem, p, None) for p in (motor, copy, encoder)]
    prep = runner.prepare(store, RUN, refs, check_motor=True)
    assert [r.catalog for r in prep.sheets.values()] == ["m"]
    assert [r.catalog for r in prep.duplicates] == ["m_copy"] and [r.catalog for r in prep.unsupported] == [
        "enc"
    ]
    assert {s["catalog_file"]: s["status"] for s in store.sheets(RUN)} == {
        "m": "queued",
        "enc": "unsupported",
    }
    run = store.run(RUN)
    assert (run["n_found"], run["n_sheets"]) == (3, 2)  # type: ignore[index]
    assert runner.prepare(store, RUN, refs, check_motor=True).sheets == prep.sheets  # idempotent on resume


async def test_sigint_is_routed_to_the_runner_and_restored() -> None:
    """Plan Q10: during a run SIGINT calls the runner (via call_soon_threadsafe), then it is restored."""
    import signal

    calls: list[int] = []
    before = signal.getsignal(signal.SIGINT)
    with runner.sigint_handler(lambda: calls.append(1)):
        signal.raise_signal(signal.SIGINT)
        await asyncio.sleep(0.01)
    assert calls == [1] and signal.getsignal(signal.SIGINT) is before


async def test_a_crashing_step_stops_the_run_before_more_sheets_are_billed(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    """Review U4 blocker: an exception in finish_sheet (a step or the store) must start no more sheets."""
    store, prep = _setup(settings, tmp_path, 6)

    def broken_step(item: runner.Finished) -> runner.Finished:
        raise RuntimeError("normalise bug")

    with pytest.raises(RuntimeError, match="normalise bug"):
        await runner.Runner(store, RUN, concurrency=1, steps=[broken_step]).run(prep.sheets)
    assert store.run(RUN)["status"] == "failed"  # type: ignore[index]
    assert len(_calls_per_sheet(store)) == 1  # only the first sheet was ever sent
    assert not (settings.data_dir / "ledger.lock").exists()


async def test_a_second_process_never_marks_the_live_run_failed(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    """Review U4: `--resume` while the run is live is refused by the ledger lock and changes nothing."""
    from backlog.errors import ConfigError

    store, prep = _setup(settings, tmp_path, 2)
    store.set_run_status(RUN, "running")
    (settings.data_dir / "ledger.lock").write_text("12345", encoding="utf-8")  # the live run holds it
    with pytest.raises(ConfigError, match="another backlog"):
        await runner.Runner(store, RUN, concurrency=1, bus=_bus(settings)).run(prep.sheets)
    assert store.run(RUN)["status"] == "running"  # type: ignore[index]
    assert read_events(runner.events_path(settings.runs_dir, RUN)) == []


async def test_sanity_stop_measures_the_first_200_across_a_resume(
    settings: config.Settings, api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review U4: paused at 30 of the first 50 with 3 errors among them → the check at 50 still sees 6%."""
    monkeypatch.setattr(runner, "SANITY_AFTER", 50)
    api.bad = {"C000", "C001", "C002"}
    store, prep = _setup(settings, tmp_path, 60)
    first = runner.Runner(store, RUN, concurrency=1)
    first.bus.subscribe(
        lambda e: first.pause("test") if e["type"] == "sheet_done" and e["row"]["catalog"] == "C029" else None
    )
    assert (await first.run(prep.sheets)).status == "paused"
    summary = await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)
    assert summary.status == "paused" and "errors" in (summary.paused_reason or "")


async def test_error_sheets_get_a_sheet_done_event(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    api.bad = {"C001"}
    store, prep = _setup(settings, tmp_path, 3)
    await runner.Runner(store, RUN, concurrency=1, bus=_bus(settings)).run(prep.sheets)
    done = [
        e["row"] for e in read_events(runner.events_path(settings.runs_dir, RUN)) if e["type"] == "sheet_done"
    ]
    assert [r["status"] for r in done if r["catalog"] == "C001"] == ["error", "error"]  # first pass + retry


async def test_stored_sheet_is_normalised(settings: config.Settings, api: Api, tmp_path: Path) -> None:
    """Plan U5 [D]: a run's stored sheet carries value_norm, units, derived states and motor-type columns."""
    store, prep = _setup(settings, tmp_path, 1)
    await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)
    sheet = store.sheets(RUN)[0]
    assert (sheet["motor_type"], sheet["motor_type_source"], sheet["explosion_proof"]) == ("AC", "ember", 1)
    assert sheet["catalog_extracted"] == "C000"
    rows = {
        r["field"]: dict(r)
        for r in store.conn.execute("SELECT * FROM fields WHERE sheet_id = ?", (sheet["id"],))
    }
    assert (rows["enclosure"]["value_raw"], rows["enclosure"]["value_norm"], rows["enclosure"]["state"]) == (
        "XPFC",
        "TEFC",
        "flagged",
    )
    assert rows["catalog_number"]["page_check"] == 1  # "C000" is printed on page 1


async def test_ember_dc_on_an_ac_listed_motor_gets_the_info_flag(
    settings: config.Settings, api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_schema import good_final

    def dc_final(code: str) -> dict[str, Any]:
        final = good_final()
        final["motor_type"] = {"value": "DC", "page": 1}
        final["fields"]["catalog_number"] = {"value": code, "page": 1}
        return final_response(json.dumps(final))

    monkeypatch.setattr(sys.modules[__name__], "_final_for", dc_final)
    store, prep = _setup(settings, tmp_path, 1)
    await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)
    sheet = store.sheets(RUN)[0]
    assert (sheet["motor_type"], sheet["motor_type_source"]) == ("DC", "ember")
    flags = store.conn.execute(
        "SELECT type, cause, status, source FROM flags WHERE field = 'motor_type'"
    ).fetchall()
    assert [tuple(f) for f in flags] == [("judgement", "other", "info", "code")]


def _register(store: Store, catalog: str, **values: str) -> None:
    rows = [
        {"catalog": catalog, "field": f, "value": v, "source": "test register"} for f, v in values.items()
    ]
    store.add_register_rows(rows, sealed_lock=Path("never.lock"))  # type: ignore[arg-type]


async def test_end_to_end_agent_normalise_compare_store_event(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    """Plan Q13 [D]: one sheet through agent → normalise → register compare → store → sheet_done."""
    store, prep = _setup(settings, tmp_path, 1)
    _register(store, "C000", enclosure="TEFC", frame="213T", phase="3")  # good_final: XPFC, frame/phase blank
    await runner.Runner(store, RUN, concurrency=1, bus=_bus(settings)).run(prep.sheets)
    sid = store.sheets(RUN)[0]["id"]
    flags = store.conn.execute(
        "SELECT field, type, cause, status, source FROM flags WHERE source = 'code' ORDER BY field"
    ).fetchall()
    assert [tuple(f) for f in flags] == [
        ("enclosure", "register_mismatch", "other", "open", "code"),  # XPFC vs TEFC: explosion-proof differs
        ("frame", "register_mismatch", "other", "open", "code"),
        ("phase", "register_mismatch", "other", "open", "code"),
    ]
    regs = dict(
        store.conn.execute("SELECT field, register_value FROM fields WHERE sheet_id = ?", (sid,)).fetchall()
    )
    assert regs["enclosure"] == "TEFC" and regs["voltage_v"] is None
    done = [e for e in read_events(runner.events_path(settings.runs_dir, RUN)) if e["type"] == "sheet_done"]
    assert done[0]["row"]["n_flags_queued"] == 4  # Ember's contradiction + 3 register mismatches


async def test_register_compare_keeps_resolved_flags_and_the_motor_flag(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    from backlog import register

    store, prep = _setup(settings, tmp_path, 1)
    _register(store, "C000", enclosure="TEFC", frame="213T")
    await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)
    frame_flag = next(f for f in store.queue(RUN) if f["field"] == "frame")
    store.resolve_flag(frame_flag["id"], "other")
    store.conn.execute(
        "INSERT INTO flags (sheet_id, field, type, cause, detail, chosen_value, chosen_page, other_value,"
        " other_page, source, status) SELECT id, 'motor_type', 'judgement', 'other', 'd', 'DC', 1, 'AC', 0,"
        " 'code', 'info' FROM sheets"
    )
    store.conn.commit()
    _register(store, "C000", phase="1")  # a new register row arrives (e.g. the sealed keys after the lock)
    assert register.compare_run(store, RUN) == (1, 2)  # enclosure again + phase; frame stays resolved
    rows = store.conn.execute(
        "SELECT field, status FROM flags WHERE source = 'code' ORDER BY field"
    ).fetchall()
    assert [tuple(r) for r in rows] == [
        ("enclosure", "open"),
        ("frame", "other"),
        ("motor_type", "info"),
        ("phase", "open"),
    ]
    assert register.compare_run(store, RUN) == (1, 2)  # idempotent: no duplicates
    assert store.conn.execute("SELECT COUNT(*) FROM flags WHERE source = 'code'").fetchone()[0] == 4


async def test_a_revisions_compare_touches_only_its_own_register(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    """Phase 4 U4 (review): `compare_run(.., source="run:old")` makes and replaces only that register's flags;
    a flag resolved against another register doesn't hide it; a plain compare never reads `run:` rows."""
    from backlog import register
    from backlog.queue_view import queue

    store, prep = _setup(settings, tmp_path, 1)
    _register(store, "C000", enclosure="TEFC", frame="213T")  # good_final: XPFC, frame blank
    await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)
    frame = next(f for f in store.queue(RUN) if f["field"] == "frame" and f["type"] == "register_mismatch")
    store.resolve_flag(frame["id"], "other")  # settled against the test register
    old = [
        {"catalog": "C000", "field": f, "value": v, "source": "run:old"}
        for f, v in (("frame", "215T"), ("enclosure", "XPFC"))
    ]
    store.add_register_rows(old, sealed_lock=Path("never.lock"))  # type: ignore[arg-type]
    theirs = (
        "SELECT id, status, register_value FROM flags JOIN fields USING (sheet_id, field)"
        " WHERE instr(detail, 'test register') > 0 ORDER BY id"
    )
    before = [tuple(r) for r in store.conn.execute(theirs)]
    assert register.compare_run(store, RUN, "run:old") == (1, 1)  # frame changed; enclosure the same
    assert register.compare_run(store, RUN, "run:old") == (1, 1)  # idempotent
    assert [tuple(r) for r in store.conn.execute(theirs)] == before  # the other register's flags unchanged
    items = [i for g in queue(store.conn, RUN).groups for c in g.causes for i in c.items if i.revision]
    # the reviewer's "other" made the sheet's frame 213T; the old run said 215T
    assert [(i.field, i.chosen_value, i.other_value) for i in items] == [("frame", "213T", "215T")]
    assert items[0].revision is not None and items[0].revision.run_id == "old"
    assert register.compare_run(store, RUN) == (1, 1)  # plain: the test register's enclosure only
    kept = [i for g in queue(store.conn, RUN).groups for c in g.causes for i in c.items if i.revision]
    assert [i.field for i in kept] == ["frame"]  # the revision flag survives a plain compare


async def test_each_sheet_records_the_commit_that_called_ember(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    store, prep = _setup(settings, tmp_path, 3)
    first = runner.Runner(store, RUN, concurrency=1, commit="aaa1111")
    first.bus.subscribe(lambda e: first.pause("test") if e["type"] == "sheet_done" else None)
    await first.run(prep.sheets)
    store.record_commits(RUN)
    await runner.run(RUN, prep.sheets, concurrency=1, store=store, commit="bbb2222")
    commits = dict(store.conn.execute("SELECT catalog_file, ember_commit FROM sheets").fetchall())
    assert commits["C000"] == "aaa1111" and {commits["C001"], commits["C002"]} == {"bbb2222"}
    assert json.loads(store.run(RUN)["commits"])["ember"] == {"aaa1111": 1, "bbb2222": 2}  # type: ignore[index]


async def test_rederive_uses_this_commits_code_and_keeps_reviewed_fields(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    """Bhargavi, Nov 28: after a resume at a new commit every done sheet is re-derived ($0, no Ember call)."""
    store, prep = _setup(settings, tmp_path, 2)
    await runner.Runner(store, RUN, concurrency=1, commit="aaa1111").run(prep.sheets)
    calls = store.api_calls_count()
    flag = next(f for f in store.queue(RUN) if f["field"] == "enclosure" and f["catalog_file"] == "C000")
    store.resolve_flag(flag["id"], "other")  # C000 enclosure reviewed → TEFC
    store.conn.execute("UPDATE fields SET value_norm = 'stale' WHERE field = 'frame'")  # old code's output
    store.conn.commit()
    n = runner.rederive(store, RUN, prep.sheets, commit="bbb2222")
    assert n == 2 and store.api_calls_count() == calls  # code only
    rows = store.conn.execute(
        "SELECT s.catalog_file, f.field, f.value_raw, f.value_norm FROM fields f"
        " JOIN sheets s ON s.id = f.sheet_id WHERE f.field IN ('enclosure', 'frame') ORDER BY 1, 2"
    ).fetchall()
    assert [tuple(r) for r in rows] == [
        ("C000", "enclosure", "TEFC", "TEFC"),  # reviewed: kept
        ("C000", "frame", "", ""),  # re-derived ('stale' gone)
        ("C001", "enclosure", "XPFC", "TEFC"),
        ("C001", "frame", "", ""),
    ]
    record = json.loads(store.run(RUN)["commits"])  # type: ignore[index]
    assert record["rederived"]["commit"] == "bbb2222" and record["ember"] == {"aaa1111": 2}
    ember_flags = store.conn.execute("SELECT COUNT(*) FROM flags WHERE source = 'ember'").fetchone()[0]
    assert ember_flags == 2  # Ember's own flags are never touched
    xp = dict(store.conn.execute("SELECT catalog_file, explosion_proof FROM sheets").fetchall())
    assert xp == {"C000": 0, "C001": 1}  # review U-rederive: C000's reviewed TEFC keeps explosion_proof off


def test_a_store_from_an_older_schema_is_refused(tmp_path: Path) -> None:
    import sqlite3

    from backlog.errors import ConfigError

    path = tmp_path / "old.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE sheets (id INTEGER PRIMARY KEY, run_id TEXT)")
    with pytest.raises(ConfigError, match="older version"):
        Store.open(path)


async def test_a_filtered_flag_is_stored_as_visible_info(
    settings: config.Settings, api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bhargavi, Nov 29: a downgraded Ember flag stays on the sheet as info, with its filter cause."""
    from tests.unit.test_schema import good_final

    def with_format_flag(code: str) -> dict[str, Any]:
        final = good_final()
        final["fields"]["catalog_number"] = {"value": code, "page": 1}
        final["flags"].append(
            {
                "type": "contradiction",
                "cause": "nameplate_vs_spec",
                "field": "frequency_hz",
                "detail": "60 Hz vs 60.00",
                "chosen_value": "60 Hz",
                "chosen_page": 2,
                "other_value": "60.00",
                "other_page": 5,
            }
        )
        return final_response(json.dumps(final))

    monkeypatch.setattr(sys.modules[__name__], "_final_for", with_format_flag)
    store, prep = _setup(settings, tmp_path, 1)
    await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)
    rows = store.conn.execute(
        "SELECT field, cause, status, detail FROM flags WHERE source = 'ember' ORDER BY field"
    )
    got = {r[0]: (r[1], r[2], r[3][:41]) for r in rows}
    assert got["enclosure"][:2] == ("perf_header_enclosure", "open")  # the expected kind stays queued
    assert got["frequency_hz"] == ("formatting", "info", "[filter formatting; Ember: contradiction/")
    stored = json.loads(store.sheets(RUN)[0]["final_json"])  # Ember's answer itself is unchanged
    assert [f["cause"] for f in stored["flags"]] == ["perf_header_enclosure", "nameplate_vs_spec"]


async def test_rederive_refilters_ember_flags_in_place(
    settings: config.Settings, api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review (flag-filter unit): re-derive updates stored Ember flags in place: same ids, none dropped, even
    on a field someone already reviewed; a resolved Ember flag is left exactly as reviewed."""
    from tests.unit.test_schema import good_final

    def with_format_flag(code: str) -> dict[str, Any]:
        final = good_final()
        final["fields"]["catalog_number"] = {"value": code, "page": 1}
        final["flags"].append(
            {
                "type": "contradiction",
                "cause": "nameplate_vs_spec",
                "field": "frequency_hz",
                "detail": "60 Hz vs 60.00",
                "chosen_value": "60 Hz",
                "chosen_page": 2,
                "other_value": "60.00",
                "other_page": 5,
            }
        )
        final["flags"].append(
            {
                "type": "contradiction",
                "cause": "nameplate_vs_spec",
                "field": "frame",
                "detail": "frame",
                "chosen_value": "213T",
                "chosen_page": 2,
                "other_value": "215T",
                "other_page": 3,
            }
        )
        return final_response(json.dumps(final))

    monkeypatch.setattr(sys.modules[__name__], "_final_for", with_format_flag)
    store, prep = _setup(settings, tmp_path, 1)
    await runner.Runner(store, RUN, concurrency=1).run(prep.sheets)
    # the store as R2 left it (before the filters): Ember's flag as returned, open
    store.conn.execute(
        "UPDATE flags SET cause = 'nameplate_vs_spec', status = 'open', detail = '60 Hz vs 60.00'"
        " WHERE source = 'ember' AND field = 'frequency_hz'"
    )
    # frequency_hz already reviewed through another flag
    store.conn.execute(
        "INSERT INTO flags (sheet_id, field, type, cause, detail, chosen_value, chosen_page, other_value,"
        " other_page, source, status) SELECT id, 'frequency_hz', 'register_mismatch', 'other', 'd', '60', 2,"
        " '50', 0, 'code', 'accepted' FROM sheets"
    )
    store.conn.commit()
    enclosure = next(f for f in store.queue(RUN) if f["field"] == "enclosure" and f["source"] == "ember")
    store.resolve_flag(enclosure["id"], "accept")
    # a flag a filter no longer applies to goes back to the queue (stored as an earlier filter left it)
    store.conn.execute(
        "UPDATE flags SET cause = 'formatting', status = 'info',"
        " detail = '[filter formatting; Ember: contradiction/nameplate_vs_spec] frame'"
        " WHERE source = 'ember' AND field = 'frame'"
    )
    store.conn.commit()
    before = {
        r[0]: tuple(r)
        for r in store.conn.execute("SELECT id, status, cause FROM flags WHERE source = 'ember'")
    }

    runner.rederive(store, RUN, prep.sheets, commit="bbb2222")
    rerun = runner.rederive(store, RUN, prep.sheets, commit="bbb2222")  # idempotent
    assert rerun == 1
    after = {
        r[0]: tuple(r)
        for r in store.conn.execute(
            "SELECT id, status, cause, detail, field FROM flags WHERE source = 'ember'"
        )
    }
    assert set(after) == set(before)  # no flag dropped, no new ids
    frame = next(v for v in after.values() if v[4] == "frame")
    assert frame[1:4] == ("open", "nameplate_vs_spec", "frame")  # back in the queue, Ember's own text
    freq = next(v for v in after.values() if v[4] == "frequency_hz")
    assert freq[1:3] == ("info", "formatting")
    assert (
        freq[3] == "[filter formatting; Ember: contradiction/nameplate_vs_spec] 60 Hz vs 60.00"
    )  # one prefix
    assert after[enclosure["id"]][1:3] == before[enclosure["id"]][1:3]  # resolved: as reviewed


def test_filter_step_blanks_a_dc_motors_zero_poles() -> None:
    """Bhargavi, Nov 29 (filter 1): a DC motor's poles printed "0"/"00" are blanked in the field rows."""
    from backlog.models import SheetRef, SheetResult, Usage
    from tests.unit.test_schema import good_final

    final = good_final()
    final["fields"]["number_of_poles"] = {"value": "00", "page": 2}
    usage = Usage(input_tokens=0, cached_tokens=0, output_tokens=0, reasoning_tokens=0)
    result = SheetResult("done", final, None, [], usage, 0.0, 0.0, 1)

    def item(motor_type: str) -> runner.Finished:
        rows = [{"field": "number_of_poles", "value_raw": "00", "value_norm": "0"}]
        return runner.Finished(1, SheetRef("C", Path("C.pdf"), "unknown"), result, fields=rows,  # type: ignore[arg-type]
                               sheet_extra={"motor_type": motor_type})  # fmt: skip

    dc = runner.filter_step(item("DC"))
    assert dc.fields is not None and (dc.fields[0]["value_raw"], dc.fields[0]["value_norm"]) == ("", "")
    ac = runner.filter_step(item("AC"))
    assert ac.fields is not None and ac.fields[0]["value_raw"] == "00"  # an AC motor keeps a printed 0
    assert final["fields"]["number_of_poles"]["value"] == "00"  # Ember's answer unchanged


async def test_call_stats_become_notice_events_in_events_jsonl(
    settings: config.Settings, api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Phase 3 U3 (plan D12): ember's per-call stats reach the runner's notices and events.jsonl."""
    from backlog import events

    monkeypatch.setattr(events, "SLOW_P95_S", -1.0)  # every call counts as slow
    monkeypatch.setattr(events, "SLOW_MIN_CALLS", 1)
    store, prep = _setup(settings, tmp_path, 3)
    r = runner.Runner(store, RUN, concurrency=1, bus=_bus(settings))
    await r.run(prep.sheets)
    assert len(r.notices._latencies) == 6  # 3 sheets x 2 turns, one stats report per call
    logged = events.read_events(runner.events_path(settings.runs_dir, RUN))
    notices = [e for e in logged if e["type"] == "notice"]
    assert [n["kind"] for n in notices] == ["slow"]  # once, until it recovers
