"""Engineering checks on draft motor values (04-TRD §2.2), called by Ember through `run_physics_check`.

The AC checks are ported unchanged from research/phase0/agent_phase0.py (measured: 0 FAIL / 3 REVIEW on the
26 dev drafts; planted-error rates in GATES round 6). Added for Phase 1 (spec U4):
- DC branch: power balance HP·745.7 / (V·I·η) on the first voltage/current pair; efficiency, SF and
  insulation ranges; no synchronous-speed, PF, poles, frequency or current-vs-voltage checks.
- unknown: the AC checks run; an AC-only FAIL becomes SKIP ("motor type unknown"); REVIEW stays (Ember
  decides).
One deliberate change from Phase 0: efficiency and PF are always read as fractions before the range checks.
Phase 0 converted them only inside the power-balance block, so a sheet with no PF got a false "9370.0%" FAIL.
REVIEW = code can't decide (e.g. a permanent-magnet motor at synchronous speed).
"""

import math
import re
from collections.abc import Mapping
from itertools import pairwise

from backlog.models import CheckOutcome, CheckResult, MotorType

W_PER_HP = 745.7
SYNC_TOLERANCE_RPM = 0.5  # rated == synchronous within this -> REVIEW
MIN_SPEED_FRACTION = 0.80  # rated speed must be 80-100% of a synchronous speed
POWER_BALANCE_RANGE = (0.88, 1.12)  # output W / electrical input W
EFFICIENCY_RANGE = (0.5, 0.99)
POWER_FACTOR_RANGE = (0.3, 1.0)
SERVICE_FACTOR_RANGE = (1.0, 1.5)
INSULATION_CLASSES = ("A", "B", "F", "H")
POLE_COUNTS = (2, 4, 6, 8, 10, 12)
FREQUENCIES_HZ = (50, 60)

AC_ONLY_CHECKS = frozenset(
    {
        "rated_speed_vs_synchronous",
        "power_balance",
        "current_falls_as_voltage_rises",
        "power_factor_range",
        "poles_value",
        "frequency_value",
    }
)
MOTOR_TYPES: tuple[MotorType, ...] = ("AC", "DC", "unknown")

NUMX = re.compile(r"\d*\.\d+|\d+")

Fields = Mapping[str, object]


def _groups(s: object) -> list[list[float]]:
    """'230/460//190/380' -> [[230,460],[190,380]] ; drops '(...)' and anything after '@'."""
    text = re.sub(r"\([^)]*\)", " ", str(s or ""))
    out = []
    for g in text.split("//"):
        vals: list[float] = []
        for part in re.split(r"[/;]", g):
            vals += [float(x) for x in NUMX.findall(part.split("@")[0].replace(",", ""))]
        if vals:
            out.append(vals)
    return out


def _first(s: object) -> float | None:
    g = _groups(s)
    return g[0][0] if g and g[0] else None


def _result(check: str, result: CheckOutcome, detail: str) -> CheckResult:
    return {"check": check, "result": result, "detail": detail}


def _pass_fail(check: str, ok: bool, detail: str) -> CheckResult:
    return _result(check, "PASS" if ok else "FAIL", detail)


def _in(value: float, bounds: tuple[float, float]) -> bool:
    return bounds[0] <= value <= bounds[1]


def _shared_ranges(d: Fields, eff: float | None) -> list[CheckResult]:
    """Checks that hold for AC and DC alike: efficiency, service factor, insulation class."""
    res = []
    if eff:
        res.append(
            _pass_fail("efficiency_range", _in(eff, EFFICIENCY_RANGE), f"{eff * 100:.1f}% (expected 50-99%)")
        )
    sf = _first(d.get("service_factor"))
    if sf is not None:
        res.append(
            _pass_fail("service_factor_value", _in(sf, SERVICE_FACTOR_RANGE), f"{sf:g} (expected 1.0-1.5)")
        )
    ins = str(d.get("insulation_class") or "").strip().upper()
    if ins:
        res.append(
            _pass_fail(
                "insulation_class_value", ins in INSULATION_CLASSES, f"'{ins}' (expected A, B, F or H)"
            )
        )
    return res


def _fraction(value: float | None) -> float | None:
    """Percent or fraction -> fraction (0.78 and 78 both mean 78%)."""
    if value is None:
        return None
    return value / 100 if value > 1 else value


