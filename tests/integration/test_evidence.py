"""Evidence (Phase 4 U8; 02 §4.6, TRD §3): built from committed files only; every number in a line appears in
one of the files it cites; a missing or changed source fails the build instead of showing a stale number."""

import re
import shutil
from pathlib import Path

import pytest

from backlog import config, evidence
from backlog.errors import ConfigError

REPO = Path(__file__).parents[2]
NUMBER = re.compile(r"\d+/\d+|\d+(?:,\d{3})*(?:\.\d+)?%?")


def _sources_text(paths: list[str]) -> str:
    return "\n".join((REPO / p).read_text(encoding="utf-8") for p in paths)


def test_every_number_comes_from_a_cited_source() -> None:
    out = evidence.build(REPO)
    assert {s.id for s in out.sections} >= {"sealed", "precision", "f12", "baseline", "xvendor", "limits"}
    for section in out.sections:
        for item in section.items:
            assert item.sources and all((REPO / p).is_file() for p in item.sources)
            if all(p.endswith(".md") for p in item.sources):  # JSON sources are summed (flags by type)
                text = _sources_text(item.sources)
                value = re.sub(r"https?://\S+", "", item.value)  # a link: its commit comes from the source
                missing = [n for n in NUMBER.findall(value) if n not in text]
                assert not missing, (section.id, item.value, missing)
        for table in section.tables:
            assert (REPO / table.source).is_file() and table.rows
    assert all(len(s.sha256) == 64 for s in out.sources)


def test_the_honest_limits_carry_the_agreed_lines() -> None:
    limits = next(s for s in evidence.build(REPO).sections if s.id == "limits")
    text = " ".join(i.value for i in limits.items)
    assert "On other vendors Ember read the values correctly but flagged 0 of 4 sheet contradictions" in text
    baseline = next(s for s in evidence.build(REPO).sections if s.id == "baseline")
    assert baseline.items[0].value.startswith("A regex can copy Baldor's own layout (95.8% vs 96.9% on dev);")
    xv = next(s for s in evidence.build(REPO).sections if s.id == "xvendor")
    assert "on 50 sheets keyed by two independent agents" in xv.items[0].value
    assert "96.1" not in " ".join(i.value for i in xv.items)  # no comparison with the Baldor sealed number


def _copy(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    for path in {s.path for s in evidence.build(REPO).sources}:
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / path, repo / path)
    return repo


def test_a_missing_or_changed_source_fails_the_build(tmp_path: Path) -> None:
    repo = _copy(tmp_path)
    evidence.build(repo)  # the copied sources are enough
    xv = repo / evidence.XV
    xv.write_text(
        xv.read_text(encoding="utf-8").replace("Strict accuracy on the keyed", "Accuracy on"), "utf-8"
    )
    with pytest.raises(ConfigError, match="no longer matches"):
        evidence.build(repo)
    (repo / evidence.SEALED).unlink()
    with pytest.raises(ConfigError, match=r"sealed_results\.md is missing"):
        evidence.build(repo)


def test_get_evidence(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from backlog.api.app import create_app

    settings = config.load_settings(env_file=tmp_path / ".env", environ={}, repo_root=REPO)
    body = TestClient(create_app(settings), base_url="http://127.0.0.1").get("/evidence").json()
    assert body["repo_url"] == evidence.REPO_URL and body["sections"][0]["id"] == "sealed"


def test_the_replay_copy_is_current() -> None:
    """web/public/replay/evidence.json is what `backlog evidence-export` writes now (re-run it after any
    eval file changes)."""
    committed = (REPO / "web/public/replay/evidence.json").read_text(encoding="utf-8")
    assert committed == evidence.build(REPO).model_dump_json(indent=1) + "\n"


def test_the_plain_sentences_numbers_come_from_the_sources() -> None:
    """PHASE-4-plain-language §5: every number in the four sentences is copied from a committed file."""
    p = evidence.build(REPO).plain
    sealed = _sources_text([evidence.SEALED])
    assert f"| {p.sealed_motors} | {p.sealed_scored} | {p.sealed_correct} |" in sealed
    assert f"{p.sealed_pct}%" in sealed and p.sealed_per100 == p.sealed_correct * 100 // p.sealed_scored
    assert re.search(
        rf"^\| sealed \|[^\n]*\| baseline \|[^\n]*\| {re.escape(p.sealed_baseline_pct)}% \|$",
        _sources_text([evidence.BASELINE]),
        re.MULTILINE,
    )
    xv = _sources_text([evidence.BASELINE_XV])
    agent = re.search(r"\| all keyed sheets \| (\d+) \| agent \| \*\*(\d+)/(\d+) ", xv)
    base = re.search(r"\| all keyed sheets \| \d+ \| baseline \| \*\*(\d+)/(\d+) ", xv)
    assert agent and base and int(agent[1]) == p.xv_sheets
    assert p.xv_printed_per100 == int(agent[2]) * 100 // int(agent[3])  # Ember's: rounded down
    assert p.xv_baseline_printed_per100 == round(int(base[1]) * 100 / int(base[2]))  # the parser's: nearest
    prec = _sources_text([evidence.PRECISION])
    assert f"{p.precision_real} of {p.precision_n} marked flags are real" in prec
    assert f"{p.precision_worth} of {p.precision_n} marked flags are worth" in prec
    assert f"checked {p.human_checked} of {p.precision_n} herself" in prec
    assert f"agreed on {p.human_agreed}/{p.human_checked}" in prec
    cost = _sources_text([evidence.COST])
    assert f"${p.full_run_usd}" in cost and f"${p.per_1000_usd} per 1,000" in cost
    contra = _sources_text([evidence.XV_CONTRA])
    assert f"Ember flagged {p.xv_contradictions_flagged} of the {p.xv_contradictions_found}" in contra
    teco = re.search(r"TECO submittals: (\d+) of (\d+) ran", _sources_text([evidence.XV]))
    assert teco and p.teco_unread == int(teco[2]) - int(teco[1])
