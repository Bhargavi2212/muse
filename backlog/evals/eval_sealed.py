"""`backlog eval-sealed --run <full_run_id>`: score the full run's saved outputs on the 200 sealed keys, once.

CLAUDE.md §2.5, TRD §7, spec U9, plan review §A Q2/Q3. In order, before the key file is read:
1. refuse if eval/sealed.lock exists (scored once, never re-done);
2. verify the SHA-256 of SEALED_KEYS and eval/eval_codes.json against eval/SEALS.md (SealViolation);
3. the run must be a `full-*` run of corpus baldor, prompt = the frozen tag (commands.FROZEN_TAG), whose
   commits have the files frozen at that tag including the scorer (plan Q3), and it must contain all 200
   sealed codes.
Then: score with the Phase 1 strict scorer ($0, no API call); error sheets count as all-missing and are
listed; write eval/sealed_results.md and eval/sealed.lock. The scored value of a field is what Ember read
(sheets.final_json), never a reviewer's later edit; the commits that made and re-derived the run are shown.
"""

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backlog import config, intake, score
from backlog.commands import FROZEN_FILES_SEALED, FROZEN_TAG, check_frozen
from backlog.errors import ConfigError, SealViolation
from backlog.evals import report
from backlog.register import product_key, register_catalog
from backlog.store import Store, describe_commits

SEALS = "eval/SEALS.md"
CODES = "eval/eval_codes.json"
KEYS_NAME = "eval/eval_keys_200.json"  # the row in SEALS.md for the sealed key file
RESULTS = "eval/sealed_results.md"
LOCK = "eval/sealed.lock"
DEV_ACCURACY = 0.969  # agent-v4 on the 26 dev sheets, 3 runs (eval/dev_variance_agent-v4.md)
GAP_TO_REPORT = 0.03  # spec §7: sealed differs from dev by more than 3 points → say so


def sealed_hash(repo: Path, name: str) -> str:
    """The SHA-256 SEALS.md records for `name` (a table row starting with `| \\`name\\``)."""
    rows = [
        ln for ln in (repo / SEALS).read_text(encoding="utf-8").splitlines() if ln.startswith(f"| `{name}`")
    ]
    found = re.findall(r"`([0-9a-f]{64})`", rows[0]) if len(rows) == 1 else []
    if len(found) != 1:
        raise SealViolation(f"{SEALS} has no single hash for {name}")
    return str(found[0])


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_preconditions(
    settings: config.Settings, store: Store, run_id: str
) -> tuple[dict[str, Any], list[str]]:
    """Everything eval-sealed refuses on, before the key file is opened. Returns (run row, sealed codes)."""
    repo = settings.repo_root
    if (repo / LOCK).exists():
        raise SealViolation(f"{LOCK} exists: the sealed eval was already scored and is never re-done")
    if (repo / RESULTS).exists():  # results without a lock: a scoring that didn't finish; a person decides
        raise SealViolation(f"{RESULTS} exists without {LOCK}: inspect it before anything is scored again")
    for path, name in ((settings.sealed_keys, KEYS_NAME), (repo / CODES, CODES)):
        if not path.is_file():
            raise SealViolation(f"{path} not found")
        if _sha(path) != sealed_hash(repo, name):
            raise SealViolation(f"{path} does not match its seal in {SEALS}")
    run = store.run(run_id)
    if run is None:
        raise ConfigError(f"no run {run_id} in the store")
    if not run_id.startswith("full-") or run["corpus"] != "baldor":
        raise SealViolation(f"{run_id} is not a full baldor run (TRD §7)")
    if run["prompt_version"] != FROZEN_TAG:
        raise SealViolation(f"{run_id} used prompt {run['prompt_version']}, not {FROZEN_TAG}")
    if run["status"] != "done":
        raise SealViolation(f"{run_id} is {run['status']}, not done: finish the run (or resume it) first")
    record = json.loads(run["commits"] or "{}")
    used = {run["commit_hash"], *record.get("ember", {}), (record.get("rederived") or {}).get("commit")}
    for commit in sorted(c for c in used if c):  # every commit that called Ember or derived the results
        check_frozen(repo, FROZEN_FILES_SEALED, ref=commit)  # prompt, tools, physics, intake, scorer
    codes = json.loads((repo / CODES).read_text(encoding="utf-8"))
    by_code: dict[str, list[dict[str, Any]]] = {}
    for s in store.sheets(run_id):
        by_code.setdefault(register_catalog(s["catalog_file"]), []).append(s)
    missing = sorted(c for c in codes if register_catalog(c) not in by_code)
    if missing:
        raise SealViolation(f"{run_id} is missing {len(missing)} sealed motors, e.g. {missing[:5]}")
    twice = sorted(c for c in codes if len(by_code[register_catalog(c)]) > 1)
    if twice:
        raise SealViolation(f"{run_id} has more than one sheet for sealed motors {twice[:5]}")
    unfinished = sorted(
        c for c in codes if by_code[register_catalog(c)][0]["status"] not in ("done", "error")
    )
    if unfinished:
        raise SealViolation(f"{len(unfinished)} sealed motors were not finished, e.g. {unfinished[:5]}")
    if len(set(codes)) != len(codes):
        raise SealViolation(f"{CODES} lists a code twice")
    return run, list(codes)


