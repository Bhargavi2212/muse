# ruff: noqa: F811  (the `ws` fixture is imported from test_cli and requested by name)
"""Replay export (Phase 3 U11, TRD §6): the files match the API's models, events are enriched, the demo sheets
get renders + boxes + public traces, other sheets get source lines, refusals."""

import json
import os
import shutil
from pathlib import Path

import pytest
from PIL import Image

from backlog import config, queries, replay
from backlog.errors import ConfigError
from backlog.models import QueueOut, RunOut, SheetDetail
from backlog.store import Store
from tests.integration.test_cli import _cli, ws  # noqa: F401 (the workspace fixture)

RUN = "full-abc1234"
DEMO_URL = "https://www.baldor.com/api/products/AAA1/infopacket"


@pytest.fixture
def recorded(ws: config.Settings) -> config.Settings:
    """A finished (mocked) run with a vendor URL on AAA1 and a queued value on BBB2's page 1."""
    assert _cli("run", "--corpus", "baldor", "--yes").exit_code == 0
    store = Store.open(ws.store_path)
    store.conn.execute("UPDATE sheets SET source_url = ? WHERE catalog_file = 'AAA1'", (DEMO_URL,))
    store.conn.execute(
        "UPDATE fields SET value_raw = '213T', value_norm = '213T', state = 'accepted', page = 1"
        " WHERE field = 'frame' AND sheet_id = (SELECT id FROM sheets WHERE catalog_file = 'AAA1')"
    )
    bbb2 = store.conn.execute("SELECT id FROM sheets WHERE catalog_file = 'BBB2'").fetchone()[0]
    store.conn.execute(
        "INSERT INTO flags (sheet_id, field, type, cause, detail, chosen_value, chosen_page, other_value,"
        " other_page, source, status) VALUES (?, 'rated_speed_rpm', 'contradiction', 'other', 'd', '1750', 1,"
        " '1800', 1, 'ember', 'open')",
        (bbb2,),
    )
    store.conn.commit()
    store.close()
    return ws


def _dev_run_with_urls(ws: config.Settings) -> None:
    """The dev run's sheets get vendor URLs, as a values-only run needs (02 §5)."""
    store = Store.open(ws.store_path)
    store.conn.execute(
        "UPDATE sheets SET source_url = 'https://example.invalid/' || catalog_file || '.pdf'"
        " WHERE run_id = 'dev-abc1234'"
    )
    store.conn.commit()
    store.close()


def _motor(ws: config.Settings) -> str:
    """The preview motor: AAA1, given an accepted frame by the fixture (a Maximo row)."""
    return "AAA1"


def _export(ws: config.Settings, demo: list[str], out: Path) -> dict[str, int]:
    motor = _motor(ws)
    store = Store.open(ws.store_path, readonly=True)
    try:
        return replay.export_replay(ws, store, RUN, out, demo, preview_motor=motor)
    finally:
        store.close()


