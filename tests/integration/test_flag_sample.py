"""Flag-precision sample (Phase 4 U7, TRD §7): 30 flags, seed 20261128, every queued-type flag of the run
that isn't `info`, any status; recorded once; marked by hand; precision with a Wilson interval, per type and
type · cause."""

import csv
import json
import random
from pathlib import Path

import pytest

from backlog.errors import ConfigError
from backlog.evals import flag_sample as fs
from backlog.store import Store
from tests.unit.test_store import _run, _sheet, _store

RUN = "r1"
CHECK = {"checks": [{"check": "power_balance", "result": "FAIL", "detail": "ratio 1.12"},
                    {"check": "poles_vs_speed", "result": "PASS", "detail": "ok"}]}  # fmt: skip


def _insert(store: Store, sid: int, type_: str, cause: str, status: str, source: str = "ember") -> None:
    store.conn.execute(
        "INSERT INTO flags (sheet_id, field, type, cause, detail, chosen_value, chosen_page, other_value,"
        " other_page, source, status) VALUES (?, 'frame', ?, ?, 'Ember says', 'A', 2, 'B', 5, ?, ?)",
        (sid, type_, cause, source, status),
    )


def _flags(store: Store) -> list[int]:
    """Run r1: 45 queued flags on 3 sheets (cause `other` under all three types) + info flags of a filter
    cause and of register_partial; run r2: 10 more queued flags that must never be drawn for r1."""
    _run(store)
    sheets = [_sheet(store, sha=c * 64, catalog=f"S{c}") for c in "abc"]
    store.conn.execute(
        "INSERT INTO tool_calls (sheet_id, turn, tool, args, result, note, ms)"
        " VALUES (?, 0, 'run_physics_check', '{}', ?, '', 1)",
        (sheets[1], json.dumps(CHECK)),
    )
    for i in range(45):
        type_, cause = [("contradiction", "perf_header_enclosure"), ("contradiction", "other"),
                        ("check_fail", "other"), ("register_mismatch", "other")][i % 4]  # fmt: skip
        _insert(
            store, sheets[i % 3], type_, cause, "open", "code" if type_ == "register_mismatch" else "ember"
        )
    for _ in range(5):
        _insert(store, sheets[0], "contradiction", "rounding", "info")  # a flag filter
        _insert(store, sheets[0], "register_mismatch", "register_partial", "info", "code")  # agrees with it
    _run(store, "r2")
    other = _sheet(store, run_id="r2", sha="d" * 64, catalog="SD")
    for _ in range(10):
        _insert(store, other, "contradiction", "other", "open")
    store.conn.commit()
    return [
        int(r[0])
        for r in store.conn.execute(
            "SELECT f.id FROM flags f JOIN sheets s ON s.id = f.sheet_id WHERE s.run_id = 'r1'"
            " AND f.status != 'info' ORDER BY f.id"
        )
    ]


