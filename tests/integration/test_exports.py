"""Exports (Phase 2 U7; TRD §4): a fixture run in a temp store, no API. Spec tests: Maximo CSV round-trips
through `csv`; every file is written; the public trace has no packet text, page file_data or Authorization.
"""

import csv
import json
from pathlib import Path
from typing import Any

import pytest
from openpyxl import load_workbook

from backlog import config, exports, normalise
from backlog.models import SheetResult, Usage
from backlog.store import Store
from tests.unit.test_schema import good_final

RUN = "full-fixture"
PACKET = "CUSTOMER INFORMATION PACKET AAA1 secret vendor text"


def _result(final: dict[str, Any]) -> SheetResult:
    usage = Usage(input_tokens=1000, cached_tokens=600, output_tokens=200, reasoning_tokens=40)
    return SheetResult(status="done", final=final, raw=json.dumps(final), tool_calls=[], usage=usage,  # type: ignore[arg-type]
                       cost_usd=0.001, seconds=4.0, turns=2)  # fmt: skip


def _final(catalog: str, motor: str, **values: str) -> dict[str, Any]:
    final = good_final()
    final["motor_type"] = {"value": motor, "page": 1}
    final["fields"]["catalog_number"] = {"value": catalog, "page": 1}
    for name, value in values.items():
        final["fields"][name] = {"value": value, "page": 2}
    return final