def test_replay_files_match_the_api_models(recorded: config.Settings, tmp_path: Path) -> None:
    root = tmp_path / "replay"
    counts = _export(recorded, ["AAA1"], root)
    out = root / "runs" / RUN
    run = json.loads((out / "run.json").read_text("utf-8"))
    RunOut.model_validate({k: v for k, v in run.items() if k != "replay"})
    store = Store.open(recorded.store_path, readonly=True)
    ids = {r["catalog_file"]: r["id"] for r in store.sheets(RUN)}
    store.close()
    aaa1 = ids["AAA1"]
    assert run["replay"]["pages"] == {str(aaa1): [1]} and run["replay"]["budget"]["stop_usd"] == 8.0
    assert run["replay"]["recorded_at"] and run["replay"]["duration_s"] >= 0
    for sid in ids.values():
        SheetDetail.model_validate_json((out / "sheets" / f"{sid}.json").read_text("utf-8"))
    assert counts["sheets"] == len(ids) == 5
    QueueOut.model_validate_json((out / "queue.json").read_text("utf-8"))

    events = [json.loads(ln) for ln in (out / "events.jsonl").read_text("utf-8").splitlines()]
    done = [e for e in events if e["type"] == "sheet_done"]
    store = Store.open(recorded.store_path, readonly=True)
    feed = {r.id: r.model_dump(mode="json") for r in queries.feed_rows(store.conn, list(ids.values()))}
    store.close()
    assert len(done) == 5 and all(e["row"] == feed[e["row"]["id"]] for e in done)  # as the SSE stream sends
    assert events[-1] == {"type": "status", "t": events[-1]["t"], "status": "done"}

    png = out / "pages" / str(aaa1) / "1.png"
    assert Image.open(png).size[0] == 1600
    boxes = json.loads((out / "boxes" / str(aaa1) / "1.json").read_text("utf-8"))
    assert boxes and all(isinstance(v, list) for v in boxes.values())
    assert (out / "pages.txt").read_text("utf-8") == f"{aaa1} AAA1 {DEMO_URL}\n"

    trace = (out / "traces" / f"{aaa1}.jsonl").read_text("utf-8")
    assert trace.strip() and "redacted_packet" in trace and "5 HP 1750 RPM" not in trace  # packet hashed
    assert not (out / "traces" / f"{ids['BBB2']}.jsonl").exists()  # demo sheets only
    assert run["replay"]["traces"] == [aaa1]

    lines = json.loads((out / "lines" / f"{ids['BBB2']}.json").read_text("utf-8"))
    assert lines["rated_speed_rpm"] == [{"page": 1, "value": "1750", "line": "5 HP 1750 RPM"}]
    assert not (out / "lines" / f"{aaa1}.json").exists()  # rendered: no fallback needed
    assert run["replay"]["lines"] == [ids["BBB2"]]

    # U12: the Start screen's numbers as they were before the run, from the store and the manifests
    start = json.loads((out / "start.json").read_text("utf-8"))
    assert set(start) == {"est_usd", "spent_usd", "n_found", "ac", "dc_or_unclear", "records"}
    assert start["n_found"] == run["n_found"] and start["est_usd"] > 0
    assert start["ac"] + start["dc_or_unclear"] == len(ids)  # the fixture corpus: 3 AC + 2 DC
    assert all(r["sheets"] > 0 and not r["source"].startswith("run:") for r in start["records"])

    if os.environ.get("REPLAY_FIXTURE_OUT"):  # regenerate the e2e fixture: this run + a values-only one
        assert _cli("run", "--corpus", "dev", "--yes").exit_code == 0
        _dev_run_with_urls(recorded)
        store = Store.open(recorded.store_path, readonly=True)
        try:
            replay.export_replay(
                recorded, store, "dev-abc1234", root, [], preview_motor=None, values_only=True
            )
        finally:
            store.close()
        shutil.rmtree(os.environ["REPLAY_FIXTURE_OUT"], ignore_errors=True)
        shutil.copytree(root, os.environ["REPLAY_FIXTURE_OUT"])
    assert sorted(p.name for p in (out / "exports").iterdir()) == sorted(replay.EXPORT_FILES)
    assert "trace.jsonl" not in replay.EXPORT_FILES
    preview = json.loads((out / "maximo_preview.json").read_text("utf-8"))
    assert preview["rows"] and {r["ASSETNUM"] for r in preview["rows"]} == {preview["catalog"]}


def test_refuses_unknown_sheets_and_sheets_without_a_url(recorded: config.Settings, tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="not sheets of"):
        _export(recorded, ["NOPE1"], tmp_path / "r")
    with pytest.raises(ConfigError, match="no source_url"):
        _export(recorded, ["BBB2"], tmp_path / "r")
    assert not (tmp_path / "r").exists()


