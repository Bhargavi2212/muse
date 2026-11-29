"""Read API (Phase 3 U2): every route's shape, 404s, queue items/filters/patterns, paging, exports."""

import csv
import io
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backlog import config
from backlog.api.app import create_app
from backlog.store import Store
from backlog.store_schema import _insert

RUN = "full-abc1234"
FIELDS = [
    "rated_power_hp",
    "voltage_v",
    "full_load_current_a",
    "rated_speed_rpm",
    "efficiency_full_load_pct",
    "enclosure",
    "frame",
]
CHECKS = [
    {"check": "power_balance", "result": "FAIL", "detail": "3 HP = 2237 W out vs ... (ratio 1.12)"},
    {"check": "efficiency_range", "result": "PASS", "detail": "78.6% (expected 50-99%)"},
]


def _sheet(
    store: Store, catalog: str, *, vendor: str = "Baldor", finished: str = "2026-11-29T10:00:00"
) -> int:
    sid = store.upsert_sheet(
        RUN,
        sha256=catalog.ljust(64, "0"),
        path=Path(f"{catalog}.pdf"),
        catalog_file=catalog,
        vendor=vendor,
        pages=11,
    )
    store.conn.execute(
        "UPDATE sheets SET status = 'done', finished_at = ?, cost_usd = 0.001, seconds = 4.0,"
        " n_tool_calls = 1,"
        " motor_type = 'AC', catalog_extracted = ?, description = ? WHERE id = ?",
        (finished, catalog, f"3HP {catalog}", sid),
    )
    for name in FIELDS:
        value = {"enclosure": "XPFC", "rated_power_hp": "3"}.get(name, "1")
        _insert(
            store.conn,
            "fields",
            {
                "sheet_id": sid,
                "field": name,
                "value_raw": value,
                "value_norm": value,
                "unit": "",
                "page": 2,
                "state": "accepted",
                "from_image": 0,
                "judgement": 0,
            },
        )
    return sid


def _flag(store: Store, sid: int, field: str, type_: str, cause: str, **kw: Any) -> int:
    row = {
        "sheet_id": sid,
        "field": field,
        "type": type_,
        "cause": cause,
        "detail": kw.pop("detail", "d"),
        "chosen_value": "XPFC",
        "chosen_page": 2,
        "other_value": "TEFC",
        "other_page": 6,
        "source": "ember",
        "status": "open",
        **kw,
    }
    return _insert(store.conn, "flags", row)


@pytest.fixture
def api(settings: config.Settings) -> tuple[TestClient, Store, dict[str, int]]:
    store = Store.open(settings.store_path)
    store.create_run(RUN, corpus="baldor", prompt_version="agent-v4.1", effort="minimal", commit="abc1234")
    ids = {
        c: _sheet(store, c, finished=f"2026-11-29T10:0{i}:00") for i, c in enumerate(["CCPX1", "CD1", "W1"])
    }
    ids["W1-vendor"] = ids["W1"]
    store.conn.execute("UPDATE sheets SET vendor = 'WEG' WHERE id = ?", (ids["W1"],))
    # CCPX-like: two Ember contradictions with the same values (p6, p8) + the register mismatch
    _flag(store, ids["CCPX1"], "enclosure", "contradiction", "perf_header_enclosure", detail="p6 says TEFC")
    _flag(
        store,
        ids["CCPX1"],
        "enclosure",
        "contradiction",
        "perf_header_enclosure",
        detail="p8 says TEFC",
        other_page=8,
    )
    _flag(
        store,
        ids["CCPX1"],
        "enclosure",
        "register_mismatch",
        "other",
        source="code",
        chosen_page=5,
        other_page=0,
    )
    _flag(store, ids["CCPX1"], "rated_speed_rpm", "judgement", "sync_speed", status="info")
    _flag(store, ids["W1"], "enclosure", "contradiction", "perf_header_enclosure")
    _flag(store, ids["CD1"], "rated_power_hp", "check_fail", "other", chosen_value="3", other_value="")
    _flag(
        store,
        ids["CD1"],
        "frame",
        "contradiction",
        "formatting",
        status="info",
        detail="[filter formatting; Ember: contradiction/other] p2 says 182TC, p6 says 182-TC",
    )  # a filtered flag, as flag_filters.apply stores it
    _insert(
        store.conn,
        "tool_calls",
        {
            "sheet_id": ids["CD1"],
            "turn": 0,
            "tool": "run_physics_check",
            "args": json.dumps({"frame": "X"}),
            "result": json.dumps(json.dumps(CHECKS)),
            "note": "check: 1 not passed [power_balance:FAIL]",
            "ms": 3,
        },
    )
    _insert(
        store.conn,
        "tool_calls",
        {
            "sheet_id": ids["CCPX1"],
            "turn": 0,
            "tool": "get_page_image",
            "args": json.dumps({"page": 2}),
            "result": json.dumps("page 2 attached"),
            "note": "page 2",
            "ms": 1,
        },
    )
    store.conn.commit()
    reg = {"catalog": "CCPX1", "field": "enclosure", "value": "TEFC", "source": "Baldor product database"}
    store.add_register_rows([reg], sealed_lock=settings.data_dir / "none.lock")  # type: ignore[list-item]
    return TestClient(create_app(settings), base_url="http://127.0.0.1"), store, ids


