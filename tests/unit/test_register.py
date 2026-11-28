"""Register load + compare (Phase 2 U6; TRD §2.5 rules 1-4, §2.6). The spec's named cases are all here."""

import json
from pathlib import Path
from typing import Any

import pytest

from backlog import register, score
from backlog.errors import ConfigError, SealViolation
from backlog.models import FieldRow, RegisterRow
from backlog.normalise import normalise_value

SRC = register.DEV_SOURCE


def _field(name: str, value: str, page: int = 2) -> FieldRow:
    norm, unit = normalise_value(name, value)
    return FieldRow(
        field=name,
        value_raw=value,
        value_norm=norm,
        unit=unit,
        page=page,
        from_image=False,
        judgement=False,
        register_value=None,
        page_check=None,
    )


def _reg(name: str, value: str, catalog: str = "AAA1", source: str = SRC) -> RegisterRow:
    return RegisterRow(catalog=catalog, field=name, value=value, source=source)


def _compare(fields: list[FieldRow], rows: list[RegisterRow], pages: list[str] | None = None) -> list[Any]:
    return register.compare(fields, rows, pages or ["page one"])


def test_equal_values_make_no_flag() -> None:
    fields = [_field("voltage_v", "230.0 V / 460.0 V"), _field("frame", "213T"), _field("enclosure", "TEFC")]
    rows = [_reg("voltage_v", "230 ; 460"), _reg("frame", "213T"), _reg("enclosure", "TEFC")]
    assert _compare(fields, rows) == []


def test_ccpx18346t_explosion_proof_vs_tefc_is_queued() -> None:
    """Spec U6: CCPX18346T XPFC vs register TEFC → register_mismatch queued, never downgraded to naming."""
    flags = _compare([_field("enclosure", "XPFC", page=2)], [_reg("enclosure", "TEFC", catalog="CCPX18346T")])
    assert [
        (f["type"], f["cause"], f["chosen_value"], f["chosen_page"], f["other_value"]) for f in flags
    ] == [("register_mismatch", "other", "XPFC", 2, "TEFC")]
    assert SRC in flags[0]["detail"]


def test_same_family_different_code_is_info_naming() -> None:
    """Spec U6: OPSB vs ODP → info enclosure_naming (store status info)."""
    from backlog.store import flag_status

    flags = _compare([_field("enclosure", "OPSB")], [_reg("enclosure", "ODP")])
    assert [(f["type"], f["cause"]) for f in flags] == [("register_mismatch", "enclosure_naming")]
    assert flag_status(flags[0]["type"], flags[0]["cause"]) == "info"


def test_enclosure_never_reaches_rule_3() -> None:
    page = "Performance Data\nEnclosure TEFC"
    flags = _compare([_field("enclosure", "TENV")], [_reg("enclosure", "TEFC")], [page])
    assert [f["type"] for f in flags] == ["register_mismatch"]


LOAD_PAGE = (
    "Load Characteristics\n% of Rated Load | 25 | 50 | 75 | 100\n"
    "Speed | 1795 | 1785 | 1770 | 1757\nLine amperes | 2.1 | 2.6 | 3.2 | 3.9"
)


def test_register_value_in_a_load_table_row_is_expected_variation() -> None:
    """Spec U6: speed 1757 found in a "Load Characteristics" Speed row → expected_variation."""
    flags = _compare(
        [_field("rated_speed_rpm", "1765 rpm")], [_reg("rated_speed_rpm", "1757")], ["p1", LOAD_PAGE]
    )
    assert [(f["type"], f["cause"]) for f in flags] == [("expected_variation", "other")]


def test_rule_3_needs_the_right_row_and_page() -> None:
    other_row = "Load Characteristics\nLine amperes | 1757"  # the number, but not on a Speed line
    no_table = "Specifications\nSpeed | 1757"  # a Speed line, but not a load-table page
    for page in (other_row, no_table):
        flags = _compare([_field("rated_speed_rpm", "1765")], [_reg("rated_speed_rpm", "1757")], [page])
        assert [f["type"] for f in flags] == ["register_mismatch"]
    near = "Performance\nSpeed | 17570"  # a longer number is not a match
    assert (
        _compare([_field("rated_speed_rpm", "1765")], [_reg("rated_speed_rpm", "1757")], [near])[0]["type"]
        == "register_mismatch"
    )


def test_poles_mismatch_with_the_number_elsewhere_is_still_queued() -> None:
    """Spec U6: poles 4 vs register 6 with a "6" elsewhere on the sheet → still register_mismatch."""
    pages = ["Load Characteristics\nSpeed | 1160 | 6 | 6"]  # poles is not a load-table field
    flags = _compare([_field("number_of_poles", "4")], [_reg("number_of_poles", "6")], pages)
    assert [f["type"] for f in flags] == ["register_mismatch"]


def test_blank_sheet_value_with_a_register_value_is_a_mismatch() -> None:
    flags = _compare([_field("frame", "")], [_reg("frame", "213T")])
    assert [(f["type"], f["chosen_value"], f["other_value"]) for f in flags] == [
        ("register_mismatch", "", "213T")
    ]


def test_fields_without_register_rows_are_skipped() -> None:
    assert _compare([_field("frame", "213T")], [_reg("voltage_v", "230")]) == []


def test_register_values_are_carried_on_the_fields() -> None:
    out = register.with_register_values(
        [_field("frame", "213T"), _field("phase", "3")], [_reg("frame", "215T")]
    )
    assert [f["register_value"] for f in out] == ["215T", None]


