"""phase0-record (Phase 4 U8; Bhargavi Dec 1): eval/ablations.md and eval/physics_tests.md hold no hand-typed
number: every value is copied from its cited source, and the committed files equal a fresh copy."""

import re
from pathlib import Path

from backlog.evals import phase0_record as p0

REPO = Path(__file__).parents[2]


def _rows(text: str) -> list[list[str]]:
    return [[c.strip() for c in ln.split("|")[1:-1]] for ln in text.splitlines() if ln.startswith("| ")]


def test_every_ablation_value_is_in_the_phase0_summary() -> None:
    source = (REPO / p0.SUMMARY).read_text(encoding="utf-8")
    rows = _rows(p0.ablations(REPO))[1:]  # after the header
    assert len(rows) == 11
    for row in rows:
        assert "| " + " | ".join(row[1:]) + " |" in source  # the whole row, verbatim
        assert row[0] == p0.VARIANTS[row[1]]  # the only added column: what run_phase0.py sends
        named = re.sub(r"agent_phase0\.py|agent2|\bv[23]\b", "", row[0])  # file, variant, instruction names
        assert not re.search(r"\d", named), row[0]  # words only: every number comes from summary.md


def test_every_physics_value_is_in_gates() -> None:
    source = (REPO / p0.GATES).read_text(encoding="utf-8")
    text = p0.physics(REPO)
    quoted = next(ln for ln in text.splitlines() if ln.startswith("> "))[2:]
    assert quoted in source
    rates = _rows(text)[1:]
    assert len(rates) == 6 and ["PF/eff swapped", "0/23"] in rates
    assert all(f"{name} {rate}" in quoted for name, rate in rates)


def test_the_committed_copies_are_current() -> None:
    assert (REPO / p0.ABLATIONS).read_text(encoding="utf-8") == p0.ablations(REPO)
    assert (REPO / p0.PHYSICS).read_text(encoding="utf-8") == p0.physics(REPO)