def test_every_read_route_has_its_shape(api: tuple[TestClient, Store, dict[str, int]]) -> None:
    client, _, ids = api
    run = client.get(f"/runs/{RUN}").json()
    assert (run["status"], run["by_status"], run["n_tool_calls"], run["avg_seconds"]) == (
        "running",
        {"done": 3},
        3,
        4.0,
    )
    detail = client.get(f"/sheets/{ids['CCPX1']}").json()
    assert detail["sheet"]["description"] == "3HP CCPX1" and len(detail["fields"]) == len(FIELDS)
    assert detail["flags"][0]["cause_label"] == "Performance-page header disagrees"
    assert detail["tool_calls"][0]["result"] == "page 2 attached"
    assert client.get("/budget").json()["stop_usd"] == 8.0
    assert client.get("/corpora").status_code == 200
    assert client.get(f"/sheets/{ids['CCPX1']}/trace").json() == []  # no trace file in the fixture
    page = client.get(f"/runs/{RUN}/sheets").json()
    assert [r["catalog"] for r in page["rows"]] == ["W1", "CD1", "CCPX1"]  # newest finished first


def test_unknown_things_are_404_and_bad_kinds_422(api: tuple[TestClient, Store, dict[str, int]]) -> None:
    client, _, _ = api
    assert client.get("/runs/nope").status_code == 404
    assert client.get("/runs/nope/sheets").status_code == 404
    assert client.get("/sheets/99999").status_code == 404
    assert client.get("/sheets/99999/trace").status_code == 404
    assert client.get("/queue?run=nope").status_code == 404
    assert client.get("/exports/nope/maximo.csv").status_code == 404
    assert client.get(f"/exports/{RUN}/secrets.env").status_code == 422  # only the TRD §4 files


def test_feed_row_trail_is_tools_then_queued_then_grouped_info(
    api: tuple[TestClient, Store, dict[str, int]],
) -> None:
    client, _, _ids = api
    rows = {r["catalog"]: r for r in client.get(f"/runs/{RUN}/sheets").json()["rows"]}
    ccpx = rows["CCPX1"]
    assert [(c["kind"], c["label"], c["count"]) for c in ccpx["trail"]] == [
        ("tool", "page 2", 1),
        ("queued", "contradiction · enclosure", 1),
        ("queued", "contradiction · enclosure", 1),
        ("queued", "register_mismatch · enclosure", 1),
        ("info", "judgement", 1),
    ]  # plan D7: one chip per queued flag, info grouped by type with a count
    assert ccpx["values"]["encl"] == {"value": "XPFC", "state": "accepted"} and ccpx["n_flags_queued"] == 3
    cd1 = rows["CD1"]  # a flag filter's info flag is grouped as "filtered", not shown as a contradiction
    assert [(c["kind"], c["label"]) for c in cd1["trail"]][-1] == ("info", "filtered")