@pytest.fixture
def run(settings: config.Settings) -> Store:
    store = Store.open(settings.store_path)
    store.create_run(RUN, corpus="baldor", prompt_version="agent-v4", effort="minimal", commit="abc1234")
    sheets = [
        ("AAA1", "AC", {"rated_power_hp": "1.500 HP", "voltage_v": "230/460 V", "frame": "213T"}),
        ("DDD4", "DC", {"rated_power_hp": "2", "voltage_v": "180"}),
        ("UUU9", "", {"rated_power_hp": "5"}),  # not stated and in no manifest → unknown
    ]
    for i, (catalog, motor, values) in enumerate(sheets):
        sid = store.upsert_sheet(RUN, sha256=f"{i}" * 64, path=Path(f"{catalog}.pdf"), catalog_file=catalog,
                                 vendor="Baldor")  # fmt: skip
        final = _final(catalog, motor, **values)
        n = normalise.normalise_sheet(final, fallback=None, catalog_file=catalog, page_texts=[PACKET])  # type: ignore[arg-type]
        store.write_result(
            sid, _result(final), fields=n.fields, code_flags=n.code_flags, sheet_extra=n.sheet_extra
        )
    flag = store.queue(RUN)[0]  # AAA1's enclosure contradiction (good_final)
    store.resolve_flag(flag["id"], "other")
    trace_dir = settings.traces_dir / RUN
    trace_dir.mkdir(parents=True)
    record = {"turn": 0, "request": {"input": [{"role": "user", "content": [
        {"type": "input_text", "text": "Datasheet text extracted from the PDF\n=== PAGE 1 ===\n" + PACKET},
        {"type": "input_file", "filename": "AAA1_page2.pdf", "file_data": "data:application/pdf;base64,QUJD"},
    ]}]}, "response": {"status": "completed"}}  # fmt: skip
    (trace_dir / f"{'0' * 64}.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
    return store


def _csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def _write(settings: config.Settings, store: Store, **kw: Any) -> dict[str, Path]:
    out = exports.export_dir(settings, RUN)
    return {p.name: p for p in exports.write_all(RUN, out, store=store, traces_dir=settings.traces_dir, **kw)}


def test_every_file_is_written(settings: config.Settings, run: Store) -> None:
    files = _write(settings, run)
    assert sorted(files) == [
        "maximo.csv",
        "maximo.xlsx",
        "queue.csv",
        "register.csv",
        "register.xlsx",
        "report.md",
        "trace.jsonl",
    ]
    assert all(p.stat().st_size > 0 for p in files.values())
    assert files["register.csv"].parent == settings.data_dir / "exports" / RUN  # 05 §2


def test_register_csv_and_xlsx(settings: config.Settings, run: Store) -> None:
    files = _write(settings, run)
    rows = {r["catalog"]: r for r in _csv(files["register.csv"])}
    a = rows["AAA1"]
    assert (a["rated_power_hp"], a["rated_power_hp_unit"], a["rated_power_kw"]) == ("1.5", "HP", "1.119")
    assert (a["voltage_v"], a["voltage_v_unit"], a["enclosure"], a["enclosure_state"]) == (
        "230/460", "V", "TEFC", "accepted"  # resolved to the other value (TEFC)
    )  # fmt: skip
    assert (a["explosion_proof"], a["motor_type"], a["source_sha256"]) == ("no", "AC", "0" * 64)
    sheet = load_workbook(files["register.xlsx"]).active
    assert sheet is not None
    header = [c.value for c in sheet[1]]
    assert header == list(_csv(files["register.csv"])[0].keys()) and sheet.max_row == 4


def test_maximo_csv_round_trips_and_follows_the_rules(settings: config.Settings, run: Store) -> None:
    files = _write(settings, run)
    rows = _csv(files["maximo.csv"])
    assert list(rows[0]) == list(exports.MAXIMO_COLUMNS)
    by = {(r["ASSETNUM"], r["ASSETATTRID"]): r for r in rows}
    hp = by[("AAA1", "RATEDHP")]
    assert (hp["CLASSSTRUCTUREID"], hp["NUMVALUE"], hp["ALNVALUE"], hp["MEASUREUNITID"]) == (
        "MOTOR-AC",
        "1.5",
        "",
        "HP",
    )
    volts = by[("AAA1", "VOLTAGE")]
    assert (volts["ALNVALUE"], volts["NUMVALUE"]) == ("230/460", "")  # multi-rating → ALNVALUE
    assert by[("AAA1", "ENCLOSURE")]["ALNVALUE"] == "TEFC"  # the resolved, accepted value
    assert by[("DDD4", "RATEDHP")]["CLASSSTRUCTUREID"] == "MOTOR-DC"
    assert by[("UUU9", "RATEDHP")]["CLASSSTRUCTUREID"] == "MOTOR-AC"  # unknown → MOTOR-AC (counted in report)
    assert ("AAA1", "PHASE") not in by  # blank values are not exported
    with files["maximo.csv"].open(encoding="utf-8-sig", newline="") as fh:  # round-trip through csv
        again = list(csv.reader(fh))
    assert len(again) == len(rows) + 1


def test_maximo_xlsx_has_the_csv_rows_with_text_alnvalues(settings: config.Settings, run: Store) -> None:
    """Bhargavi, Nov 29: US Excel turns CSV ALNVALUEs like "2/4", "12/6", "10-15" into dates; the xlsx keeps
    every ALNVALUE a text cell (same rows as maximo.csv) and NUMVALUE a number."""
    files = _write(settings, run)
    csv_rows = _csv(files["maximo.csv"])
    sheet = load_workbook(files["maximo.xlsx"]).active
    assert sheet is not None
    header = [c.value for c in sheet[1]]
    assert header == list(exports.MAXIMO_COLUMNS)
    body = list(sheet.iter_rows(min_row=2))
    assert len(body) == len(csv_rows) > 0
    aln, num = header.index("ALNVALUE"), header.index("NUMVALUE")
    for cells, row in zip(body, csv_rows, strict=True):
        assert cells[aln].number_format == "@"  # text format, an empty ALNVALUE included
        if row["ALNVALUE"]:  # every ALNVALUE is a string cell
            assert cells[aln].data_type == "s" and isinstance(cells[aln].value, str)
            assert cells[aln].value == row["ALNVALUE"]
        else:
            assert cells[aln].value is None
        assert (cells[num].value is None) == (row["NUMVALUE"] == "")
        if row["NUMVALUE"]:
            assert cells[num].value == float(row["NUMVALUE"])
        texts = [c.value or "" for i, c in enumerate(cells) if i not in (aln, num)]
        assert texts == [v for k, v in row.items() if k not in ("ALNVALUE", "NUMVALUE")]
    assert any(c[aln].value == "230/460" for c in body)  # a date-looking multi-rating stays text


def test_maximo_alnvalue_like_a_date_is_a_text_cell(tmp_path: Path) -> None:
    rows = [
        ["C1", "MOTOR-AC", "POLES", "2/4", "", ""],
        ["C1", "MOTOR-AC", "FLA", "12/6", "", "A"],
        ["C2", "MOTOR-AC", "VOLTAGE", "10-15", "", "V"],
        ["C2", "MOTOR-AC", "RATEDHP", "", "1.5", "HP"],
        ["=C3", "MOTOR-AC", "FRAME", "=1+1", "", ""],  # PDF text is never a formula
    ]
    path = exports._write_maximo_xlsx(tmp_path / "maximo.xlsx", rows)
    sheet = load_workbook(path).active
    assert sheet is not None
    got = [(r[3].value, r[3].data_type, r[4].value) for r in sheet.iter_rows(min_row=2)]
    assert got == [
        ("2/4", "s", None),
        ("12/6", "s", None),
        ("10-15", "s", None),
        (None, "n", 1.5),
        ("=1+1", "s", None),
    ]
    last = next(iter(sheet.iter_rows(min_row=6)))
    assert (last[0].value, last[0].data_type) == ("=C3", "s")


def _cells(path: Path) -> list[list[Any]]:
    sheet = load_workbook(path).active
    assert sheet is not None
    return [[c.value for c in row] for row in sheet.iter_rows()]


def test_maximo_accepted_only_unless_asked(settings: config.Settings, run: Store) -> None:
    # DDD4's enclosure (XPFC, from good_final) still has its open contradiction flag
    assert any(f["field"] == "enclosure" and f["catalog_file"] == "DDD4" for f in run.queue(RUN))
    default = {(r["ASSETNUM"], r["ASSETATTRID"]) for r in _csv(_write(settings, run)["maximo.csv"])}
    assert ("DDD4", "ENCLOSURE") not in default  # still flagged: not exported by default
    plain = _write(settings, run)
    before = {n: _cells(plain[n]) for n in ("maximo.xlsx",)} | {
        "maximo.csv": plain["maximo.csv"].read_bytes()
    }
    files = _write(settings, run, include_queued=True)
    assert files["maximo.csv"].read_bytes() == before["maximo.csv"]  # the default files never change
    assert _cells(files["maximo.xlsx"]) == before["maximo.xlsx"]
    rows = _csv(files["maximo_incl_unverified.csv"])
    assert list(rows[0]) == [*exports.MAXIMO_COLUMNS, "REVIEW_STATUS"]
    status = {(r["ASSETNUM"], r["ASSETATTRID"]): r["REVIEW_STATUS"] for r in rows}
    assert status[("DDD4", "ENCLOSURE")] == "unverified"  # the queued value, marked
    assert set(status.values()) == {"accepted", "unverified"}
    assert {k for k, v in status.items() if v == "accepted"} == default
    book = load_workbook(files["maximo_incl_unverified.xlsx"])
    sheet = book.active
    assert sheet is not None
    assert [c.value for c in sheet[1]] == [*exports.MAXIMO_COLUMNS, "REVIEW_STATUS"]
    statuses = [row[6] for row in sheet.iter_rows(min_row=2)]
    assert statuses and all(c.number_format == "@" and c.data_type == "s" for c in statuses)  # text cells
    assert {c.value for c in statuses} == {"accepted", "unverified"}


def test_queue_csv_has_open_and_resolved_flags(settings: config.Settings, run: Store) -> None:
    rows = _csv(_write(settings, run)["queue.csv"])
    statuses = sorted((r["catalog"], r["status"]) for r in rows if r["field"] == "enclosure")
    assert statuses == [("AAA1", "other"), ("DDD4", "open"), ("UUU9", "open")]
    resolved = next(r for r in rows if r["status"] == "other")
    assert (resolved["value_before"], resolved["value_after"]) == ("XPFC", "TEFC")


def test_report_md(settings: config.Settings, run: Store) -> None:
    text = _write(settings, run)["report.md"].read_text(encoding="utf-8")
    assert "| done | 3 |" in text and "cached input 60.0%" in text
    assert "perf-header enclosure: 3 of 3 sheets" in text
    assert "MOTOR-AC was used for 1 sheets" in text and "eval/dev_variance_agent-v4.md" in text


def test_public_trace_has_no_vendor_text_pages_or_key(settings: config.Settings, run: Store) -> None:
    text = _write(settings, run)["trace.jsonl"].read_text(encoding="utf-8")
    assert text.strip() and "secret vendor text" not in text and "QUJD" not in text
    assert "Authorization" not in text and "redacted_packet" in text


def test_maximo_never_mislabels_or_mistypes(settings: config.Settings, run: Store) -> None:
    """Review U7: unparsed values get no unit; only plain numbers are NUMVALUE; text attributes are ALN."""
    sid = next(s["id"] for s in run.sheets(RUN) if s["catalog_file"] == "UUU9")
    for name, raw, norm, unit in (("rated_power_hp", "3.7 kW", "3.7 kW", ""), ("voltage_v", "NaN", "NaN", ""),
                                  ("frame", "56", "56", "")):  # fmt: skip
        run.conn.execute(
            "UPDATE fields SET value_raw = ?, value_norm = ?, unit = ?, state = 'accepted' WHERE sheet_id = ?"
            " AND field = ?",
            (raw, norm, unit, sid, name),
        )
    run.conn.commit()
    by = {(r["ASSETNUM"], r["ASSETATTRID"]): r for r in _csv(_write(settings, run)["maximo.csv"])}
    hp, volts, frame = by[("UUU9", "RATEDHP")], by[("UUU9", "VOLTAGE")], by[("UUU9", "FRAME")]
    assert (hp["ALNVALUE"], hp["NUMVALUE"], hp["MEASUREUNITID"]) == ("3.7 kW", "", "")
    assert (volts["ALNVALUE"], volts["NUMVALUE"]) == ("NaN", "")
    assert (frame["ALNVALUE"], frame["NUMVALUE"]) == ("56", "")  # FRAME is always text


def test_register_counts_open_and_resolved_flags(settings: config.Settings, run: Store) -> None:
    rows = {r["catalog"]: r for r in _csv(_write(settings, run)["register.csv"])}
    assert (rows["AAA1"]["flags"], rows["AAA1"]["open_flags"]) == ("1", "0")  # resolved: still counted
    assert (rows["DDD4"]["flags"], rows["DDD4"]["open_flags"]) == ("1", "1")