def test_replay_export_command(recorded: config.Settings) -> None:
    (recorded.repo_root / "replay").mkdir()
    (recorded.repo_root / "replay" / "pages.txt").write_text("# demo\nAAA1  # one\n", "utf-8")
    missing = _cli("replay-export", RUN)  # the default preview motor isn't in this run
    assert missing.exit_code == 2 and "pick another preview motor" in missing.output
    assert not (recorded.repo_root / "web" / "public" / "replay").exists()  # nothing half-written
    assert not (recorded.data_dir / "cache" / "replay-tmp").exists()  # and nothing left behind
    result = _cli("replay-export", RUN, "--out", "out-replay", "--preview-motor", _motor(recorded))
    assert result.exit_code == 0, result.output
    assert "sheets 5" in result.output and "pages 1" in result.output and "MB in" in result.output
    assert (recorded.repo_root / "out-replay" / "runs" / RUN / "run.json").is_file()
    index = json.loads((recorded.repo_root / "out-replay" / "index.json").read_text("utf-8"))
    assert index["default"] == RUN and [r["id"] for r in index["runs"]] == [RUN]


def test_pure_parts() -> None:
    detail = {
        "sheet": {"pages": 4},
        "flags": [{"chosen_page": 2, "other_page": 0, "chosen_value": "XPFC", "other_value": ""}],
        "fields": [{"page": 3, "value_raw": "213T"}, {"page": 9, "value_raw": "x"}],
        "tool_calls": [
            {"tool": "get_page_image", "args": {"page": "4"}},
            {"tool": "get_page_image", "args": {}},
        ],
    }
    assert replay.demo_pages(detail) == [2, 3, 4]
    assert replay.box_texts(detail, 2) == ["XPFC"] and replay.box_texts(detail, 3) == ["213T"]
    assert [replay._page_number(x) for x in (4, "4", "2.0", "2.5", None, "x")] == [4, 4, 2, None, None, None]
    flags = [
        {"field": "frame", "chosen_value": "213T", "chosen_page": 1, "other_value": "215T", "other_page": 2}
    ]
    assert replay.source_lines(["Frame | 213T", "frame 215T here"], flags) == {
        "frame": [
            {"page": 1, "value": "213T", "line": "Frame | 213T"},
            {"page": 2, "value": "215T", "line": "frame 215T here"},
        ]
    }


FIXTURE = Path(__file__).parents[2] / "web" / "e2e" / "fixture" / "replay"


def test_committed_e2e_fixture_matches_the_api_models() -> None:
    """The Playwright fixture (made by test_replay_files_match_the_api_models with REPLAY_FIXTURE_OUT) is
    still readable as the API's models, and holds two runs (U6b: Playwright opens both)."""
    index = json.loads((FIXTURE / "index.json").read_text("utf-8"))
    assert len(index["runs"]) == 2 and index["default"] == index["runs"][1]["id"] == RUN
    for entry in index["runs"]:
        folder = FIXTURE / "runs" / entry["id"]
        run = json.loads((folder / "run.json").read_text("utf-8"))
        RunOut.model_validate({k: v for k, v in run.items() if k != "replay"})
        QueueOut.model_validate_json((folder / "queue.json").read_text("utf-8"))
        sheets = sorted(int(p.stem) for p in (folder / "sheets").glob("*.json"))
        assert sheets == entry["sheet_ids"]
        for path in (folder / "sheets").glob("*.json"):
            SheetDetail.model_validate_json(path.read_text("utf-8"))
        assert "lines" in run["replay"] and "traces" in run["replay"]
    assert json.loads((FIXTURE / "runs" / RUN / "run.json").read_text("utf-8"))["replay"]["pages"]


