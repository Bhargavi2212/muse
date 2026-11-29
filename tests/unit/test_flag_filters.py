"""Flag filters (Bhargavi, Nov 29): code-only downgrades of Ember flags to info, each with its own cause."""

from typing import Any

import pytest

from backlog import flag_filters
from tests.unit.test_schema import good_final


def _flag(
    field: str,
    a: str,
    b: str,
    *,
    type_: str = "contradiction",
    cause: str = "nameplate_vs_spec",
    detail: str = "d",
) -> dict[str, Any]:
    return {
        "type": type_,
        "cause": cause,
        "field": field,
        "detail": detail,
        "chosen_value": a,
        "chosen_page": 2,
        "other_value": b,
        "other_page": 5,
    }


def _final(flags: list[dict[str, Any]], **values: str) -> Any:
    final = good_final()
    final["flags"] = flags
    for name, value in values.items():
        final["fields"][name] = {"value": value, "page": 2}
    return final


@pytest.mark.parametrize(
    ("flag", "cause"),
    [
        (_flag("frequency_hz", "60 Hz", "60.00"), "formatting"),
        (_flag("number_of_poles", "04", "4"), "formatting"),
        (_flag("frame", "286-TSC", "286TSC"), "formatting"),
        (_flag("efficiency_full_load_pct", "91.7", "92"), "rounding"),
        (_flag("service_factor", "1.15", "1.2"), "rounding"),
        (_flag("rated_speed_rpm", "1760/875", "1760"), "partial"),
        (_flag("full_load_current_a", "5.6 A @ 230 V / 2.8 A @ 460 V", "5.6"), "partial"),
        (_flag("power_factor_pct", "70", "67"), None),  # a real disagreement (dev CESSWDM3546-5)
        (_flag("enclosure", "XPFC", "TEFC", cause="perf_header_enclosure"), None),  # family equal, codes not
        (_flag("efficiency_full_load_pct", "88", "0", cause="printed_zero"), None),  # printed zeros stay
        (_flag("efficiency_full_load_pct", "91.7", "91.0"), None),  # 91.7 rounds to 92, not 91
        (_flag("rated_speed_rpm", "1760", "1750"), None),
        # Bhargavi's rounding rule (Nov 29): equal half-up at the less precise print, and that print has a
        # decimal (a) or the gap is <= 0.5% (b)
        (_flag("efficiency_full_load_pct", "0.75", "0.8"), "rounding"),  # (a)
        (_flag("efficiency_full_load_pct", "91.70", "91.7"), "formatting"),  # info; formatting runs first
        (_flag("efficiency_full_load_pct", "0.85", "0.8"), None),  # half-up: 0.85 -> 0.9
        (_flag("service_factor", "1.15", "1"), None),  # different SF ratings
        (_flag("service_factor", "1", "1.25"), None),
        (_flag("full_load_current_a", "2.300", "2"), None),  # 15% apart, integer print
        (_flag("rated_power_hp", "0.5", "5"), None),  # the decimal point is not formatting
        # review: operating points are compared, separators between digits kept, codes aren't ratings
        (_flag("full_load_current_a", "5.6 A @ 230 V", "5.6 A @ 460 V"), None),
        (_flag("full_load_current_a", "5.6 A @ 230 V", "5.60 A @ 460 V"), None),
        (_flag("rated_speed_rpm", "1760 @ 60 Hz", "1760 @ 50 Hz"), None),
        (_flag("full_load_current_a", "5.6 A @ 230 V / 2.8 A @ 460 V", "5.6 A @ 460 V"), None),
        (_flag("full_load_current_a", "5.6 A @ 460 V", "5.60 A @ 460 V"), "rounding"),
        (_flag("rated_power_hp", "1/2", "12"), None),
        (_flag("voltage_v", "208-230/460", "208/230/460"), None),
        (_flag("frame", "287-8AT", "287AT"), None),
        (_flag("efficiency_full_load_pct", "-0.75", "0.8"), None),
    ],
)
def test_contradiction_filters(flag: dict[str, Any], cause: str | None) -> None:
    assert flag_filters.filter_cause(flag, _final([flag]), "AC") == cause  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("91.70", "91.7", True),
        ("0.75", "0.8", True),
        ("1.15", "1.2", True),
        ("91.7", "92", True),  # 0.33% apart
        ("1.15", "1", False),
        ("1", "1.25", False),
        ("2.300", "2", False),
        ("0.85", "0.8", False),  # half-up
    ],
)
def test_same_when_rounded_rule(a: str, b: str, same: bool) -> None:
    assert flag_filters.same_when_rounded(a, b) is same


