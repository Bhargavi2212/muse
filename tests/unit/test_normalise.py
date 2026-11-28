"""Normalise (Phase 2 U5; TRD §2.3, §2.5): units, enclosure family, explosion-proof, motor type, fields."""

import logging
from typing import Any

import pytest

from backlog import normalise
from backlog.score import FIELDS
from tests.unit.test_schema import good_final


@pytest.mark.parametrize(
    ("field", "raw", "norm", "unit"),
    [  # formats Ember returned on the 26 dev sheets (agent-v4 runs)
        ("rated_power_hp", "1.000 HP @ 60 HZ", "1", "HP"),
        ("rated_power_hp", ".5", "0.5", "HP"),
        ("rated_power_hp", "5 (3.7 kW)", "5", "HP"),
        ("voltage_v", "230.0 V @ 60 HZ / 460.0 V @ 60 HZ", "230/460", "V"),
        ("voltage_v", "208-230/460 V", "208-230/460", "V"),
        ("full_load_current_a", "179.000 A @ 230.0 V / 89.300 A @ 460.0 V", "179/89.3", "A"),
        ("frequency_hz", "60.00 Hz", "60", "Hz"),
        ("frequency_hz", "60//50", "60//50", "Hz"),
        ("rated_speed_rpm", "1755//1465", "1755//1465", "rpm"),
        ("rated_speed_rpm", "1760 rpm", "1760", "rpm"),
        ("number_of_poles", "04/08", "4/8", ""),
        ("efficiency_full_load_pct", "75.5 %", "75.5", "%"),
        ("power_factor_pct", "84 / 52", "84/52", "%"),
        ("service_factor", "1.15", "1.15", ""),
        ("phase", "3 PH", "3", ""),
        ("nema_design_code", "-", "-", ""),  # text field: as printed
        ("frame", " 405TSC ", "405TSC", ""),
        ("voltage_v", "N/A", "N/A", ""),  # not clearly numeric: kept as read, no unit claimed
        ("rated_power_hp", "3.7 kW", "3.7 kW", ""),  # a kW-only rating is never labelled HP (review U5)
        ("full_load_current_a", "2.4 A @ 230 V; 1.2 A @ 460 V", "2.4/1.2", "A"),  # ";" separates ratings
        ("rated_speed_rpm", "1,750 R/MIN", "1750", "rpm"),
        ("voltage_v", "", "", "V"),
    ],
)
def test_normalise_value(field: str, raw: str, norm: str, unit: str) -> None:
    assert normalise.normalise_value(field, raw) == (norm, unit)


@pytest.mark.parametrize(
    ("code", "family", "xp"),
    [("XPFC", "TEFC", True), ("XPNV", "TENV", True), ("OPSB", "ODP", False), ("OPEN", "ODP", False),
     ("DP", "ODP", False), ("TEAO", "TEAO", False), ("tefc", "TEFC", False), ("", "", None)],
)  # fmt: skip
def test_enclosure_family_and_explosion_proof(code: str, family: str, xp: bool | None) -> None:
    assert normalise.enclosure_family(code) == family
    assert normalise.explosion_proof(code) is xp


def test_hp_to_kw() -> None:
    assert normalise.hp_to_kw("1.5") == "1.119"
    assert normalise.hp_to_kw("1/0.5") == "0.746/0.373"
    assert normalise.hp_to_kw("3//2") == "2.237//1.491" and normalise.hp_to_kw("15-7.5") == "11.186-5.593"
    assert normalise.hp_to_kw("") == normalise.hp_to_kw("3.7 kW") == ""


@pytest.mark.parametrize(
    ("ember", "fallback", "resolved", "source", "flag"),
    [
        ("AC", "AC", "AC", "ember", False),
        ("dc", "AC", "DC", "ember", True),  # Ember ≠ manifest AC → info flag
        ("DC", "unknown", "DC", "ember", False),  # DC list: no disagreement with an AC listing
        ("", "AC", "AC", "manifest", False),
        ("", "unknown", "unknown", "manifest", False),
        ("", None, "unknown", "manifest", False),  # in neither manifest (Phase 1 plan Q2)
        ("3-phase", "AC", "AC", "manifest", False),  # anything but AC/DC counts as not stated (TRD §2.3)
    ],
)
def test_motor_type(ember: str, fallback: Any, resolved: str, source: str, flag: bool) -> None:
    assert normalise.resolve_motor_type(ember, fallback) == (resolved, source)
    made = normalise.motor_type_flag(ember, fallback, 2)
    assert (made is not None) is flag
    if made:
        assert (made["type"], made["cause"], made["chosen_value"], made["other_value"]) == (
            "judgement", "other", "DC", "AC"
        )  # fmt: skip


def _final() -> dict[str, Any]:
    final = good_final()
    final["fields"]["rated_speed_rpm"] = {"value": "1775 rpm", "page": 1}
    final["fields"]["efficiency_full_load_pct"] = {"value": "93.7", "page": 2}
    final["fields"]["catalog_number"] = {"value": "aaa 1", "page": 1}
    final["flags"] += [
        {"type": "image_read", "cause": "other", "field": "efficiency_full_load_pct", "detail": "d",
         "chosen_value": "93.7", "chosen_page": 2, "other_value": "", "other_page": 0},
        {"type": "judgement", "cause": "sync_speed", "field": "rated_speed_rpm", "detail": "d",
         "chosen_value": "1775", "chosen_page": 1, "other_value": "", "other_page": 0},
    ]  # fmt: skip
    return final


PAGES = ["CUSTOMER INFORMATION PACKET AAA1\nSpeed | 1775 RPM", "(nameplate image)"]


def test_derive_fields_marks_and_page_check() -> None:
    rows = {r["field"]: r for r in normalise.derive_fields(_final(), PAGES)}  # type: ignore[arg-type]
    assert sorted(rows) == sorted(FIELDS)
    speed, eff, encl = rows["rated_speed_rpm"], rows["efficiency_full_load_pct"], rows["enclosure"]
    assert (speed["value_raw"], speed["value_norm"], speed["unit"]) == ("1775 rpm", "1775", "rpm")
    assert speed["judgement"] and not speed["from_image"] and speed["page_check"] is True
    assert eff["from_image"] and eff["page_check"] is True  # read from the page image: its page exists
    assert (encl["value_raw"], encl["value_norm"]) == ("XPFC", "TEFC")
    assert rows["frame"]["page_check"] is None  # blank: not checked


def test_normalise_sheet_columns_and_catalog_note(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="backlog")
    final = _final()
    final["motor_type"] = {"value": "DC", "page": 2}
    out = normalise.normalise_sheet(final, fallback="AC", catalog_file="BBB2", page_texts=PAGES)  # type: ignore[arg-type]
    assert out.sheet_extra == {
        "motor_type": "DC", "motor_type_source": "ember", "catalog_extracted": "AAA1", "explosion_proof": True
    }  # fmt: skip
    assert [f["field"] for f in out.code_flags] == ["motor_type"]
    assert any(getattr(r, "event", "") == "catalog_mismatch" for r in caplog.records)  # 03 §7