def _ac_checks(d: Fields) -> list[CheckResult]:
    """Phase 0 physics_check, behaviour unchanged (order of checks and detail strings included)."""
    res: list[CheckResult] = []
    freqs = [f for g in _groups(d.get("frequency_hz")) for f in g]
    poles_all = [p for g in _groups(d.get("number_of_poles")) for p in g]  # two-speed motors: '4/8'
    speeds = [s for g in _groups(d.get("rated_speed_rpm")) for s in g]
    # 1. rated speed must sit just below a synchronous speed 120f/p (any of the pole counts)
    if freqs and poles_all and speeds:
        syncs = sorted({120 * f / p for f in freqs for p in poles_all if p})
        for s in speeds:
            if any(abs(s - y) < SYNC_TOLERANCE_RPM for y in syncs):
                res.append(
                    _result(
                        "rated_speed_vs_synchronous",
                        "REVIEW",
                        f"{s:g} rpm equals synchronous speed 120*f/poles. "
                        "Correct for permanent-magnet / synchronous motors; "
                        "for an induction motor it usually means the synchronous speed was copied instead of "
                        "the rated full-load speed. Decide from the motor type printed on the sheet.",
                    )
                )
            elif any(MIN_SPEED_FRACTION * y <= s < y for y in syncs):
                y = min(y for y in syncs if MIN_SPEED_FRACTION * y <= s < y)
                res.append(
                    _pass_fail(
                        "rated_speed_vs_synchronous",
                        True,
                        f"{s:g} rpm, slip {100 * (y - s) / y:.1f}% below {y:g}",
                    )
                )
            else:
                res.append(
                    _pass_fail(
                        "rated_speed_vs_synchronous",
                        False,
                        f"{s:g} rpm does not fit {'/'.join(f'{p:g}' for p in poles_all)} poles at "
                        f"{'/'.join(f'{f:g}' for f in freqs)} Hz "
                        f"(synchronous {', '.join(f'{y:g}' for y in syncs)})",
                    )
                )
    else:
        res.append(_result("rated_speed_vs_synchronous", "SKIP", "need frequency, poles and speed"))
    # 2. power balance, first rating group only (efficiency / PF are given at the main rating)
    hp, volts, amps = (
        _groups(d.get("rated_power_hp")),
        _groups(d.get("voltage_v")),
        _groups(d.get("full_load_current_a")),
    )
    eff, pf = _first(d.get("efficiency_full_load_pct")), _first(d.get("power_factor_pct"))
    ph = _first(d.get("phase")) or 3
    if hp and volts and amps and eff and pf:
        eff_f, pf_f = _fraction(eff) or 0.0, _fraction(pf) or 0.0
        v0, i0 = volts[0], amps[0]
        if len(v0) != len(i0):
            res.append(
                _result(
                    "power_balance", "SKIP", f"{len(v0)} voltages but {len(i0)} currents; cannot pair them"
                )
            )
        else:
            for v, i in zip(v0, i0, strict=True):
                pin = (math.sqrt(3) if ph == 3 else 1) * v * i * pf_f * eff_f
                ratio = hp[0][0] * W_PER_HP / pin if pin else 0
                res.append(
                    _pass_fail(
                        "power_balance",
                        _in(ratio, POWER_BALANCE_RANGE),
                        f"{hp[0][0]:g} HP = {hp[0][0] * W_PER_HP:.0f} W out vs "
                        f"{'sqrt3*' if ph == 3 else ''}{v:g} V*{i:g} A"
                        f"*PF {pf_f:.2f}*eff {eff_f:.3f} = {pin:.0f} W "
                        f"(ratio {ratio:.2f}, expected 0.88-1.12)",
                    )
                )
    else:
        res.append(
            _result("power_balance", "SKIP", "need power, voltage, current, efficiency and power factor")
        )
    # 3. current must fall as voltage rises (same frequency group)
    for v_group, i_group in zip(volts, amps, strict=False):
        if len(v_group) == len(i_group) and len(v_group) > 1:
            pairs = sorted(zip(v_group, i_group, strict=True))
            res.append(
                _pass_fail(
                    "current_falls_as_voltage_rises",
                    all(b[1] < a[1] for a, b in pairwise(pairs)),
                    ", ".join(f"{a:g} V -> {b:g} A" for a, b in pairs),
                )
            )
    # 4. ranges (efficiency, then PF, then SF / insulation / poles / frequency: Phase 0 order)
    eff_f2, pf_f2 = _fraction(eff), _fraction(pf)
    shared = _shared_ranges(d, eff_f2)
    res += [c for c in shared if c["check"] == "efficiency_range"]
    if pf_f2:
        res.append(
            _pass_fail(
                "power_factor_range", _in(pf_f2, POWER_FACTOR_RANGE), f"{pf_f2 * 100:.0f}% (expected 30-100%)"
            )
        )
    res += [c for c in shared if c["check"] != "efficiency_range"]
    for p in poles_all:
        res.append(_pass_fail("poles_value", p in POLE_COUNTS, f"{p:g} (expected even, 2-12)"))
    for f in freqs:
        res.append(_pass_fail("frequency_value", f in FREQUENCIES_HZ, f"{f:g} Hz (expected 50 or 60)"))
    return res


def _dc_checks(d: Fields) -> list[CheckResult]:
    """DC branch (TRD §2.2): power balance on the first voltage/current pair, then the shared ranges."""
    res: list[CheckResult] = []
    hp, volts, amps = (
        _first(d.get("rated_power_hp")),
        _first(d.get("voltage_v")),
        _first(d.get("full_load_current_a")),
    )
    eff = _fraction(_first(d.get("efficiency_full_load_pct")))
    if hp and volts and amps and eff:
        pin = volts * amps * eff
        ratio = hp * W_PER_HP / pin
        res.append(
            _pass_fail(
                "power_balance",
                _in(ratio, POWER_BALANCE_RANGE),
                f"{hp:g} HP = {hp * W_PER_HP:.0f} W out vs "
                f"{volts:g} V*{amps:g} A*eff {eff:.3f} = {pin:.0f} W "
                f"(ratio {ratio:.2f}, expected 0.88-1.12)",
            )
        )
    else:
        res.append(_result("power_balance", "SKIP", "DC: need power, voltage, current and efficiency"))
    return res + _shared_ranges(d, eff)


def physics_check(fields: Fields, motor_type: MotorType) -> list[CheckResult]:
    """Run the checks for this motor type on Ember's draft strings (multi-ratings like '230/460')."""
    if motor_type not in MOTOR_TYPES:
        raise ValueError(f"motor_type must be one of {MOTOR_TYPES}, got {motor_type!r}")
    if motor_type == "DC":
        return _dc_checks(fields)
    checks = _ac_checks(fields)
    if motor_type == "unknown":
        checks = [
            _result(c["check"], "SKIP", f"motor type unknown; AC check not applied ({c['detail']})")
            if c["result"] == "FAIL" and c["check"] in AC_ONLY_CHECKS
            else c
            for c in checks
        ]
    return checks
