# ruff: noqa: F811  (the `ws` fixture is imported from test_cli and requested by name)
"""Check a new datasheet (Phase 4 U11): upload refusals before anything is sent, a 1-sheet run through the
mocked Meta API, the register compare, Ember's reason (stubbed), keep mine / take the new value with the
register row and the audit row, and the check in the run's export."""

import csv
import io
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backlog import agent, commands, config, explain_prompt
from backlog.api import routes_check
from backlog.store import Store
from tests.integration.test_api_control import _wait, client  # noqa: F401 (fixture)
from tests.integration.test_cli import ws  # noqa: F401 (the workspace fixture)

RECORDS = "Baldor product database (saved Nov 26)"


def _pdf(ws: config.Settings, code: str) -> bytes:
    return (ws.corpus_dir / f"{code}.pdf").read_bytes()


def _records(ws: config.Settings, rows: list[tuple[str, str, str]]) -> None:
    store = Store.open(ws.store_path)
    for catalog, field, value in rows:
        store.conn.execute(
            "INSERT OR REPLACE INTO register (catalog, field, value, source) VALUES (?, ?, ?, ?)",
            (catalog, field, value, RECORDS),
        )
    store.conn.commit()
    store.close()


def test_upload_refuses_before_anything_is_sent(client: TestClient, ws: config.Settings) -> None:
    calls_before = Store.open(ws.store_path).api_calls_count() if ws.store_path.exists() else 0
    not_pdf = client.post("/sheets/check", files={"file": ("a.pdf", b"hello", "application/pdf")})
    assert not_pdf.status_code == 415
    big = b"%PDF-1.4\n" + b"0" * (routes_check.MAX_BYTES + 1)
    assert client.post("/sheets/check", files={"file": ("b.pdf", big, "application/pdf")}).status_code == 413
    ok = client.post("/sheets/check", files={"file": ("AAA1.pdf", _pdf(ws, "AAA1"), "application/pdf")})
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["file_name"] == "AAA1.pdf" and body["pages"] >= 1 and body["est_usd"] > 0
    assert (ws.data_dir / "uploads" / body["upload_id"] / "AAA1.pdf").is_file()
    after = Store.open(ws.store_path).api_calls_count()
    assert after == calls_before  # an upload sends nothing


