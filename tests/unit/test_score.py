"""Strict scorer (ported, TRD §7) and the page check (Phase 1 plan Q8) on synthetic cases."""

import json
from pathlib import Path

import pytest

from backlog import score


@pytest.mark.parametrize(
    ("field", "truth", "pred", "expected"),
    [
        ("rated_power_hp", "3.000 HP @ 60 HZ", "3 HP", "ok"),
        ("rated_power_hp", "3.000 HP @ 60 HZ", "", "missing"),
        ("rated_power_hp", "3.000 HP @ 60 HZ", "5 HP", "wrong"),
        ("voltage_v", "230.0 V @ 60 HZ ; 460.0 V @ 60 HZ", "230/460 V", "ok"),
        ("voltage_v", "460.0 V @ 60 HZ", "230/460 V", "extra"),
        ("voltage_v", "230.0 V @ 60 HZ ; 460.0 V @ 60 HZ", "460 V", "wrong"),
        ("efficiency_full_load_pct", "89.5 %", "0.895", "ok"),  # fraction == percent
        ("efficiency_full_load_pct", "89.5 %", "90.5", "wrong"),  # outside the 0.5% tolerance
        ("power_factor_pct", "81", "81.3", "ok"),
        ("full_load_current_a", "3.6 A @ 230 V ; 1.8 A @ 460 V ; 4.1 A @ 208 V", "3.6 / 1.8 A", "ok"),
        ("enclosure", "TEFC", "tefc", "ok"),
        ("enclosure", "TEFC", "XPFC", "wrong"),
        ("enclosure", "TEFC", "TEFC / XPFC", "extra"),
        ("insulation_class", "F", "F", "ok"),
        ("nema_design_code", "-", "", "ok"),  # database says not applicable
        ("nema_design_code", "-", "B", "wrong"),
        ("phase", "3", "3 PH", "ok"),
        ("frame", "", "213T", None),  # no key value: not scored
    ],
)
def test_match(field: str, truth: str, pred: str, expected: str | None) -> None:
    assert score.match(field, truth, pred, key_voltage="230.0 V @ 60 HZ ; 460.0 V @ 60 HZ") == expected


def test_enclosure_mapping_only_when_asked() -> None:
    assert score.match("enclosure", "TEFC", "XPFC") == "wrong"
    assert score.match("enclosure", "TEFC", "XPFC", normalise=True) == "ok"
    assert score.match("enclosure", "ODP", "OPSB", normalise=True) == "ok"


def test_in_document_needs_every_number() -> None:
    doc = "Speed 1775 RPM  NEMA Nom. Eff. 0  Efficiency 88 / 85.2"
    assert score.in_document(doc, "88 / 85.2")
    assert not score.in_document(doc, "91.7")
    assert not score.in_document(doc, "TEFC")  # no numbers: never "in document"
    assert not score.in_document("Speed 11775", "1775")  # whole numbers only


def _key_file(tmp_path: Path, attrs: list[tuple[str, list[str]]]) -> Path:
    path = tmp_path / "k.json"
    path.write_text(
        json.dumps({"attributes": [{"text": t, "values": [{"text": v} for v in vs]} for t, vs in attrs]}),
        encoding="utf-8",
    )
    return path


def test_load_key_maps_labels_and_reports_unknown_ones(tmp_path: Path) -> None:
    key, unknown = score.load_key(
        _key_file(
            tmp_path,
            [
                ("Catalog Number", ["X1"]),
                ("Voltage @ Frequency", ["230.0 V @ 60 HZ", "460.0 V @ 60 HZ"]),
                ("Armature Voltage", ["180 V"]),
                ("Shipping Weight", ["40 LB"]),
            ],
        )
    )
    assert key == {"catalog_number": "X1", "voltage_v": "230.0 V @ 60 HZ ; 460.0 V @ 60 HZ"}
    assert unknown == ["Armature Voltage", "Shipping Weight"]


def test_score_sheet_labels_and_unscored_fields() -> None:
    key = {
        "catalog_number": "X1",
        "voltage_v": "460.0 V @ 60 HZ",
        "efficiency_full_load_pct": "91.7",
        "enclosure": "TEFC",
        "frame": "213T",
    }
    pred = {
        "catalog_number": "X1",
        "voltage_v": "230/460",
        "efficiency_full_load_pct": "88",
        "enclosure": "XPFC",
        "frame": "",
    }
    doc = "CUSTOMER INFORMATION PACKET X1 230/460 V Eff 88"
    result = score.score_sheet(pred, key, doc, unknown_key_labels=["Shipping Weight"])
    by_field = {r.field: r for r in result.rows}
    assert by_field["catalog_number"].result == "ok"
    assert by_field["voltage_v"].result == "extra_in_doc"  # every number printed on the sheet
    assert by_field["efficiency_full_load_pct"].result == "doc_vs_db"  # 88 printed; 91.7 isn't
    assert by_field["enclosure"].result == "wrong" and by_field["enclosure"].result_mapped == "ok"
    assert by_field["frame"].result == "missing"
    assert result.n_key_fields == 5
    assert result.unscored_fields == [f for f in score.FIELDS if f not in key]
    assert result.unknown_key_labels == ["Shipping Weight"]


PAGES = ["CUSTOMER INFORMATION PACKET X1", "Voltage | 230/460 V\nEnclosure | XPFC", "Speed | 1775"]


@pytest.mark.parametrize(
    ("value", "page", "from_image", "expected"),
    [
        ("230/460", 2, False, True),
        ("230/460", 3, False, False),  # numbers not on the stated page
        ("1775 rpm", 3, False, True),
        ("XPFC", 2, False, True),  # no numbers: the value itself must be on the page
        ("xpfc", 2, False, True),
        ("TEFC", 2, False, False),
        ("93.7", 3, True, True),  # read from a page image: not checkable against text
        ("93.7", 9, True, False),  # ...but its page must exist
        ("1775", 0, False, False),  # page 0 = "not printed", but a value was given
        ("1775", 7, False, False),  # page out of range
        ("", 0, False, None),  # blank: not checked
    ],
)
def test_page_check(value: str, page: int, from_image: bool, expected: bool | None) -> None:
    assert score.page_check(value, page, PAGES, from_image) is expected


PAGES_2 = ["Insulation Class | H\nEfficiency | 91.0\nFrame | 213T", "Speed | 1,725 RPM"]


@pytest.mark.parametrize(
    ("value", "page", "expected"),
    [
        ("F", 1, False),  # a one-letter class must be a whole word, not the f in "Efficiency"
        ("H", 1, True),
        ("213T", 1, True),
        ("TEFC / XPFC", 1, False),
        ("-", 1, None),  # nothing checkable
        ("--", 1, None),
        ("1725", 2, True),  # thousands separator on the page
        ("1,725", 2, True),  # ...or in the value
        ("91", 1, True),  # 91 and the printed 91.0 are the same number (as Phase 0 in_document)
    ],
)
def test_page_check_words_and_separators(value: str, page: int, expected: bool | None) -> None:
    assert score.page_check(value, page, PAGES_2, False) is expected
