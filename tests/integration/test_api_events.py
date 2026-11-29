"""Live events over SSE (Phase 3 U3): tail events.jsonl, FeedRow enrichment, resume by id, heartbeat, end."""

import asyncio
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backlog import config, runner
from backlog.api.app import create_app
from backlog.api.sse import stream_events
from backlog.store import Store
from tests.integration.test_api_read import RUN, _flag, _sheet


@pytest.fixture
def run(settings: config.Settings) -> tuple[Store, Path, int]:
    store = Store.open(settings.store_path)
    store.create_run(RUN, corpus="baldor", prompt_version="agent-v4.1", effort="minimal", commit="abc1234")
    sid = _sheet(store, "CCPX1")
    _flag(store, sid, "enclosure", "contradiction", "perf_header_enclosure")
    _flag(store, sid, "rated_speed_rpm", "judgement", "sync_speed", status="info")
    store.conn.execute(
        "INSERT INTO tool_calls (sheet_id, turn, tool, args, result, note, ms)"
        " VALUES (?, 0, 'get_page_image',"
        " '{}', '\"ok\"', 'page 2', 1)",
        (sid,),
    )
    store.conn.commit()
    path = runner.events_path(settings.runs_dir, RUN)
    path.parent.mkdir(parents=True)
    return store, path, sid