def committed_keys_after_lock(repo: Path) -> tuple[str, dict[str, Any], list[str]]:
    """The committed copy eval/eval_keys_200.json + the codes, for `backlog baseline` (Phase 4 U5; Bhargavi
    option (b), Nov 30: every read of the sealed keys stays in this module). Only after eval/sealed.lock;
    both files must match their seals; never opens SEALED_KEYS. Returns (locked run id, keys by catalog,
    codes)."""
    if not (repo / LOCK).is_file():
        raise SealViolation(f"{LOCK} doesn't exist: the sealed keys aren't scored (or public) yet")
    for name in (KEYS_NAME, CODES):
        if _sha(repo / name) != sealed_hash(repo, name):
            raise SealViolation(f"{name} does not match its seal in {SEALS}")
    locked = str(json.loads((repo / LOCK).read_text(encoding="utf-8")).get("run_id", ""))
    keys = json.loads((repo / KEYS_NAME).read_text(encoding="utf-8"))
    codes = json.loads((repo / CODES).read_text(encoding="utf-8"))
    return locked, {register_catalog(k): v for k, v in keys.items()}, list(codes)


def ember_values(sheet: dict[str, Any]) -> dict[str, str]:
    """What Ember read for each of the 15 fields (sheets.final_json); "" for an error sheet (all-missing)."""
    final = json.loads(sheet["final_json"]) if sheet["final_json"] else {}
    fields = final.get("fields", {})
    return {f: str((fields.get(f) or {}).get("value", "")) for f in score.FIELDS}


def score_run(settings: config.Settings, store: Store, run_id: str, codes: list[str]) -> list[dict[str, Any]]:
    """Score every sealed sheet of the run (the key file is read here, after all checks)."""
    keys = json.loads(settings.sealed_keys.read_text(encoding="utf-8"))
    wanted = {register_catalog(c) for c in codes}
    by_catalog = {register_catalog(k): v for k, v in keys.items()}
    out = []
    for s in store.sheets(run_id):
        cat = register_catalog(s["catalog_file"])
        if cat not in wanted:
            continue
        product = by_catalog[cat]
        key = product_key(product)
        unknown = [  # as score.load_key: labels that are present but not in KEY_MAP
            str(a["text"])
            for a in product.get("attributes", [])
            if a.get("text") and a["text"] not in score.KEY_MAP
        ]
        pred = ember_values(s)
        scored = score.score_sheet(pred, key, intake.plain_text(Path(s["path"])), unknown_key_labels=unknown)
        out.append({"sheet": s, "score": scored})
    return out