def _write(
    path: Path, marked: list[dict[str, str]], *, bom: bool = False, extra: tuple[str, ...] = ()
) -> None:
    with path.open("w", encoding="utf-8-sig" if bom else "utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=(*fs.COLUMNS, *extra))
        writer.writeheader()
        writer.writerows(marked)


def _drawn(tmp_path: Path) -> tuple[Store, Path, list[dict[str, str]]]:
    store = _store(tmp_path)
    _flags(store)
    repo = tmp_path / "repo"
    (repo / "eval").mkdir(parents=True)
    assert fs.write_sample(repo, store, RUN, "abc1234") == (45, 30)
    with (repo / fs.CSV_NAME).open(encoding="utf-8", newline="") as fh:
        return store, repo, list(csv.DictReader(fh))


def test_the_pool_and_draw_follow_trd_and_ignore_resolving(tmp_path: Path) -> None:
    store = _store(tmp_path)
    queued = _flags(store)
    assert fs.pool(store, RUN) == queued  # not run r2's, not the info flags (filter or register_partial)
    first = fs.draw(fs.pool(store, RUN))
    assert first == sorted(random.Random(20261128).sample(sorted(queued), 30))  # TRD §7, simple random
    store.resolve_flags([first[0]], "accept")  # a reviewer resolves a sampled flag
    assert fs.draw(fs.pool(store, RUN)) == first  # any status counts: the draw doesn't move


def test_the_draw_is_recorded_with_the_whole_pool(tmp_path: Path) -> None:
    store, repo, sample = _drawn(tmp_path)
    record = json.loads((repo / fs.DRAW_NAME).read_text(encoding="utf-8"))
    assert record["pool_ids"] == fs.pool(store, RUN) and record["pool_sha256"] == fs.pool_sha(
        record["pool_ids"]
    )
    assert record["sample_ids"] == [int(r["flag_id"]) for r in sample] and record["commit"] == "abc1234"
    with pytest.raises(ConfigError, match="drawn once"):
        fs.write_sample(repo, store, RUN, "abc1234")  # the CSV holds the marks: never redrawn over them
    checked = [r for r in sample if r["type"] == "check_fail" and r["catalog"] == "Sb"]
    assert checked and checked[0]["sheet_checks_not_passed"] == "power_balance FAIL: ratio 1.12"
    assert all(r["sheet_checks_not_passed"] == "" for r in sample if r["type"] != "check_fail")
    md = (repo / fs.MD_NAME).read_text(encoding="utf-8")
    assert record["pool_sha256"] in md and "The unit is the flag" in md
    assert all(f"**{t}**: y if" in md for t in fs.REAL_MEANS) and "A (p2)" in md and "B (p5)" in md


def test_score_per_type_and_cause_with_an_interval_and_never_over_a_changed_sample(tmp_path: Path) -> None:
    _, repo, marked = _drawn(tmp_path)
    path = repo / fs.CSV_NAME
    assert fs.write_score(repo, RUN) == (0, 0, 30)
    assert "**Precision (real): no flag marked yet.**" in (repo / fs.RESULTS_NAME).read_text(encoding="utf-8")
    for i, row in enumerate(marked):  # contradictions real, the rest not; 2 left unmarked
        row["real"] = "" if i >= 28 else ("y" if row["type"] == "contradiction" else "n")
    _write(path, marked, bom=True)  # Excel's "CSV UTF-8" adds a byte-order mark
    real, n, sampled = fs.write_score(repo, RUN)
    assert (n, sampled) == (28, 30) and real == sum(1 for r in marked[:28] if r["type"] == "contradiction")
    low, high = fs.wilson(real, n)
    out = (repo / fs.RESULTS_NAME).read_text(encoding="utf-8")
    assert (
        f"**Precision (real): {real} of 28 marked flags are real ({real / 28:.0%}; Wilson 95% interval" in out
    )
    assert (
        f"{low:.0%} to {high:.0%})**" in out
        and "2 flags not marked yet: this is not the final number." in out
    )
    assert "| contradiction · other |" in out and "| check_fail · other |" in out  # `other` not pooled
    assert "(too few to read alone)" in out
    with pytest.raises(ConfigError, match="drawn from r1, not r2"):
        fs.write_score(repo, "r2")
    _write(path, marked[:-1])  # a row deleted in Excel
    with pytest.raises(ConfigError, match="rows added, removed or changed"):
        fs.write_score(repo, RUN)
    marked[0]["real"] = "maybe"
    _write(path, marked)
    with pytest.raises(ConfigError, match="must be y or n"):
        fs.write_score(repo, RUN)
    path.write_text("n;flag_id;real\n1;2;y\n", encoding="utf-8")  # a semicolon locale
    with pytest.raises(ConfigError, match="save it as CSV UTF-8"):
        fs.write_score(repo, RUN)


def test_wilson_interval() -> None:
    low, high = fs.wilson(27, 30)
    assert (round(low, 3), round(high, 3)) == (0.744, 0.965)
    assert fs.wilson(30, 30)[1] == 1.0 and fs.wilson(0, 0) == (0.0, 1.0)


def test_worth_review_human_check_and_the_measured_finding(tmp_path: Path) -> None:
    """The marking columns (Dec 1): worth_review scored like real; human_check reported as agreement; the
    printed_zero / OPEN finding counted from the store."""
    store, repo, marked = _drawn(tmp_path)
    store.conn.execute("UPDATE flags SET cause = 'printed_zero' WHERE id = (SELECT MIN(id) FROM flags)")
    store.conn.execute(
        "UPDATE flags SET field = 'enclosure', chosen_value = 'OPEN', other_value = 'TEFC'"
        " WHERE id = (SELECT MIN(id) + 1 FROM flags)"
    )
    store.conn.commit()
    for i, row in enumerate(marked):
        row["real"] = "y" if i < 20 else "n"
        row["worth_review"] = "y" if i < 8 else "n"
        row["human_check"] = {4: "y", 5: "y", 6: "n"}.get(i, "")
    _write(path := repo / fs.CSV_NAME, marked, extra=fs.MARK_COLUMNS)
    finding = fs.finding_text(store, RUN)
    assert (
        "1 printed_zero flags and 1 enclosure flags with OPEN" in finding
        and "1 set OPEN against a" in finding
    )
    assert fs.write_score(repo, RUN, finding) == (20, 30, 30)
    out = (repo / fs.RESULTS_NAME).read_text(encoding="utf-8")
    assert (
        "**Worth review: 8 of 30 marked flags are worth a planner's review (27%; Wilson 95% interval" in out
    )
    assert "**Bhargavi checked 3 of 30 herself** (rows 5, 6, 7, 8, 29, seed 20261201): agreed on 2/3." in out
    assert "## Finding (not a rule change)" in out and "two Claude agents" in out
    marked[0]["worth_review"] = "maybe"
    _write(path, marked, extra=fs.MARK_COLUMNS)
    with pytest.raises(ConfigError, match="`worth_review` must be y or n"):
        fs.write_score(repo, RUN)