def test_combined_ratings_find_the_line_of_their_first_part() -> None:
    """Review U11: "4.1 / 2.05" is printed as two cells, never joined; its first part's line is shown."""
    flags = [{"field": "full_load_current_a", "chosen_value": "4.1 / 2.05", "chosen_page": 1,
              "other_value": "9.9", "other_page": 1}]  # fmt: skip
    assert replay.source_lines(["Amps | 4.1 | 2.05"], flags) == {
        "full_load_current_a": [{"page": 1, "value": "4.1 / 2.05", "line": "Amps | 4.1 | 2.05"}]
    }  # 9.9 is not printed: no entry, the screen says so


def test_an_old_replay_is_replaced_whole(recorded: config.Settings, tmp_path: Path) -> None:
    out = tmp_path / "replay"
    (out / "runs" / RUN / "pages" / "999").mkdir(parents=True)
    (out / "runs" / RUN / "pages" / "999" / "1.png").write_bytes(b"old")  # a sheet no longer listed
    _export(recorded, ["AAA1"], out)
    assert not (out / "runs" / RUN / "pages" / "999").exists()


def test_events_file_lines_the_stream_skips_are_skipped(recorded: config.Settings, tmp_path: Path) -> None:
    events = recorded.runs_dir / RUN / "events.jsonl"
    events.write_text(
        events.read_text("utf-8") + "{torn\n" + '{"type":"sheet_done","t":9,"row":{}}\n', "utf-8"
    )
    _export(recorded, ["AAA1"], tmp_path / "r")
    lines = (tmp_path / "r" / "runs" / RUN / "events.jsonl").read_text("utf-8").splitlines()
    assert all(json.loads(ln)["type"] != "sheet_done" or json.loads(ln)["row"].get("id") for ln in lines)


def test_replay_carries_stored_explanations(recorded: config.Settings, tmp_path: Path) -> None:
    """F12 (Phase 4 U9): the replay shows the stored explanation; nothing in it can call Ember."""
    store = Store.open(recorded.store_path)
    bbb2 = store.conn.execute("SELECT id FROM sheets WHERE catalog_file = 'BBB2'").fetchone()[0]
    store.conn.execute(
        "INSERT INTO flags (sheet_id, field, type, cause, detail, chosen_value, chosen_page, other_value,"
        " other_page, source, status, explain_reason, explain_text, explain_page, explain_verified,"
        " explain_version) VALUES (?, 'frame', 'register_mismatch', 'other', 'd', '215T', 1, '213T', 0,"
        " 'code', 'open', 'register_entry_error', 'Page 1 prints 215T twice.', 1, 0, 'explain-v1:x')",
        (bbb2,),
    )
    store.conn.commit()
    store.close()
    out = tmp_path / "replay"
    _export(recorded, ["AAA1"], out)
    queue = QueueOut.model_validate_json((out / "runs" / RUN / "queue.json").read_text("utf-8"))
    explained = [i.explanation for g in queue.groups for c in g.causes for i in c.items if i.explanation]
    assert [(e.reason, e.text, e.page, e.verified) for e in explained] == [
        ("register_entry_error", "Page 1 prints 215T twice.", 1, False)
    ]