def test_sheet_detail_flags_carry_their_info_group_and_embers_original(
    api: tuple[TestClient, Store, dict[str, int]],
) -> None:
    client, _, ids = api
    flags = {f["field"]: f for f in client.get(f"/sheets/{ids['CD1']}").json()["flags"]}
    assert flags["frame"]["info_category"] == "filtered"
    assert flags["frame"]["cause_label"] == "Same value, different formatting"
    assert flags["frame"]["ember_original"] == {
        "type": "contradiction",
        "cause": "other",
        "cause_label": "Other",
        "detail": "p2 says 182TC, p6 says 182-TC",
    }
    queued = flags["rated_power_hp"]  # queued: no info group; Ember's flag as returned
    assert queued["info_category"] is None and queued["ember_original"] is None
    ccpx = {f["type"]: f for f in client.get(f"/sheets/{ids['CCPX1']}").json()["flags"]}
    assert ccpx["judgement"]["info_category"] == "judgement" and ccpx["judgement"]["ember_original"] is None


def test_queue_merges_repeated_flags_and_links_the_register(
    api: tuple[TestClient, Store, dict[str, int]],
) -> None:
    client, _, _ids = api
    q = client.get(f"/queue?run={RUN}").json()
    assert q["n_items"] == 4  # 2 CCPX contradictions → 1 item; + register, W1, check_fail
    contra = q["groups"][0]
    assert contra["type"] == "contradiction" and contra["n_items"] == 2
    cause = contra["causes"][0]
    assert (cause["sheets_with_cause"], cause["sheets_in_run"]) == (2, 3)  # the pattern line
    item = next(i for i in cause["items"] if i["catalog"] == "CCPX1")
    assert (item["chosen_pages"], item["other_pages"], len(item["flag_ids"])) == ([2], [6, 8], 2)
    assert item["details"] == ["p6 says TEFC", "p8 says TEFC"]
    assert item["register_note"]["value"] == "TEFC"
    assert item["register_note"]["source"] == "Baldor product database"
    assert [(m["code"], m["family"], m["explosion_proof"]) for m in item["meanings"]] == [
        ("XPFC", "TEFC", True),
        ("TEFC", "TEFC", False),
    ]
    assert [g["type"] for g in q["groups"]] == ["contradiction", "register_mismatch", "check_fail"]


def test_check_fail_items_carry_the_recorded_check(api: tuple[TestClient, Store, dict[str, int]]) -> None:
    client, _, _ = api
    q = client.get(f"/queue?run={RUN}&type=check_fail").json()
    item = q["groups"][0]["causes"][0]["items"][0]
    assert item["checks"] == CHECKS  # GATES Nov 29 (CD1803R): the tool's result beside Ember's text


def test_queue_filters(api: tuple[TestClient, Store, dict[str, int]]) -> None:
    client, _, _ = api

    def n(query: str) -> int:
        return int(client.get(f"/queue?run={RUN}&{query}").json()["n_items"])

    assert n("type=contradiction") == 2
    assert n("field=enclosure") == 3
    assert n("cause=perf_header_enclosure") == 2
    assert n("vendor=WEG") == 1
    assert n("type=contradiction&vendor=WEG&field=frame") == 0
    assert client.get(f"/queue?run={RUN}&cause=bogus").status_code == 422


