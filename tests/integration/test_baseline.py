# ruff: noqa: F811  (the `ws` fixture is imported from test_cli and requested by name)
"""`backlog baseline` (Phase 4 U5): template parser vs agent on dev + sealed, same keys and scorer, $0;
hash check against the stored sheets; sealed keys only from the committed, seal-checked file after the
lock."""

import hashlib
import json
from pathlib import Path

import pytest

from backlog import config
from backlog.errors import ConfigError, SealViolation
from backlog.evals import eval_baseline
from backlog.store import Store
from tests.conftest import write_text_pdf
from tests.integration.test_cli import _cli, ws  # noqa: F401 (the workspace fixture)

DEV_RUN = "eval-dev-x"
FULL = "full-abc1234"
PAGE = "CUSTOMER INFORMATION PACKET | {code} - 5HP\nFrame | 213T | Type | AC\nEnclosure | {enc}\n"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dev(ws: config.Settings) -> None:
    """The 2 dev sheets print Frame 213T (the key's value); the agent's saved answer got AAA1's wrong."""
    for code in ("AAA1", "ZZZ9"):
        pdf = write_text_pdf(ws.dev_dir / f"{code}.pdf", [PAGE.format(code=code, enc="TEFC")])
        frame = "215T" if code == "AAA1" else "213T"
        saved = {"code": code, "sha256": _sha(pdf), "status": "done", "final": {
            "fields": {"catalog_number": {"value": code, "page": 1}, "frame": {"value": frame, "page": 1}},
            "flags": [{"type": "contradiction"}, {"type": "image_read"}]}}  # fmt: skip
        out = ws.runs_dir / DEV_RUN / f"{code}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(saved), encoding="utf-8")


def _sealed(ws: config.Settings) -> None:
    """A full run + the committed sealed keys for BBB2 (eval_codes.json), sealed, after the lock."""
    assert _cli("run", "--corpus", "baldor", "--yes").exit_code == 0
    repo = ws.repo_root
    keys = {"BBB2": {"attributes": [{"text": "Frame", "values": [{"text": "213T"}]}]}}
    (repo / "eval" / "eval_keys_200.json").write_text(json.dumps(keys), encoding="utf-8")
    seals = "".join(
        f"| `{n}` | `{_sha(repo / n)}` |\n" for n in ("eval/eval_keys_200.json", "eval/eval_codes.json")
    )
    (repo / "eval" / "SEALS.md").write_text(seals, encoding="utf-8")
    (repo / "eval" / "sealed.lock").write_text(json.dumps({"run_id": FULL}), encoding="utf-8")
    store = Store.open(ws.store_path)
    path = Path(store.conn.execute("SELECT path FROM sheets WHERE catalog_file = 'BBB2'").fetchone()[0])
    write_text_pdf(path, [PAGE.format(code="BBB2", enc="XPFC")])  # the sheet as stored: same bytes, same hash
    store.conn.execute("UPDATE sheets SET sha256 = ? WHERE catalog_file = 'BBB2'", (_sha(path),))
    store.conn.commit()
    store.close()


def test_baseline_scores_both_readers_and_writes_per_sheet_files(ws: config.Settings) -> None:
    _dev(ws)
    _sealed(ws)
    result = _cli("baseline", "--dev-run", DEV_RUN, "--sealed-run", FULL)
    assert result.exit_code == 0, result.output
    assert "dev: 2 sheets | baseline 4/4 (100.0%) | agent 3/4 (75.0%)" in result.output
    assert "sealed: 1 sheets" in result.output
    aaa1 = json.loads((ws.repo_root / "eval" / "baseline" / "AAA1.json").read_text(encoding="utf-8"))
    assert aaa1["fields"]["frame"] == {
        "baseline": "213T", "baseline_verdict": "ok", "agent": "215T", "agent_verdict": "wrong",
    }  # fmt: skip
    assert aaa1["baseline_flags"] == {"contradiction": 0, "image_read": 0, "judgement": 0}
    assert aaa1["agent_flags"] == {"contradiction": 1, "image_read": 1, "judgement": 0}
    assert aaa1["pdf_sha256"] == _sha(ws.dev_dir / "AAA1.pdf")
    md = (ws.repo_root / "eval" / "baseline_results.md").read_text(encoding="utf-8")
    assert "| dev | contradictions found | 0 | 2 |" in md and "## Per field (sealed)" in md


def test_a_pdf_that_differs_from_the_stored_sheet_stops_it(ws: config.Settings) -> None:
    _dev(ws)
    write_text_pdf(ws.dev_dir / "ZZZ9.pdf", ["CUSTOMER INFORMATION PACKET | ZZZ9 - a new revision"])
    with pytest.raises(ConfigError, match=r"PDF differs .* \['ZZZ9'\]: stop and ask"):
        eval_baseline.score_dev(ws, DEV_RUN)
    assert not (ws.repo_root / "eval" / "baseline").exists()  # nothing written


