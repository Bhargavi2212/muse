"""baseline-xvendor (Phase 4 U5 order: after U6's eval, with the sealed cross-vendor keys): the template
parser vs the agent on the keyed cross-vendor sheets, same keys and sealed rules; only after the lock."""

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path

import pytest

from backlog import config
from backlog.errors import ConfigError, SealViolation
from backlog.evals import baseline_xvendor as bx
from backlog.evals import xvendor_score as xs
from backlog.store import Store
from tests.conftest import write_text_pdf
from tests.integration.test_xvendor_eval import RUN
from tests.integration.test_xvendor_eval import ws as ws


@pytest.fixture
def scored(ws: config.Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[config.Settings]:
    """Real PDFs behind the run's sheets (A1 prints a Baldor-style 'Frame | 1' row), then eval-xvendor."""
    monkeypatch.setattr(bx, "check_parser", lambda repo, at: None)  # git: as check_scoring_code
    store = Store.open(ws.store_path)
    for name in ("A1", "B2", "UNKEYED"):
        pdf = write_text_pdf(tmp_path / f"{name}.pdf", [f"CUSTOMER INFORMATION PACKET {name}\nFrame | 1"])
        sha = hashlib.sha256(pdf.read_bytes()).hexdigest()
        store.conn.execute(
            "UPDATE sheets SET path = ?, sha256 = ? WHERE catalog_file = ?", (str(pdf), sha, name)
        )
    store.conn.commit()
    store.close()
    xs.run(ws, RUN)
    yield ws


def test_refused_before_the_cross_vendor_lock(ws: config.Settings) -> None:
    with pytest.raises(SealViolation, match="run `backlog eval-xvendor` first"):
        bx.score_run(ws, RUN)


def test_both_readers_scored_with_the_sealed_rules(scored: config.Settings) -> None:
    items = bx.score_run(scored, RUN)
    agent = bx._totals(items, "agent")
    lock = json.loads((scored.repo_root / xs.LOCK).read_text(encoding="utf-8"))
    assert (agent["ok"], agent.total()) == (15, 30) and lock["run_id"] == RUN  # = eval-xvendor's headline
    assert items[0]["baseline"]["frame"] == "1" and items[0]["baseline_labels"]["frame"] == "ok"
    results = bx.write(scored, RUN, items)
    out = results.read_text(encoding="utf-8")
    assert "It was not adapted to these layouts." in out and "| contradictions found | 0 |" in out
    assert "| all keyed sheets | 2 | agent | **14/29 (48.3%)** | 30 | 15 | 14 | 1 | 0 | 50.0% | 1/1 |" in out
    sheet = json.loads((scored.repo_root / bx.OUT_DIR / "weg__A1.json").read_text(encoding="utf-8"))
    assert sheet["fields"]["frame"] == {"key": "1", "baseline": "1", "baseline_verdict": "ok", "agent": "999",
                                        "agent_verdict": "wrong"}  # fmt: skip


def test_another_run_or_a_changed_pdf_is_refused(scored: config.Settings) -> None:
    with pytest.raises(ConfigError, match="is not the run"):
        bx.score_run(scored, "xvendor-other")
    store = Store.open(scored.store_path)
    store.conn.execute("UPDATE sheets SET sha256 = ? WHERE catalog_file = 'A1'", ("0" * 64,))
    store.conn.commit()
    store.close()
    with pytest.raises(ConfigError, match=r"PDF differs .* \['A1'\]"):
        bx.score_run(scored, RUN)


def test_a_key_changed_after_the_lock_is_refused(scored: config.Settings) -> None:
    key = scored.repo_root / "eval" / "xvendor" / "keys" / "weg__A1.json"
    key.write_bytes(key.read_bytes() + b" ")
    with pytest.raises(SealViolation):
        bx.score_run(scored, RUN)


def test_the_baseline_totals_and_printed_split(scored: config.Settings) -> None:
    items = bx.score_run(scored, RUN)
    base = bx._totals(items, "baseline")
    # only frame ("Frame | 1") is found, on A1 and B2; B2's not-printed field is ok blank
    assert (base["ok"], base["missing"], base.total()) == (3, 27, 30)
    assert bx._split(items, "baseline") == ("2/29 (6.9%)", "1/1")


def test_check_parser_on_a_real_repo(tmp_path: Path) -> None:
    import subprocess

    from backlog.errors import SealViolation as Seal

    repo = tmp_path / "g"
    for rel in (bx.PARSER, bx.INTAKE):
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text("v1\n", encoding="utf-8")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run([*git, "init", "-q"], cwd=repo, check=True)
    subprocess.run([*git, "add", "."], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-q", "-m", "seal"], cwd=repo, check=True)
    sealed_at = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True
    ).stdout.strip()
    bx.check_parser(repo, sealed_at)
    (repo / bx.INTAKE).write_text("v2\n", encoding="utf-8")
    subprocess.run([*git, "commit", "-q", "-am", "intake changed"], cwd=repo, check=True)
    with pytest.raises(Seal, match="changed since the seal commit"):
        bx.check_parser(repo, sealed_at)
    with pytest.raises(ConfigError, match="git diff against the seal commit failed"):
        bx.check_parser(repo, "0" * 40)
