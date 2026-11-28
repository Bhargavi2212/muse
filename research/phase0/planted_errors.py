"""Phase 0: planted-error test for the physics check (NOT product code). Free, no API calls.
Reconstructed Nov 28 from the inline run of Nov 27 (GATES round 6); reproduces all 6 rates.
Base set = the 26 textv3 drafts minus any draft where the check already returns FAIL or REVIEW (3 PM motors) -> 23.
A mutation that raises or leaves the draft unchanged is not counted (current swap: only drafts with >=2 currents -> 16).
Usage: python planted_errors.py
"""
import json, copy, re
from agent_phase0 import physics_check, _groups
from run_phase0 import skus, RUNS

def caught(d): return any(r["result"] in ("FAIL", "REVIEW") for r in physics_check(d))
MUTATIONS = {
    "sync speed copied as rated speed": lambda d: d.update(rated_speed_rpm=str(round(120 * _groups(d["frequency_hz"])[0][0] / _groups(d["number_of_poles"])[0][0]))),
    "currents for 230/460 V swapped": lambda d: d.update(full_load_current_a=" / ".join(reversed(re.split(r"\s*/\s*", d["full_load_current_a"].split("//")[0])))),
    "kW typed as HP (x0.746)": lambda d: d.update(rated_power_hp=str(round(_groups(d["rated_power_hp"])[0][0] * 0.746, 2))),
    "efficiency digit slip = min(99.9, eff + 9)": lambda d: d.update(efficiency_full_load_pct=str(min(99.9, _groups(d["efficiency_full_load_pct"])[0][0] + 9))),
    "current x10 (decimal lost)": lambda d: d.update(full_load_current_a=" / ".join(str(x * 10) for x in _groups(d["full_load_current_a"])[0])),
    "PF and efficiency swapped": lambda d: d.update(power_factor_pct=d["efficiency_full_load_pct"], efficiency_full_load_pct=d["power_factor_pct"]),
}
if __name__ == "__main__":
    base = []
    for _, code, _ in skus(True):
        d = json.loads(json.loads((RUNS / f"{code}__textv3__minimal.json").read_text())["text"])
        if not caught(d): base.append(d)
    print("base drafts (no FAIL/REVIEW):", len(base))
    for name, f in MUTATIONS.items():
        n = hit = 0
        for d in base:
            m = copy.deepcopy(d)
            try: f(m)
            except Exception: continue
            if m == d: continue
            n += 1; hit += caught(m)
        print(f"{name:45s} caught {hit}/{n}")