def test_dc_poles_zero_is_not_applicable_and_blanked() -> None:
    flag = _flag("number_of_poles", "00", "0", cause="printed_zero")
    final = _final([flag], number_of_poles="00")
    flags, blank = flag_filters.apply(final, "DC")
    assert flags[0]["cause"] == "not_applicable" and flags[0]["detail"].startswith("[filter not_applicable;")
    assert blank == {"number_of_poles"}
    assert flag_filters.apply(final, "AC")[1] == set()  # AC motors keep a printed 0
    assert final["flags"][0]["cause"] == "printed_zero"  # Ember's answer is never changed


def _kw_sheet(power: str) -> Any:
    flag = _flag(
        "rated_power_hp",
        power,
        power,
        type_="check_fail",
        cause="other",
        detail="Power balance check FAIL: field expects HP but the sheet prints kW",
    )
    # 4 kW, 3-phase 380 V, 7.9 A, PF 0.85, eff 0.90: balance passes in kW (5.36 HP), fails read as 4 HP
    return flag, _final(
        [flag],
        rated_power_hp=power,
        voltage_v="380",
        full_load_current_a="7.9",
        power_factor_pct="85",
        efficiency_full_load_pct="90",
        phase="3",
        frequency_hz="50",
        rated_speed_rpm="1450",
        number_of_poles="4",
    )


def test_power_printed_in_kw_is_rechecked_in_kw() -> None:
    flag, final = _kw_sheet("4.000 KW @ 50 HZ")
    assert flag_filters.filter_cause(flag, final, "AC") == "unit_kw"
    flag, final = _kw_sheet("4.000 HP")  # not kW: the check_fail stays queued
    assert flag_filters.filter_cause(flag, final, "AC") is None


def test_current_falls_check_fail_stays_queued() -> None:
    flag = _flag(
        "full_load_current_a",
        "4.2 A @ 208 V / 4.4 A @ 230 V",
        "",
        type_="check_fail",
        cause="other",
        detail="current_falls_as_voltage_rises FAIL as printed",
    )
    final = _final([flag], full_load_current_a="4.2 A @ 208 V / 4.4 A @ 230 V", voltage_v="208/230")
    assert flag_filters.filter_cause(flag, final, "AC") is None


def test_wrong_branch_guard_needs_the_dc_branch_to_pass() -> None:
    flag = _flag("efficiency_full_load_pct", "78.6", "", type_="check_fail", cause="other")
    ok = _final(
        [flag], rated_power_hp="1", voltage_v="90", full_load_current_a="10", efficiency_full_load_pct="83"
    )  # 745.7 / (90*10*0.83) = 1.00: DC branch passes
    # no AC-only check fails on these values, so even a passing DC branch leaves the flag queued
    assert flag_filters.filter_cause(flag, ok, "DC") is None
    cd1803r = _final(
        [flag],
        rated_power_hp="3",
        voltage_v="180",
        full_load_current_a="14.1",
        efficiency_full_load_pct="78.6",
    )  # ratio 1.121: the DC branch itself fails
    assert flag_filters.filter_cause(flag, cd1803r, "DC") is None
    assert flag_filters.filter_cause(flag, ok, "AC") is None  # only for a DC final motor type


def test_wrong_branch_needs_a_fail_from_an_ac_only_check(monkeypatch: pytest.MonkeyPatch) -> None:
    detail = "power balance FAIL (AC formula)"
    flag = _flag("efficiency_full_load_pct", "78.6", "", type_="check_fail", cause="other", detail=detail)
    final = _final([flag], rated_power_hp="1", voltage_v="90", full_load_current_a="10")
    shared = {"AC": {"efficiency_range": "FAIL"}, "DC": {"efficiency_range": "PASS"}}
    monkeypatch.setattr(flag_filters, "_checks", lambda values, motor_type: shared[motor_type])
    assert flag_filters.filter_cause(flag, final, "DC") is None  # a shared check failed: stays queued
    ac_only = {"AC": {"power_balance": "FAIL"}, "DC": {"efficiency_range": "PASS"}}
    monkeypatch.setattr(flag_filters, "_checks", lambda values, motor_type: ac_only[motor_type])
    assert flag_filters.filter_cause(flag, final, "DC") == "wrong_branch"
    # review: the AC-only fail must be the one Ember's flag is about (poles "0" fails poles_value on every DC)
    speed = _flag(
        "rated_speed_rpm", "2500", "", type_="check_fail", cause="other", detail="max speed too high"
    )
    assert flag_filters.filter_cause(speed, _final([speed]), "DC") is None
    falls = _flag("full_load_current_a", "4.2/4.4", "", type_="check_fail", detail="current falls FAIL")
    assert flag_filters.filter_cause(falls, _final([falls]), "DC") is None