def test_sealed_keys_only_after_the_lock_and_only_as_sealed(ws: config.Settings) -> None:
    _sealed(ws)
    store = Store.open(ws.store_path, readonly=True)
    lock = ws.repo_root / "eval" / "sealed.lock"
    lock.unlink()
    with pytest.raises(SealViolation, match=r"sealed\.lock"):
        eval_baseline.score_sealed(ws, store, FULL)
    lock.write_text(json.dumps({"run_id": FULL}), encoding="utf-8")
    keys = ws.repo_root / "eval" / "eval_keys_200.json"
    keys.write_text(keys.read_text(encoding="utf-8") + " ", encoding="utf-8")  # one byte off
    with pytest.raises(SealViolation, match="does not match its seal"):
        eval_baseline.score_sealed(ws, store, FULL)
    store.close()


def test_agent_side_scores_exactly_as_eval_sealed(ws: config.Settings) -> None:
    """The agent's labels here equal eval-sealed's own scoring of the same run and keys."""
    from backlog.evals import eval_sealed

    _sealed(ws)
    ws.sealed_keys.parent.mkdir(parents=True, exist_ok=True)  # eval-sealed's copy, for this comparison only
    ws.sealed_keys.write_bytes((ws.repo_root / "eval" / "eval_keys_200.json").read_bytes())
    store = Store.open(ws.store_path, readonly=True)
    ours = eval_baseline.score_sealed(ws, store, FULL)
    theirs = eval_sealed.score_run(ws, store, FULL, ["BBB2"])
    store.close()
    assert [i.agent_labels for i in ours] == [{r.field: r.result for r in t["score"].rows} for t in theirs]


def test_sealed_needs_the_locked_run_and_unchanged_pdfs_and_writes_nothing_on_failure(
    ws: config.Settings,
) -> None:
    _dev(ws)
    _sealed(ws)
    assert not ws.sealed_keys.exists()  # the baseline never needs SEALED_KEYS itself
    lock = ws.repo_root / "eval" / "sealed.lock"
    lock.write_text(json.dumps({"run_id": "full-other"}), encoding="utf-8")
    result = _cli("baseline", "--dev-run", DEV_RUN, "--sealed-run", FULL)
    assert result.exit_code != 0 and "is not the run" in result.output
    lock.write_text(json.dumps({"run_id": FULL}), encoding="utf-8")
    store = Store.open(ws.store_path)
    path = Path(store.conn.execute("SELECT path FROM sheets WHERE catalog_file = 'BBB2'").fetchone()[0])
    store.close()
    write_text_pdf(path, ["CUSTOMER INFORMATION PACKET | BBB2 - another revision"])
    result = _cli("baseline", "--dev-run", DEV_RUN, "--sealed-run", FULL)
    assert result.exit_code != 0 and "PDF differs" in result.output and "BBB2" in result.output
    assert not (ws.repo_root / "eval" / "baseline").exists()  # dev scored fine; nothing written
    assert not (ws.repo_root / "eval" / "baseline_results.md").exists()


def test_a_dev_run_is_labelled_by_its_verified_prompt_version(tmp_path: Path) -> None:
    import subprocess

    from backlog import commands

    repo = tmp_path / "g"
    (repo / "backlog").mkdir(parents=True)

    def git(*args: str) -> str:
        done = subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)
        return done.stdout.strip()

    git("init", "-q")
    for k, v in (("user.email", "t@example.invalid"), ("user.name", "t"), ("commit.gpgsign", "false"),
                 ("tag.gpgsign", "false")):  # fmt: skip
        git("config", k, v)
    for f in commands.AGENT_CODE:
        (repo / f).write_text('PROMPT_VERSION = "agent-v9"\n' if f.endswith("config.py") else "x = 1\n")
    git("add", ".")
    git("commit", "-q", "-m", "frozen")
    git("tag", "agent-v9")
    (repo / "docs.md").write_text("notes\n")
    git("add", ".")
    git("commit", "-q", "-m", "an eval commit, same code")
    same = git("rev-parse", "--short=7", "HEAD")
    assert commands.agent_run_label(repo, f"eval-dev-{same}")[0] == "agent-v9, one run"
    (repo / "backlog" / "prompt.py").write_text("x = 2\n")
    git("add", ".")
    git("commit", "-q", "-m", "prompt changed without a new version")
    changed = git("rev-parse", "--short=7", "HEAD")
    label, why = commands.agent_run_label(repo, f"eval-dev-{changed}")
    assert label == "prompt version not verified" and "backlog/prompt.py" in why