def _product(catalog: str, **attrs: str) -> dict[str, Any]:
    labels = {v: k for k, v in score.KEY_MAP.items()}
    attributes = [{"text": "Catalog Number", "values": [{"text": catalog}]}]
    attributes += [
        {"text": labels[f], "values": [{"text": v} for v in val.split(" ; ")]} for f, val in attrs.items()
    ]
    return {
        "code": catalog,
        "description": "fake",
        "source": "fake",
        "retrieved": "2026-11-26",
        "attributes": attributes,
    }


def test_product_key_equals_score_load_key(tmp_path: Path) -> None:
    """score.py is frozen: register's in-memory twin must give exactly what load_key gives."""
    product = _product("AAA1", voltage_v="230 ; 460", frame="213T")
    product["attributes"].append({"text": "Unknown Label", "values": [{"text": "x"}]})
    path = tmp_path / "AAA1.json"
    path.write_text(json.dumps(product), encoding="utf-8")
    assert register.product_key(product) == score.load_key(path)[0]


def test_load_dev(tmp_path: Path) -> None:
    for code in ("AAA1", "BBB2"):
        (tmp_path / f"{code}.json").write_text(json.dumps(_product(code, frame="213T")), encoding="utf-8")
    (tmp_path / "AAA1.pdf").write_bytes(b"%PDF")  # only keys next to a dev PDF count
    rows = register.load_dev(tmp_path)
    assert {(r["catalog"], r["field"], r["value"], r["source"]) for r in rows} == {
        ("AAA1", "catalog_number", "AAA1", SRC),
        ("AAA1", "frame", "213T", SRC),
    }


def test_load_csv_validates(tmp_path: Path) -> None:
    good = tmp_path / "reg.csv"
    good.write_text(
        "catalog,field,value,source\naaa 1,frame,213T,plant CMMS\nAAA1,phase,,plant CMMS\n", encoding="utf-8"
    )
    assert register.load_csv(good) == [_reg("frame", "213T", source="plant CMMS")]
    for body, error in (
        ("cat,field,value,source\n", ConfigError),
        ("catalog,field,value,source\nA,colour,red,x\n", ConfigError),
        ("catalog,field,value,source\nA,frame,213T,sealed\n", SealViolation),
    ):
        bad = tmp_path / "bad.csv"
        bad.write_text(body, encoding="utf-8")
        with pytest.raises(error):
            register.load_csv(bad)


def test_sealed_load_is_refused_without_the_lock(tmp_path: Path) -> None:
    """Spec U6: --sealed without eval/sealed.lock → SealViolation, and the key file is never opened."""
    from backlog import config

    keys = tmp_path / "keys.json"  # does not even exist: the lock check comes first
    settings = config.load_settings(env_file=tmp_path / "no.env", environ={"SEALED_KEYS": str(keys)},
                                    repo_root=tmp_path)  # fmt: skip
    with pytest.raises(SealViolation):
        register.load_sealed(settings)
    keys.write_text(json.dumps({"AAA1": _product("AAA1", frame="213T")}), encoding="utf-8")
    settings.sealed_lock.parent.mkdir(parents=True, exist_ok=True)
    settings.sealed_lock.write_text("{}", encoding="utf-8")
    rows = register.load_sealed(settings)
    assert {(r["field"], r["source"]) for r in rows} == {("catalog_number", "sealed"), ("frame", "sealed")}


def test_rule_3_compares_numbers_not_strings() -> None:
    """Review U6: Baldor register currents look like "32.600 A @ 460.0 V"; the load table prints 32.6."""
    page = "Load Characteristics\nLine amperes | 16.7 | 24.1 | 32.6"
    register_row = _reg("full_load_current_a", "32.600 A @ 460.0 V")
    flags = _compare([_field("full_load_current_a", "30.0")], [register_row], [page])
    assert [f["type"] for f in flags] == ["expected_variation"]
    near = "Load Characteristics\nLine amperes | 16.7 | 32.61"
    flags = _compare([_field("full_load_current_a", "30.0")], [_reg("full_load_current_a", "32.6")], [near])
    assert [f["type"] for f in flags] == ["register_mismatch"]


def test_every_register_source_is_compared() -> None:
    """Review U6: a catalog with dev-key rows and a plant CSV row is compared against both."""
    rows = [_reg("frame", "213T"), _reg("frame", "215T", source="plant CMMS")]
    flags = _compare([_field("frame", "213T")], rows)
    assert [(f["other_value"], "plant CMMS" in f["detail"]) for f in flags] == [("215T", True)]
    carried = register.with_register_values([_field("frame", "213T")], rows)
    assert carried[0]["register_value"] == f"213T [{SRC}] | 215T [plant CMMS]"


@pytest.mark.parametrize(
    ("name", "sheet", "reg"),
    [("rated_speed_rpm", "1755//1465", "1755"), ("full_load_current_a", "19.2/16.8", "19.2")],
)
def test_rule_1b_more_ratings_on_the_sheet_is_info_register_partial(name: str, sheet: str, reg: str) -> None:
    """TRD §2.5 rule 1b (Bhargavi, Nov 28): register values all match, the sheet prints more → info flag."""
    from backlog.store import flag_status

    flags = _compare([_field(name, sheet)], [_reg(name, reg)])
    assert [(f["type"], f["cause"]) for f in flags] == [("register_mismatch", "register_partial")]
    assert flag_status(flags[0]["type"], flags[0]["cause"]) == "info"