def _write(path: Path, *events: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        for e in events:
            fh.write(json.dumps(e) + "\n")


def _parse(messages: list[str]) -> list[tuple[int, dict[str, Any]]]:
    out = []
    for m in messages:
        if m.startswith("id:"):
            lines = dict(line.split(": ", 1) for line in m.strip().split("\n"))
            out.append((int(lines["id"]), json.loads(lines["data"])))
    return out


def _done(sid: int, t: float) -> dict[str, Any]:
    return {"t": t, "type": "sheet_done", "row": {"id": sid, "catalog": "CCPX1", "status": "done"}}


async def _collect(
    path: Path, store_path: Path, *, after: int = 0, until: int | None = None, **kw: Any
) -> list[str]:
    out: list[str] = []

    async def never() -> bool:
        return False

    async for message in stream_events(
        path, store_path, after=after, is_disconnected=never, poll_s=0.01, **kw
    ):
        out.append(message)
        if until is not None and len(_parse(out)) >= until:
            break
    return out


async def test_events_written_while_reading_arrive_in_order(
    run: tuple[Store, Path, int], settings: config.Settings
) -> None:
    _, path, sid = run
    _write(path, {"t": 0.1, "type": "status", "status": "running"})

    async def writer() -> None:
        for i in range(20):
            await asyncio.sleep(0.005)
            _write(path, {"t": 1 + i, "type": "tool_call", "sheet_id": sid, "catalog": "CCPX1", "turn": 0,
                          "tool": "get_page_image", "note": f"page {i}"})  # fmt: skip
        with path.open("a", encoding="utf-8") as fh:  # a half-written line waits for its end
            fh.write('{"t": 30, "type": "status", ')
            fh.flush()
            await asyncio.sleep(0.03)
            fh.write('"status": "done"}\n')

    task = asyncio.create_task(writer())
    got = _parse(await asyncio.wait_for(_collect(path, settings.store_path), timeout=10))
    await task
    assert [i for i, _ in got] == list(range(1, 23))
    assert [e.get("note") for _, e in got[1:21]] == [f"page {i}" for i in range(20)]
    assert got[-1][1] == {"t": 30, "type": "status", "status": "done"}  # the stream ends on a final status


async def test_reconnect_from_an_id_loses_and_repeats_nothing(
    run: tuple[Store, Path, int], settings: config.Settings
) -> None:
    _, path, sid = run
    # a sheet_done and its cost event share one t: resuming by t would lose or repeat one of them
    _write(path, {"t": 0.1, "type": "status", "status": "running"}, _done(sid, 2.0),
           {"t": 2.0, "type": "cost", "spent": 0.001, "per_sheet": 0.001, "cached_pct": 0.5},
           {"t": 3.0, "type": "status", "status": "done"})  # fmt: skip
    first = _parse(await _collect(path, settings.store_path, until=2))
    rest = _parse(await _collect(path, settings.store_path, after=first[-1][0]))
    assert [i for i, _ in first + rest] == [1, 2, 3, 4]


async def test_sheet_done_carries_the_feed_row_twice_for_a_retried_sheet(
    run: tuple[Store, Path, int], settings: config.Settings
) -> None:
    _, path, sid = run
    _write(path, _done(sid, 1.0), _done(sid, 5.0), {"t": 6.0, "type": "status", "status": "done"})
    got = _parse(await _collect(path, settings.store_path))
    rows = [e["row"] for _, e in got if e["type"] == "sheet_done"]
    assert len(rows) == 2 and rows[0] == rows[1]  # the screen replaces the row by id (plan D14)
    assert [(c["kind"], c["label"]) for c in rows[0]["trail"]] == [
        ("tool", "page 2"),
        ("queued", "contradiction · enclosure"),
        ("info", "judgement"),
    ]  # the stored trail, plan D7
    assert rows[0]["values"]["encl"] == {"value": "XPFC", "state": "accepted"}


async def test_a_quiet_stream_sends_heartbeats(
    run: tuple[Store, Path, int], settings: config.Settings
) -> None:
    _, path, _ = run
    ticks = iter([0.0, 0.0, 16.0, 16.0, 40.0, 40.0, 40.0])
    out = []

    async def never() -> bool:
        return False

    stream = stream_events(path, settings.store_path, is_disconnected=never, poll_s=0.0,
                           clock=lambda: next(ticks, 99.0))  # fmt: skip
    async for message in stream:
        out.append(message)
        if len(out) == 3:
            break
    assert out == ["retry: 2000\n\n", ": heartbeat\n\n", ": heartbeat\n\n"]  # retry: the reconnect delay


async def test_a_disconnected_client_ends_the_stream(
    run: tuple[Store, Path, int], settings: config.Settings
) -> None:
    _, path, _ = run
    _write(path, {"t": 0.1, "type": "status", "status": "running"})

    async def gone() -> bool:
        return True

    out = [m async for m in stream_events(path, settings.store_path, is_disconnected=gone, poll_s=0.0)]
    assert len(_parse(out)) == 1  # what was there, then it stops


def test_http_route_streams_and_honours_last_event_id(
    run: tuple[Store, Path, int], settings: config.Settings
) -> None:
    _, path, sid = run
    _write(path, {"t": 0.1, "type": "status", "status": "running"}, _done(sid, 1.0),
           {"t": 2.0, "type": "status", "status": "paused_budget"})  # fmt: skip
    client = TestClient(create_app(settings), base_url="http://127.0.0.1")
    r = client.get(f"/runs/{RUN}/events")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    assert [i for i, _ in _parse(r.text.split("\n\n"))] == [1, 2, 3]
    assert "event: sheet_done" in r.text
    again = client.get(f"/runs/{RUN}/events", headers={"Last-Event-ID": "2"})
    assert [i for i, _ in _parse(again.text.split("\n\n"))] == [3]
    assert [i for i, _ in _parse(client.get(f"/runs/{RUN}/events?from=1").text.split("\n\n"))] == [2, 3]
    # review U6: a reconnect keeps the first URL's ?from= and adds Last-Event-ID; the header wins
    both = client.get(f"/runs/{RUN}/events?from=0", headers={"Last-Event-ID": "2"})
    assert [i for i, _ in _parse(both.text.split("\n\n"))] == [3]
    assert client.get("/runs/nope/events").status_code == 404
    # review U3: after the last line of a finished run, 204 makes EventSource stop reconnecting
    assert client.get(f"/runs/{RUN}/events", headers={"Last-Event-ID": "3"}).status_code == 204
    assert client.get(f"/runs/{RUN}/events?from=9").status_code == 204


async def test_a_reconnect_after_the_end_closes_at_once(
    run: tuple[Store, Path, int], settings: config.Settings
) -> None:
    """Review U3: EventSource reconnects with the last id after a stream ends; that must not hang open."""
    _, path, sid = run
    _write(path, {"t": 0.1, "type": "status", "status": "running"}, _done(sid, 1.0),
           {"t": 2.0, "type": "status", "status": "done"})  # fmt: skip
    got = await asyncio.wait_for(_collect(path, settings.store_path, after=3), timeout=5)
    assert _parse(got) == []


async def test_a_resumed_run_streams_past_its_first_done(
    run: tuple[Store, Path, int], settings: config.Settings
) -> None:
    """Review U3: `run --resume` appends running ... done to the same file; the stream ends on the last."""
    _, path, sid = run
    first = [
        {"t": 0.1, "type": "status", "status": "running"},
        {"t": 1.0, "type": "status", "status": "done"},
    ]
    _write(path, *first, {"t": 1.5, "type": "status", "status": "running"}, _done(sid, 2.0))

    async def finish() -> None:
        await asyncio.sleep(0.05)
        _write(path, {"t": 3.0, "type": "status", "status": "done"})

    task = asyncio.create_task(finish())
    got = _parse(await asyncio.wait_for(_collect(path, settings.store_path), timeout=5))
    await task
    assert [i for i, _ in got] == [1, 2, 3, 4, 5]


async def test_an_unreadable_line_is_skipped_and_ids_stay_line_numbers(
    run: tuple[Store, Path, int], settings: config.Settings
) -> None:
    _, path, _ = run
    _write(path, {"t": 0.1, "type": "status", "status": "running"})
    with path.open("a", encoding="utf-8") as fh:
        fh.write('{not json\n123\n[]\n{"t": 1, "type": "sheet_done", "row": {}}\n')  # none is an event
    _write(path, {"t": 2.0, "type": "status", "status": "done"})
    got = _parse(await asyncio.wait_for(_collect(path, settings.store_path), timeout=5))
    assert [i for i, _ in got] == [1, 6]


async def test_a_replaced_file_is_read_again_from_the_start(
    run: tuple[Store, Path, int], settings: config.Settings
) -> None:
    _, path, _ = run
    _write(
        path,
        {"t": 0.1, "type": "status", "status": "running"},
        {"t": 0.2, "type": "status", "status": "paused"},
    )

    async def replace() -> None:
        await asyncio.sleep(0.05)
        path.write_text(json.dumps({"t": 0.0, "type": "status", "status": "done"}) + "\n", encoding="utf-8")

    task = asyncio.create_task(replace())
    got = _parse(await asyncio.wait_for(_collect(path, settings.store_path), timeout=5))
    await task
    assert [(i, e["status"]) for i, e in got] == [(1, "running"), (2, "paused"), (1, "done")]
