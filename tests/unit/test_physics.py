"""04-TRD §2.2 physics check: Phase 0 false-alarm case, DC branch, unknown motor type (Phase 1 spec U4)."""

import json
from pathlib import Path
from typing import Any

import pytest

from backlog.physics import physics_check

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "dev_drafts.json"
DRAFTS: dict[str, dict[str, Any]] = json.loads(FIXTURE.read_text(encoding="utf-8"))["drafts"]
PM_MOTORS = {"CFSSP5M3615T-E-G", "ECS100T2H5EF4", "ECS101M0H1DC4"}


def _results(checks: list[Any], outcome: str) -> list[Any]:
    return [c for c in checks if c["result"] == outcome]


def test_fixture_has_the_26_dev_drafts() -> None:
    assert len(DRAFTS) == 26


def test_dev_drafts_as_ac_give_0_fail_and_exactly_the_3_pm_reviews() -> None:
    """GATES round 6: 0 false FAILs on 26 correct drafts; REVIEW = the 3 permanent-magnet motors."""
    fails, reviews = [], []
    for code, draft in DRAFTS.items():
        checks = physics_check(draft, "AC")
        fails += [(code, c["check"]) for c in _results(checks, "FAIL")]
        reviews += [code for _ in _results(checks, "REVIEW")]
    assert fails == []
    assert sorted(reviews) == sorted(PM_MOTORS)  # exactly 3 REVIEW results, one per PM motor


def _dc(**over: str) -> dict[str, str]:
    base = {
        "rated_power_hp": "1",
        "voltage_v": "90",
        "full_load_current_a": "10",
        "efficiency_full_load_pct": "82.9",
        "rated_speed_rpm": "1800",
        "phase": "",
        "service_factor": "1.0",
        "insulation_class": "F",
    }
    return {**base, **over}


def _by_check(checks: list[Any], name: str) -> list[Any]:
    return [c for c in checks if c["check"] == name]


def test_dc_power_balance_pass() -> None:
    (pb,) = _by_check(physics_check(_dc(), "DC"), "power_balance")
    assert pb["result"] == "PASS" and "ratio 1.00" in pb["detail"]


def test_dc_power_balance_fail_at_double_current() -> None:
    (pb,) = _by_check(physics_check(_dc(full_load_current_a="20"), "DC"), "power_balance")
    assert pb["result"] == "FAIL"


def test_dc_power_balance_skip_without_efficiency() -> None:
    (pb,) = _by_check(physics_check(_dc(efficiency_full_load_pct=""), "DC"), "power_balance")
    assert pb["result"] == "SKIP"


def test_dc_has_no_ac_only_checks_and_never_reviews_1800_rpm() -> None:
    checks = physics_check(_dc(frequency_hz="60", number_of_poles="4", power_factor_pct="80"), "DC")
    names = {c["check"] for c in checks}
    assert not names & {
        "rated_speed_vs_synchronous",
        "power_factor_range",
        "poles_value",
        "frequency_value",
    }
    assert not _results(checks, "REVIEW")
    assert {"efficiency_range", "service_factor_value", "insulation_class_value"} <= names


def test_dc_shared_ranges_still_fail() -> None:
    checks = physics_check(_dc(insulation_class="Z", service_factor="2.0"), "DC")
    assert {c["check"] for c in _results(checks, "FAIL")} == {
        "insulation_class_value",
        "service_factor_value",
    }


def test_unknown_turns_ac_only_fails_into_skip() -> None:
    draft = dict(DRAFTS["AEM3783-4"], rated_speed_rpm="900")  # doesn't fit 4 poles at 60 Hz
    assert _by_check(physics_check(draft, "AC"), "rated_speed_vs_synchronous")[0]["result"] == "FAIL"
    (sync,) = _by_check(physics_check(draft, "unknown"), "rated_speed_vs_synchronous")
    assert sync == {"check": "rated_speed_vs_synchronous", "result": "SKIP", "detail": "motor type unknown"}


def test_unknown_keeps_reviews_and_shared_fails() -> None:
    review = physics_check(DRAFTS["ECS100T2H5EF4"], "unknown")
    assert _by_check(review, "rated_speed_vs_synchronous")[0]["result"] == "REVIEW"
    shared = physics_check(dict(DRAFTS["AEM3783-4"], insulation_class="Z"), "unknown")
    assert _by_check(shared, "insulation_class_value")[0]["result"] == "FAIL"


def test_unknown_equals_ac_when_nothing_fails() -> None:
    draft = DRAFTS["AEM3783-4"]
    assert physics_check(draft, "unknown") == physics_check(draft, "AC")


def test_bad_motor_type_is_rejected() -> None:
    with pytest.raises(ValueError, match="motor_type"):
        physics_check(DRAFTS["AEM3783-4"], "ac")  # type: ignore[arg-type]


def test_ranges_read_percent_even_when_power_balance_is_skipped() -> None:
    """Deliberate fix of a Phase 0 bug: there, efficiency/PF became fractions only inside the power-balance
    block, so a sheet without PF got 'efficiency 9370.0% (expected 50-99%)' FAIL.
    It never happened on the 26 dev drafts."""
    draft = dict(DRAFTS["AEM3783-4"], power_factor_pct="")
    checks = physics_check(draft, "AC")
    assert _by_check(checks, "power_balance")[0]["result"] == "SKIP"
    (eff,) = _by_check(checks, "efficiency_range")
    assert eff["result"] == "PASS" and eff["detail"] == "89.5% (expected 50-99%)"
    no_eff = dict(DRAFTS["AEM3783-4"], efficiency_full_load_pct="")
    assert _by_check(physics_check(no_eff, "AC"), "power_factor_range")[0]["result"] == "PASS"


def test_dc_keeps_current_falls_as_voltage_rises() -> None:
    """TRD §2.2 excludes only sync speed, PF, poles and frequency for DC."""
    ok = physics_check(_dc(voltage_v="90/180", full_load_current_a="10/5"), "DC")
    assert _by_check(ok, "current_falls_as_voltage_rises")[0]["result"] == "PASS"
    bad = physics_check(_dc(voltage_v="90/180", full_load_current_a="5/10"), "DC")
    assert _by_check(bad, "current_falls_as_voltage_rises")[0]["result"] == "FAIL"


def test_unknown_keeps_a_current_check_fail() -> None:
    """current_falls_as_voltage_rises holds for AC and DC, so it is not AC-only: its FAIL stays."""
    draft = dict(DRAFTS["AEM3783-4"], voltage_v="230/460", full_load_current_a="4/8")
    assert _by_check(physics_check(draft, "unknown"), "current_falls_as_voltage_rises")[0]["result"] == "FAIL"