def run(settings: config.Settings, run_id: str) -> tuple[Path, Path]:
    """The eval-sealed command: check, score once, write eval/sealed_results.md and eval/sealed.lock."""
    store = Store.open(settings.store_path, readonly=True)
    try:
        run_row, codes = check_preconditions(settings, store, run_id)
        scored = score_run(settings, store, run_id, codes)
        if len(scored) != len(codes):
            raise SealViolation(f"scored {len(scored)} sheets for {len(codes)} sealed motors")
        text = results_markdown(store, run_row, scored)
    finally:
        store.close()
    repo = settings.repo_root
    (repo / RESULTS).write_text(text, encoding="utf-8")
    lock = {
        "run_id": run_id,
        "commit": run_row["commit_hash"],
        "prompt_version": run_row["prompt_version"],
        "sealed_keys_sha256": _sha(settings.sealed_keys),
        "eval_codes_sha256": _sha(repo / CODES),
        "results_sha256": _sha(repo / RESULTS),
        "scored_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (repo / LOCK).write_text(json.dumps(lock, indent=1) + "\n", encoding="utf-8")
    return repo / RESULTS, repo / LOCK


def _record(item: dict[str, Any]) -> report.SheetRecord:
    s, sc = item["sheet"], item["score"]
    usage = {
        "input_tokens": s["input_tokens"] or 0,
        "cached_tokens": s["cached_tokens"] or 0,
        "reasoning_tokens": s["reasoning_tokens"] or 0,
    }
    return report.SheetRecord(
        code=s["catalog_file"],
        status=s["status"],
        final=None,
        error=s["error"],
        tool_calls=[],
        cost_usd=float(s["cost_usd"] or 0),
        seconds=float(s["seconds"] or 0),
        turns=int(s["turns"] or 0),
        usage=usage,
        scores=[(r.field, r.result, r.result_mapped) for r in sc.rows],
        unknown_key_labels=sc.unknown_key_labels,
    )


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def results_markdown(store: Store, run_row: dict[str, Any], scored: list[dict[str, Any]]) -> str:
    """eval/sealed_results.md (spec U9): overall, per field, AC vs DC, per sheet, errors, agent stats."""
    records = [_record(i) for i in scored]
    s = report.summarise(records)
    lines = [
        f"# Sealed eval: {len(records)} sealed motors, scored once",
        "",
        f"Run `{run_row['id']}` · commit `{run_row['commit_hash']}` · prompt {run_row['prompt_version']} · "
        f"strict scorer (TRD §7). Keys sealed Nov 26 (eval/SEALS.md); scored from the full run's saved "
        "outputs (Ember's answers), no new Ember calls. Error sheets count as all-missing.",
        "",
        f"Commits: {describe_commits(run_row)}.",
        "",
        "## Overall",
        "| sheets | fields scored | correct | missing | wrong | accuracy | +enclosure mapping |",
        "|---|---|---|---|---|---|---|",
        f"| {s.sheets} | {s.fields_scored} | {s.correct} | {s.missing} | {s.wrong} | {_pct(s.accuracy)} "
        f"(+{s.doc_vs_db} doc≠DB, +{s.extra_in_doc} extra-but-printed) | {_pct(s.mapped_accuracy)} |",
        "",
    ]
    gap = s.accuracy - DEV_ACCURACY
    if abs(gap) > GAP_TO_REPORT:
        lines += [
            f"Sealed accuracy differs from the dev set ({_pct(DEV_ACCURACY)}, agent-v4, 3 runs, "
            f"eval/dev_variance_agent-v4.md) by {100 * gap:+.1f} points. "
            "Reported as it is; no tuning after the seal (spec §7).",
            "",
        ]
    lines += ["## Per field", "| field | correct | scored | accuracy |", "|---|---|---|---|"]
    per_field: dict[str, Counter[str]] = {}
    for r in records:
        for field, label, _ in r.scores:
            per_field.setdefault(field, Counter())[label] += 1
    for field in score.FIELDS:
        c = per_field.get(field, Counter())
        n = sum(c.values())
        lines.append(f"| {field} | {c['ok']} | {n} | {_pct(c['ok'] / n) if n else '-'} |")
    lines += [
        "",
        "## AC vs DC (final motor type)",
        "| motor type | sheets | fields scored | accuracy |",
        "|---|---|---|---|",
    ]
    for mt in ("AC", "DC", "unknown"):
        group = [_record(i) for i in scored if (i["sheet"]["motor_type"] or "unknown") == mt]
        if group:
            g = report.summarise(group)
            lines.append(f"| {mt} | {g.sheets} | {g.fields_scored} | {_pct(g.accuracy)} |")
    errors = [i["sheet"] for i in scored if i["sheet"]["status"] != "done"]
    lines += ["", f"## Error sheets ({len(errors)}, scored all-missing)"]
    lines += [f"- {e['catalog_file']}: {e['error']}" for e in errors] or ["- none"]
    lines += [
        "",
        "## Per sheet",
        "| catalog | status | key fields | correct | unscored fields | unknown key labels |",
        "|---|---|---|---|---|---|",
    ]
    for i in scored:
        sc = i["score"]
        ok = sum(r.result == "ok" for r in sc.rows)
        lines.append(
            f"| {i['sheet']['catalog_file']} | {i['sheet']['status']} | {sc.n_key_fields} | {ok} | "
            f"{', '.join(sc.unscored_fields)} | {', '.join(sc.unknown_key_labels)} |"
        )
    ids = [i["sheet"]["id"] for i in scored]
    marks = ", ".join("?" for _ in ids) or "NULL"
    flags = store.conn.execute(
        f"SELECT type, cause, COUNT(*) FROM flags WHERE sheet_id IN ({marks}) GROUP BY 1, 2 ORDER BY 1, 2",
        ids,
    ).fetchall()
    calls = store.conn.execute(
        f"SELECT COUNT(*) FROM tool_calls WHERE sheet_id IN ({marks})", ids
    ).fetchone()[0]
    lines += [
        "",
        "## Agent on these sheets",
        f"- cost ${sum(r.cost_usd for r in records):.4f} "
        f"(${s.avg_cost:.5f}/sheet), cached input {_pct(s.cached_share)}",
        f"- tool calls {calls} ({calls / max(len(ids), 1):.1f}/sheet)",
        "- flags by type and cause:",
    ]
    lines += [f"  - {f[0]} / {f[1]}: {f[2]}" for f in flags]
    return "\n".join(lines) + "\n"
