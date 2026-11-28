"""Engineering checks on draft motor values (04-TRD §2.2), called by Ember through `run_physics_check`.

AC checks: ported from research/phase0/agent_phase0.py (measured: 0 FAIL / 3 REVIEW on the 26 dev drafts;
planted-error rates in GATES round 6), same order and detail strings, with one change recorded in GATES
(Nov 28, U4 note) and TRD §2.2: efficiency and PF are always read as fractions before the range checks
(Phase 0 converted them only inside the power-balance block: a sheet with no PF got a false "9370.0%" FAIL).
DC branch (TRD §2.2): power balance HP·745.7 / (V·I·η) on the first voltage/current pair; current falls as
voltage rises; efficiency, SF and insulation ranges; no synchronous-speed, PF, poles or frequency checks.
unknown (Phase 1 plan Q1): the AC checks run and any AC-only FAIL becomes SKIP "motor type unknown";
REVIEW stays for Ember to decide. REVIEW = code can't decide (e.g. a permanent-magnet motor at sync speed).
"""

import math
import re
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
UNKNOWN_DETAIL = "motor type unknown"

# Checks that only make sense for an AC motor (TRD §2.2 DC exclusions + the AC power-balance formula).
AC_ONLY_CHECKS = frozenset(
    {"rated_speed_vs_synchronous", "power_balance", "power_factor_range", "poles_value", "frequency_value"}
)
MOTOR_TYPES: tuple[MotorType, ...] = ("AC", "DC", "unknown")

NUMX = re.compile(r"\d*\.\d+|\d+")

Groups = list[list[float]]


def _groups(s: object) -> Groups:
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


def _fraction(value: float | None) -> float | None:
    """Percent or fraction -> fraction (0.78 and 78 both mean 78%)."""
    if value is None:
        return None
    return value / 100 if value > 1 else value


def _result(check: str, result: CheckOutcome, detail: str) -> CheckResult:
    return {"check": check, "result": result, "detail": detail}


def _pass_fail(check: str, ok: bool, detail: str) -> CheckResult:
    return _result(check, "PASS" if ok else "FAIL", detail)


def _in(value: float, bounds: tuple[float, float]) -> bool:
    return bounds[0] <= value <= bounds[1]


def _sync_speed_checks(freqs: list[float], poles: list[float], speeds: list[float]) -> list[CheckResult]:
    """Rated speed must sit just below a synchronous speed 120f/p (any of the pole counts)."""
    name = "rated_speed_vs_synchronous"
    if not (freqs and poles and speeds):
        return [_result(name, "SKIP", "need frequency, poles and speed")]
    res = []
    syncs = sorted({120 * f / p for f in freqs for p in poles if p})
    for s in speeds:
        if any(abs(s - y) < SYNC_TOLERANCE_RPM for y in syncs):
            res.append(
                _result(
                    name,
                    "REVIEW",
                    f"{s:g} rpm equals synchronous speed 120*f/poles. "
                    "Correct for permanent-magnet / synchronous motors; "
                    "for an induction motor it usually means the synchronous speed was copied instead of "
                    "the rated full-load speed. Decide from the motor type printed on the sheet.",
                )
            )
        elif any(MIN_SPEED_FRACTION * y <= s < y for y in syncs):
            y = min(y for y in syncs if MIN_SPEED_FRACTION * y <= s < y)
            res.append(_pass_fail(name, True, f"{s:g} rpm, slip {100 * (y - s) / y:.1f}% below {y:g}"))
        else:
            res.append(
                _pass_fail(
                    name,
                    False,
                    f"{s:g} rpm does not fit {'/'.join(f'{p:g}' for p in poles)} poles at "
                    f"{'/'.join(f'{f:g}' for f in freqs)} Hz "
                    f"(synchronous {', '.join(f'{y:g}' for y in syncs)})",
                )
            )
    return res


def _ac_power_balance(
    hp: Groups, volts: Groups, amps: Groups, eff: float | None, pf: float | None, phase: float
) -> list[CheckResult]:
    """Output HP vs (√3 or 1)·V·I·PF·η on the first rating group (efficiency/PF are at the main rating)."""
    if not (hp and volts and amps and eff and pf):
        return [_result("power_balance", "SKIP", "need power, voltage, current, efficiency and power factor")]
    eff_f, pf_f = _fraction(eff) or 0.0, _fraction(pf) or 0.0
    v0, i0 = volts[0], amps[0]
    if len(v0) != len(i0):
        return [
            _result("power_balance", "SKIP", f"{len(v0)} voltages but {len(i0)} currents; cannot pair them")
        ]
    res = []
    for v, i in zip(v0, i0, strict=True):
        pin = (math.sqrt(3) if phase == 3 else 1) * v * i * pf_f * eff_f
        ratio = hp[0][0] * W_PER_HP / pin if pin else 0
        res.append(
            _pass_fail(
                "power_balance",
                _in(ratio, POWER_BALANCE_RANGE),
                f"{hp[0][0]:g} HP = {hp[0][0] * W_PER_HP:.0f} W out vs "
                f"{'sqrt3*' if phase == 3 else ''}{v:g} V*{i:g} A"
                f"*PF {pf_f:.2f}*eff {eff_f:.3f} = {pin:.0f} W "
                f"(ratio {ratio:.2f}, expected 0.88-1.12)",
            )
        )
    return res