def test_several_runs_share_one_index_and_keep_the_default(recorded: config.Settings, tmp_path: Path) -> None:
    """U6b (TRD §6): each run in its own folder; index.json lists every run with its sheet ids; exporting
    another run keeps the default and the other run's files; --default moves it."""
    assert _cli("run", "--corpus", "dev", "--yes").exit_code == 0
    root = tmp_path / "replay"
    _export(recorded, ["AAA1"], root)
    store = Store.open(recorded.store_path, readonly=True)
    with pytest.raises(ConfigError, match="have no source_url"):  # values only: every card links its PDF
        replay.export_replay(recorded, store, "dev-abc1234", root, [], preview_motor=None, values_only=True)
    store.close()
    assert not (root / "runs" / "dev-abc1234").exists()
    _dev_run_with_urls(recorded)
    store = Store.open(recorded.store_path, readonly=True)
    try:
        counts = replay.export_replay(
            recorded, store, "dev-abc1234", root, [], preview_motor=None, values_only=True
        )
        ids = {run: [r["id"] for r in store.sheets(run)] for run in (RUN, "dev-abc1234")}
        with pytest.raises(ConfigError, match="no page renders"):
            replay.export_replay(recorded, store, "dev-abc1234", root, ["AAA1"], values_only=True)
    finally:
        store.close()
    index = json.loads((root / "index.json").read_text("utf-8"))
    assert index["default"] == RUN and index["budget"]["stop_usd"] == 8.0
    by_id = {r["id"]: r for r in index["runs"]}
    assert by_id[RUN]["label"] == "Baldor full run" and by_id["dev-abc1234"]["label"] == "Dev set"
    assert {k: sorted(v["sheet_ids"]) for k, v in by_id.items()} == {k: sorted(v) for k, v in ids.items()}
    assert not set(ids[RUN]) & set(ids["dev-abc1234"])  # /sheet/<id> finds exactly one run
    assert (root / "runs" / RUN / "pages").is_dir()  # the first run's files are kept

    dev = root / "runs" / "dev-abc1234"
    run = json.loads((dev / "run.json").read_text("utf-8"))
    assert run["replay"]["pages"] == {} and run["replay"]["lines"] == [] and run["replay"]["traces"] == []
    assert counts["pages"] == counts["lines"] == counts["traces"] == 0
    assert not any((dev / d).exists() for d in ("pages", "boxes", "lines", "traces", "maximo_preview.json"))
    assert len(list((dev / "sheets").glob("*.json"))) == len(ids["dev-abc1234"])

    replay.write_index(root, replay.BudgetOut(spent_usd=1, stop_usd=8, left_usd=7), default="dev-abc1234")
    assert json.loads((root / "index.json").read_text("utf-8"))["default"] == "dev-abc1234"
    with pytest.raises(ConfigError, match="not in"):
        replay.write_index(root, replay.BudgetOut(spent_usd=1, stop_usd=8, left_usd=7), default="nope")


def test_xvendor_urls_sets_only_source_url_from_the_manifest(recorded: config.Settings) -> None:
    """U6b review: the cross-vendor run's sheets get their vendor PDF URL from eval/xvendor/manifest.csv."""
    assert _cli("run", "--corpus", "dev", "--yes").exit_code == 0
    refused = _cli("xvendor-urls", "dev-abc1234")
    assert refused.exit_code == 2 and "not a cross-vendor run" in refused.output
    store = Store.open(recorded.store_path)
    store.conn.execute("UPDATE runs SET corpus = 'xvendor' WHERE id = 'dev-abc1234'")
    store.conn.commit()
    before = {r["catalog_file"]: dict(r) for r in store.sheets("dev-abc1234")}
    store.close()
    manifest = recorded.repo_root / "eval" / "xvendor" / "manifest.csv"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    header = "code,layout,brand,keyed,demo_card,intake_ok,pages,sha256,url,path\n"
    rows = [f"{c},weg,WEG,,,y,1,x,https://vendor.invalid/{c}.pdf,cc/{c}.pdf\n" for c in sorted(before)]
    manifest.write_bytes((header + rows[0]).encode())  # one sheet without a URL: refused, nothing written
    missing = _cli("xvendor-urls", "dev-abc1234")
    assert missing.exit_code == 2 and "no URL" in missing.output
    manifest.write_bytes((header + "".join(rows)).encode())
    done = _cli("xvendor-urls", "dev-abc1234")
    assert done.exit_code == 0, done.output
    store = Store.open(recorded.store_path, readonly=True)
    after = {r["catalog_file"]: dict(r) for r in store.sheets("dev-abc1234")}
    store.close()
    for c, row in after.items():
        assert row["source_url"] == f"https://vendor.invalid/{c}.pdf"
        assert {k: v for k, v in row.items() if k != "source_url"} == {
            k: v for k, v in before[c].items() if k != "source_url"
        }  # nothing else changes
