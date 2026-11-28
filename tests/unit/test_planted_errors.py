"""GATES round 6 / Nov 28 §7: planted errors caught by the physics check, reproduced exactly.

Mutations are the ones in research/phase0/planted_errors.py. Base = the dev drafts with no FAIL/REVIEW (23);
a mutation that raises or leaves the draft unchanged isn't counted
(current swap: 16 drafts with >=2 currents).
"""

import copy
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from backlog.physics import _groups, physics_check

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "dev_drafts.json"
DRAFTS: dict[str, dict[str, Any]] = json.loads(FIXTURE.read_text(encoding="utf-8"))["drafts"]

Mutation = Callable[[dict[str, Any]], None]
MUTATIONS: dict[str, tuple[Mutation, tuple[int, int]]] = {
    "sync speed copied as rated speed": (
        lambda d: d.update(
            rated_speed_rpm=str(
                round(120 * _groups(d["frequency_hz"])[0][0] / _groups(d["number_of_poles"])[0][0])
            )
        ),
        (23, 23),
    ),
    "currents for 230/460 V swapped": (
        lambda d: d.update(
            full_load_current_a=" / ".join(
                reversed(re.split(r"\s*/\s*", d["full_load_current_a"].split("//")[0]))
            )
        ),
        (14, 16),
    ),
    "kW typed as HP (x0.746)": (
        lambda d: d.update(rated_power_hp=str(round(_groups(d["rated_power_hp"])[0][0] * 0.746, 2))),
        (21, 23),
    ),
    "efficiency digit slip = min(99.9, eff + 9)": (
        lambda d: d.update(
            efficiency_full_load_pct=str(min(99.9, _groups(d["efficiency_full_load_pct"])[0][0] + 9))
        ),
        (10, 23),
    ),
    "current x10 (decimal lost)": (
        lambda d: d.update(
            full_load_current_a=" / ".join(str(x * 10) for x in _groups(d["full_load_current_a"])[0])
        ),
        (21, 23),
    ),
    "PF and efficiency swapped": (
        lambda d: d.update(
            power_factor_pct=d["efficiency_full_load_pct"], efficiency_full_load_pct=d["power_factor_pct"]
        ),
        (0, 23),
    ),
}


def _caught(d: dict[str, Any]) -> bool:
    return any(r["result"] in ("FAIL", "REVIEW") for r in physics_check(d, "AC"))


BASE = [d for d in DRAFTS.values() if not _caught(d)]


def test_base_is_23_drafts() -> None:
    assert len(BASE) == 23


@pytest.mark.parametrize(("name", "mutation", "expected"), [(n, m, e) for n, (m, e) in MUTATIONS.items()])
def test_planted_error_rate(name: str, mutation: Mutation, expected: tuple[int, int]) -> None:
    hit = n = 0
    for draft in BASE:
        mutated = copy.deepcopy(draft)
        try:
            mutation(mutated)
        except Exception:  # same rule as research/phase0/planted_errors.py: not applicable to this draft
            continue
        if mutated == draft:
            continue
        n += 1
        hit += _caught(mutated)
    assert (hit, n) == expected, name