def test_check_end_to_end(client: TestClient, ws: config.Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    # your records: one value for this sheet; the fake reading differs from it
    store = Store.open(ws.store_path)
    store.close()
    _records(ws, [("AAA1", "rated_power_hp", "7.5")])

    async def explained(**kwargs: Any) -> dict[str, Any]:
        return {"reason": "register_entry_error", "text": "Page 1 prints 5 HP.", "page": 1, "verified": True,
                "version": explain_prompt.explain_version_tag()}  # fmt: skip

    monkeypatch.setattr(agent, "explain_mismatch", explained)
    up = client.post(
        "/sheets/check", files={"file": ("AAA1.pdf", _pdf(ws, "AAA1"), "application/pdf")}
    ).json()
    assert up["records"] == RECORDS
    started = client.post(f"/sheets/check/{up['upload_id']}/run")
    assert started.status_code == 202, started.text
    run_id = started.json()["run_id"]
    assert run_id.startswith("check-abc1234-")
    _wait(client, run_id)
    assert client.post(f"/sheets/check/{up['upload_id']}/run").json()["message"] == "already checked"

    assert client.post(f"/sheets/check/runs/{run_id}/explain").status_code == 200
    res = client.get(f"/sheets/check/runs/{run_id}").json()
    assert res["status"] == "done" and res["catalog"]
    diffs = res["differences"]
    assert [d["field"] for d in diffs] == ["rated_power_hp"]  # only differences become cards
    assert diffs[0]["other_value"] == "7.5" and diffs[0]["explanation"]["text"] == "Page 1 prints 5 HP."
    assert res["same"] == [] and res["ratings_read"] >= 0

    flag = diffs[0]["flag_ids"][0]
    keep = client.post(f"/sheets/check/runs/{run_id}/decide", json={"flag_id": flag, "choice": "keep"})
    assert keep.status_code == 200 and keep.json()["value"] == "7.5"
    store = Store.open(ws.store_path, readonly=True)
    approved = store.rows("SELECT * FROM register WHERE source LIKE 'approved:%'")
    audit = store.rows("SELECT * FROM audit WHERE flag_id = ?", flag)
    store.close()
    assert approved == [] and len(audit) == 1  # keep mine: the register is unchanged, one audit row
    again = client.post(f"/sheets/check/runs/{run_id}/decide", json={"flag_id": flag, "choice": "keep"})
    assert again.status_code == 409  # already decided
    assert client.get(f"/sheets/check/runs/{run_id}").json()["decided"][0]["choice"] == "keep"


def test_take_the_new_value_writes_one_register_row_and_one_audit_row(
    client: TestClient, ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _records(ws, [("AAA1", "catalog_number", "AAA1-OLD")])
    up = client.post(
        "/sheets/check", files={"file": ("AAA1.pdf", _pdf(ws, "AAA1"), "application/pdf")}
    ).json()
    run_id = client.post(f"/sheets/check/{up['upload_id']}/run").json()["run_id"]
    _wait(client, run_id)
    flag = client.get(f"/sheets/check/runs/{run_id}").json()["differences"][0]["flag_ids"][0]
    took = client.post(f"/sheets/check/runs/{run_id}/decide", json={"flag_id": flag, "choice": "take"})
    assert took.status_code == 200
    store = Store.open(ws.store_path, readonly=True)
    rows = store.rows("SELECT * FROM register WHERE source LIKE 'approved:%'")
    audit = store.rows("SELECT * FROM audit WHERE flag_id = ?", flag)
    store.close()
    assert (
        len(rows) == 1 and rows[0]["field"] == "catalog_number" and rows[0]["value"] == took.json()["value"]
    )
    assert rows[0]["source"].endswith(f"({run_id})") and len(audit) == 1
    queue_csv = client.get(f"/exports/{run_id}/queue.csv")
    assert queue_csv.status_code == 200
    rows = list(csv.DictReader(io.StringIO(queue_csv.text.lstrip("﻿"))))
    mine = [r for r in rows if r["field"] == "catalog_number" and r["type"] == "register_mismatch"]
    assert [(r["status"], r["value_after"]) for r in mine] == [
        ("accepted", took.json()["value"])
    ]  # the choice


def test_a_failed_check_resumes_and_the_budget_stop_refuses(
    client: TestClient, ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    up = client.post(
        "/sheets/check", files={"file": ("AAA1.pdf", _pdf(ws, "AAA1"), "application/pdf")}
    ).json()
    run_id = client.post(f"/sheets/check/{up['upload_id']}/run").json()["run_id"]
    _wait(client, run_id)
    store = Store.open(ws.store_path)
    store.conn.execute("UPDATE runs SET status = 'failed' WHERE id = ?", (run_id,))
    store.conn.commit()
    store.close()
    again = client.post(f"/sheets/check/{up['upload_id']}/run")
    assert again.status_code == 202 and again.json()["message"] == "resumed"  # not "already checked"
    _wait(client, run_id)
    assert client.get(f"/sheets/check/runs/{run_id}").json()["status"] == "done"
    monkeypatch.setattr(config, "BUDGET_STOP_USD", 0.0)
    other = client.post(
        "/sheets/check", files={"file": ("BBB2.pdf", _pdf(ws, "BBB2"), "application/pdf")}
    ).json()
    refused = client.post(f"/sheets/check/{other['upload_id']}/run")
    assert refused.status_code == 409 and "above" in refused.json()["detail"]


def test_records_name_shows_the_baldor_copies_as_one_set() -> None:
    class S:
        def __init__(self, sources: list[str]) -> None:
            self.sources = sources

        def rows(self, sql: str, *params: Any) -> list[dict[str, str]]:
            return [{"source": s} for s in self.sources]

    both = S(["Baldor product database (saved Nov 26)", "sealed", "approved:2026-12-02 (check-x)"])
    assert routes_check.records_name(both) == (  # type: ignore[arg-type]
        "Baldor product database copy (226 motors, saved Nov 26), the values you approved"
    )
    assert routes_check.records_name(S([])) == "none loaded"  # type: ignore[arg-type]


def test_check_runs_only_for_known_uploads(client: TestClient) -> None:
    assert client.post("/sheets/check/0123456789abcdef/run").status_code == 404
    assert client.get("/sheets/check/runs/full-abc1234").status_code == 404  # not a check run


_ = (Path, commands)


def test_an_approved_value_overrides_older_records_so_a_second_check_shows_no_difference(
    client: TestClient, ws: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bhargavi, Dec 1 (a): after "Take the new value", the approved value overrides the older records value
    for that motor and field; checking the same sheet again shows no difference. The old row stays."""
    _records(ws, [("AAA1", "catalog_number", "AAA1-OLD")])
    up = client.post(
        "/sheets/check", files={"file": ("AAA1.pdf", _pdf(ws, "AAA1"), "application/pdf")}
    ).json()
    first = client.post(f"/sheets/check/{up['upload_id']}/run").json()["run_id"]
    _wait(client, first)
    diffs = client.get(f"/sheets/check/runs/{first}").json()["differences"]
    assert [(d["field"], d["chosen_value"], d["other_value"]) for d in diffs] == [
        ("catalog_number", "AAA1", "AAA1-OLD")
    ]
    took = client.post(
        f"/sheets/check/runs/{first}/decide", json={"flag_id": diffs[0]["flag_ids"][0], "choice": "take"}
    )
    assert took.status_code == 200

    monkeypatch.setattr(commands, "require_clean", lambda repo: "def5678")  # a later commit: a new check
    second = client.post(f"/sheets/check/{up['upload_id']}/run").json()["run_id"]
    assert second != first
    _wait(client, second)
    assert client.get(f"/sheets/check/runs/{second}").json()["differences"] == []
    store = Store.open(ws.store_path, readonly=True)
    old = store.rows("SELECT * FROM register WHERE value = 'AAA1-OLD'")
    store.close()
    assert len(old) == 1  # the older records value is kept, only overridden


def test_a_blank_sheet_value_cannot_be_taken(client: TestClient, ws: config.Settings) -> None:
    _records(ws, [("AAA1", "rated_power_hp", "7.5")])
    up = client.post(
        "/sheets/check", files={"file": ("AAA1.pdf", _pdf(ws, "AAA1"), "application/pdf")}
    ).json()
    run_id = client.post(f"/sheets/check/{up['upload_id']}/run").json()["run_id"]
    _wait(client, run_id)
    diff = next(
        d for d in client.get(f"/sheets/check/runs/{run_id}").json()["differences"] if not d["chosen_value"]
    )
    refused = client.post(
        f"/sheets/check/runs/{run_id}/decide", json={"flag_id": diff["flag_ids"][0], "choice": "take"}
    )
    assert refused.status_code == 422


def test_a_card_of_two_warnings_is_decided_once_and_closes_both(
    client: TestClient, ws: config.Settings
) -> None:
    """Two records sources with the same value: one card, two warnings; one decision closes both and is
    listed once (review U11)."""
    _records(ws, [("AAA1", "catalog_number", "AAA1-OLD")])
    store = Store.open(ws.store_path)
    store.conn.execute(
        "INSERT INTO register (catalog, field, value, source) VALUES ('AAA1', 'catalog_number', 'AAA1-OLD',"
        " 'plant list')"
    )
    store.conn.commit()
    store.close()
    up = client.post(
        "/sheets/check", files={"file": ("AAA1.pdf", _pdf(ws, "AAA1"), "application/pdf")}
    ).json()
    run_id = client.post(f"/sheets/check/{up['upload_id']}/run").json()["run_id"]
    _wait(client, run_id)
    cards = client.get(f"/sheets/check/runs/{run_id}").json()["differences"]
    assert len(cards) == 1 and len(cards[0]["flag_ids"]) == 2
    kept = client.post(
        f"/sheets/check/runs/{run_id}/decide", json={"flag_id": cards[0]["flag_ids"][0], "choice": "keep"}
    )
    assert kept.status_code == 200
    res = client.get(f"/sheets/check/runs/{run_id}").json()
    assert res["differences"] == [] and len(res["decided"]) == 1