def _current_checks(volts: Groups, amps: Groups) -> list[CheckResult]:
    """Current must fall as voltage rises, within each frequency group (AC and DC)."""
    res = []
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
    return res


def _efficiency_check(eff: float | None) -> list[CheckResult]:
    if not eff:
        return []
    return [_pass_fail("efficiency_range", _in(eff, EFFICIENCY_RANGE), f"{eff * 100:.1f}% (expected 50-99%)")]


def _sf_and_insulation_checks(d: dict[str, str]) -> list[CheckResult]:
    res = []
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


def _ac_checks(d: dict[str, str]) -> list[CheckResult]:
    """Phase 0 order: sync speed, power balance, current vs voltage, eff, PF, SF, insulation, poles, Hz."""
    freqs = [f for g in _groups(d.get("frequency_hz")) for f in g]
    poles = [p for g in _groups(d.get("number_of_poles")) for p in g]  # two-speed motors: '4/8'
    speeds = [s for g in _groups(d.get("rated_speed_rpm")) for s in g]
    hp, volts, amps = (
        _groups(d.get("rated_power_hp")),
        _groups(d.get("voltage_v")),
        _groups(d.get("full_load_current_a")),
    )
    eff, pf = _first(d.get("efficiency_full_load_pct")), _first(d.get("power_factor_pct"))
    res = _sync_speed_checks(freqs, poles, speeds)
    res += _ac_power_balance(hp, volts, amps, eff, pf, _first(d.get("phase")) or 3)
    res += _current_checks(volts, amps)
    res += _efficiency_check(_fraction(eff))
    pf_f = _fraction(pf)
    if pf_f:
        res.append(
            _pass_fail(
                "power_factor_range", _in(pf_f, POWER_FACTOR_RANGE), f"{pf_f * 100:.0f}% (expected 30-100%)"
            )
        )
    res += _sf_and_insulation_checks(d)
    res += [_pass_fail("poles_value", p in POLE_COUNTS, f"{p:g} (expected even, 2-12)") for p in poles]
    res += [
        _pass_fail("frequency_value", f in FREQUENCIES_HZ, f"{f:g} Hz (expected 50 or 60)") for f in freqs
    ]
    return res


def _dc_checks(d: dict[str, str]) -> list[CheckResult]:
    """DC branch (TRD §2.2): power balance, current vs voltage, then efficiency / SF / insulation ranges."""
    volts, amps = _groups(d.get("voltage_v")), _groups(d.get("full_load_current_a"))
    hp, eff = _first(d.get("rated_power_hp")), _fraction(_first(d.get("efficiency_full_load_pct")))
    v, i = (volts[0][0] if volts else None), (amps[0][0] if amps else None)
    if hp and v and i and eff:
        pin = v * i * eff
        ratio = hp * W_PER_HP / pin
        res = [
            _pass_fail(
                "power_balance",
                _in(ratio, POWER_BALANCE_RANGE),
                f"{hp:g} HP = {hp * W_PER_HP:.0f} W out vs "
                f"{v:g} V*{i:g} A*eff {eff:.3f} = {pin:.0f} W "
                f"(ratio {ratio:.2f}, expected 0.88-1.12)",
            )
        ]
    else:
        res = [_result("power_balance", "SKIP", "DC: need power, voltage, current and efficiency")]
    return res + _current_checks(volts, amps) + _efficiency_check(eff) + _sf_and_insulation_checks(d)


def physics_check(fields: dict[str, str], motor_type: MotorType) -> list[CheckResult]:
    """Run the checks for this motor type on Ember's draft strings (multi-ratings like '230/460')."""
    if motor_type not in MOTOR_TYPES:
        raise ValueError(f"motor_type must be one of {MOTOR_TYPES}, got {motor_type!r}")
    if motor_type == "DC":
        return _dc_checks(fields)
    checks = _ac_checks(fields)
    if motor_type == "unknown":
        checks = [
            _result(c["check"], "SKIP", UNKNOWN_DETAIL)
            if c["result"] == "FAIL" and c["check"] in AC_ONLY_CHECKS
            else c
            for c in checks
        ]
    return checks