def test_cursor_paging_is_stable_and_complete(settings: config.Settings) -> None:
    store = Store.open(settings.store_path)
    store.create_run(RUN, corpus="baldor", prompt_version="agent-v4.1", effort="minimal", commit="abc1234")
    for i in range(3433):
        store.conn.execute(
            "INSERT INTO sheets (run_id, sha256, path, catalog_file, status, finished_at)"
            " VALUES (?, ?, ?, ?, 'done', ?)",
            (RUN, f"{i:064d}", f"C{i}.pdf", f"C{i}", f"2026-11-29T10:{i % 60:02d}:00"),  # many equal stamps
        )
    store.conn.commit()
    client = TestClient(create_app(settings), base_url="http://127.0.0.1")
    seen: list[int] = []
    cursor = None
    while True:
        url = f"/runs/{RUN}/sheets?limit=500" + (f"&cursor={cursor}" if cursor else "")
        page = client.get(url).json()
        seen += [r["id"] for r in page["rows"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == len(set(seen)) == 3433


def test_exports_regenerate_after_a_resolve(
    api: tuple[TestClient, Store, dict[str, int]], settings: config.Settings
) -> None:
    client, store, ids = api
    out = settings.data_dir / "exports" / RUN
    first = client.get(f"/exports/{RUN}/queue.csv")
    assert first.status_code == 200 and "XPFC" in first.text
    assert first.headers["content-disposition"] == 'attachment; filename="queue.csv"'
    written = (out / "queue.csv").stat().st_mtime_ns
    assert client.get(f"/exports/{RUN}/maximo.xlsx").status_code == 200
    assert (out / "queue.csv").stat().st_mtime_ns == written  # nothing changed: not rewritten
    assert not (out / "trace.jsonl").exists()  # the trace is its own group (only on request)
    flag = next(f for f in store.queue(RUN) if f["field"] == "enclosure" and f["type"] == "register_mismatch")
    store.resolve_flag(flag["id"], "accept")
    again = client.get(f"/exports/{RUN}/queue.csv")
    assert (out / "queue.csv").stat().st_mtime_ns != written and "accepted" in again.text
    # a register-compare (code flags replaced, no audit row) also makes the files stale (review U2)
    _flag(store, ids["W1"], "frame", "register_mismatch", "other", source="code", chosen_value="213T",
          other_value="215T")  # fmt: skip
    store.conn.commit()
    assert "215T" in client.get(f"/exports/{RUN}/queue.csv").text
    queued = client.get(f"/exports/{RUN}/maximo.csv?include_queued=true")
    assert queued.status_code == 200 and queued.text.splitlines()[0].endswith(",REVIEW_STATUS")
    assert queued.headers["content-disposition"] == 'attachment; filename="maximo_incl_unverified.csv"'
    assert sorted(p.name for p in (out / "with-queued").iterdir()) == [
        ".store-version",
        "maximo_incl_unverified.csv",
        "maximo_incl_unverified.xlsx",
    ]
    assert "REVIEW_STATUS" not in client.get(f"/exports/{RUN}/maximo.csv").text  # default file unchanged
    # a with-queued folder from an earlier build (old file names, a current stamp) is rewritten, not a 500
    for name in ("maximo_incl_unverified.csv", "maximo_incl_unverified.xlsx"):
        (out / "with-queued" / name).rename(out / "with-queued" / name.replace("_incl_unverified", ""))
    again_q = client.get(f"/exports/{RUN}/maximo.xlsx?include_queued=true")
    assert again_q.status_code == 200 and (out / "with-queued" / "maximo_incl_unverified.xlsx").is_file()
    # include_queued only changes Maximo: other kinds come from the default files
    assert client.get(f"/exports/{RUN}/report.md?include_queued=true").status_code == 200
    assert not (out / "with-queued" / "report.md").exists()
    assert client.get(f"/exports/{RUN}/trace.jsonl").status_code == 200 and (out / ".trace-version").is_file()


def test_maximo_preview_is_the_files_rows_for_that_motor(
    api: tuple[TestClient, Store, dict[str, int]], settings: config.Settings
) -> None:
    client, _, _ids = api
    got = client.get(f"/runs/{RUN}/maximo-preview", params={"catalog": "CCPX1", "limit": 3})
    assert got.status_code == 200, got.text
    rows = got.json()
    text = (settings.data_dir / "exports" / RUN / "maximo.csv").read_text(encoding="utf-8-sig")
    lines = [r for r in csv.reader(io.StringIO(text)) if r[0] == "CCPX1"]
    assert rows and len(rows) == min(3, len(lines))
    assert [[r[c] for c in ("ASSETNUM", "CLASSSTRUCTUREID", "ASSETATTRID")] for r in rows] == [
        ln[:3] for ln in lines[:3]
    ]
    assert client.get(f"/runs/{RUN}/maximo-preview", params={"catalog": "NOPE"}).json() == []
    assert client.get("/runs/nope/maximo-preview", params={"catalog": "CCPX1"}).status_code == 404


def test_parallel_requests_each_get_their_own_answer(api: tuple[TestClient, Store, dict[str, int]]) -> None:
    """Review U2: the dependency and the handler run on different worker threads (SQLite thread check)."""
    import asyncio

    import httpx

    client, _, ids = api

    async def burst() -> list[int]:
        transport = httpx.ASGITransport(app=client.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as ac:
            urls = [f"/sheets/{ids['CCPX1']}", f"/runs/{RUN}", f"/queue?run={RUN}", "/budget"] * 15
            return [r.status_code for r in await asyncio.gather(*(ac.get(u) for u in urls))]

    assert set(asyncio.run(burst())) == {200}


def test_cursor_errors_filters_and_unfinished_sheets(api: tuple[TestClient, Store, dict[str, int]]) -> None:
    client, store, ids = api
    assert client.get(f"/runs/{RUN}/sheets?cursor=nopipe").status_code == 422
    assert client.get(f"/runs/{RUN}/sheets?cursor=abc|1").status_code == 422
    store.conn.execute("UPDATE sheets SET status = 'error', finished_at = NULL WHERE id = ?", (ids["W1"],))
    store.conn.commit()
    page = client.get(f"/runs/{RUN}/sheets?limit=1").json()
    rest = client.get(f"/runs/{RUN}/sheets?limit=5&cursor={page['next_cursor']}").json()
    order = [r["catalog"] for r in page["rows"] + rest["rows"]]
    assert order == ["CD1", "CCPX1", "W1"]  # never-finished sheets last, nothing lost
    errors = client.get(f"/runs/{RUN}/sheets?status=error").json()["rows"]
    assert [r["catalog"] for r in errors] == ["W1"]  # the Errors filter


def test_other_hosts_and_missing_store_are_refused(settings: config.Settings) -> None:
    client = TestClient(create_app(settings), base_url="http://127.0.0.1")
    assert client.get("/runs/x").status_code == 404  # no store file yet
    rebinding = TestClient(create_app(settings), base_url="http://attacker.example")
    assert rebinding.get("/budget").status_code == 400  # Host header check (DNS rebinding)


def test_register_note_names_the_source_holding_that_value(
    api: tuple[TestClient, Store, dict[str, int]], settings: config.Settings
) -> None:
    client, store, _ = api
    other = {"catalog": "CCPX1", "field": "enclosure", "value": "XPFC", "source": "Plant CSV"}
    store.add_register_rows([other], sealed_lock=settings.data_dir / "none.lock")  # type: ignore[list-item]
    q = client.get(f"/queue?run={RUN}&type=contradiction&field=enclosure").json()
    item = next(i for c in q["groups"][0]["causes"] for i in c["items"] if i["catalog"] == "CCPX1")
    assert item["register_note"]["source"] == "Baldor product database"  # the source that says TEFC


def test_serve_binds_to_localhost_only(monkeypatch: pytest.MonkeyPatch, settings: config.Settings) -> None:
    from typer.testing import CliRunner

    from backlog.api.serve import SafeServer
    from backlog.cli import app

    seen: dict[str, Any] = {}
    monkeypatch.setattr(
        SafeServer, "run", lambda self: seen.update(host=self.config.host, port=self.config.port)
    )
    config.use_settings(settings)
    assert CliRunner().invoke(app, ["serve", "--port", "8123"]).exit_code == 0
    assert seen == {"host": "127.0.0.1", "port": 8123}
