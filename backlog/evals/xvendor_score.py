"""`backlog eval-xvendor --run <id>`: score the cross-vendor run on the 50 sealed keys, once (Phase 4 U6).

CLAUDE.md §2.5, TRD §7. In order, before a key is scored:
1. refuse if eval/xvendor.lock exists (scored once), or results exist without it;
2. every hash in eval/xvendor/SEALS.md must match the files: the 50 keys (each and concatenated), the
   manifest, the provenance files and both keyers' folders; eval/xvendor/keys/ holds exactly the keyed
   sheets' keys;
3. the scoring code (backlog/evals/eval_xvendor.py: the written scoring rules; backlog/score.py) is unchanged
   since the seal commit;
4. the run is a finished `xvendor` run of the frozen prompt, every commit that called Ember has the frozen
   files (prompt, tools, physics, intake, scorer), each such commit comes after the seal commit, and every
   keyed sheet is in the run once.
Then: score what Ember read (sheets.final_json) with the sealed rules ($0, no API call); write
eval/xvendor_results.md and eval/xvendor.lock. Accuracy only on keyed sheets, per layout; LS Electric servo
cut sheets their own row; unkeyed sheets in a separate table (GATES Nov 30, U2).
"""

import csv
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from backlog import commands, config, corpus, score
from backlog.errors import ConfigError, SealViolation
from backlog.evals import eval_xvendor as xv
from backlog.evals.eval_sealed import ember_values
from backlog.queries import QUEUED_TYPES
from backlog.store import Store, describe_commits

RESULTS = "eval/xvendor_results.md"
LOCK = "eval/xvendor.lock"
SCORING_CODE = ("backlog/evals/eval_xvendor.py", "backlog/score.py")  # the sealed rules + strict scorer
LABELS = ("ok", "missing", "wrong", "extra")
GROUPS = (
    "AutomationDirect cut sheet (brands other than LS)",
    "AutomationDirect cut sheet: LS Electric servo",
    "WEG data sheet",
    "TECO submittal",
    "IronHorse data sheet",
)  # accuracy rows; LS its own row (GATES Nov 30, U2)


def group_of(row: dict[str, str]) -> str:
    """The results row a manifest row belongs to."""
    if row["layout"] == "ad_template":
        return GROUPS[1] if row["brand"] == "LS Electric" else GROUPS[0]
    return {"weg": GROUPS[2], "teco": GROUPS[3], "ironhorse_ds": GROUPS[4]}.get(row["layout"], row["layout"])


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_seal(repo: Path) -> str:
    """Every hash SEALS.md records still matches; returns the 50 keys' concatenated SHA-256."""
    seals = repo / xv.SEALS
    if not seals.is_file():
        raise SealViolation(f"{xv.SEALS.as_posix()} is missing: the keys were never sealed")
    text = seals.read_text(encoding="utf-8")
    names = {xv.key_file_name(r) for r in xv.keyed_rows(repo)}
    keys_dir = repo / xv.KEYS_DIR
    present = {p.name for p in keys_dir.iterdir() if p.is_file()} if keys_dir.is_dir() else set()
    if present != names:
        raise SealViolation(
            f"{xv.KEYS_DIR.as_posix()} holds {len(present)} files, not the {len(names)} keyed sheets' keys"
        )
    files = sorted(keys_dir / n for n in names)
    digest = hashlib.sha256(b"".join(p.read_bytes() for p in files)).hexdigest()
    wanted = [
        f"**SHA-256 of all {len(files)} key files concatenated in file-name order:** `{digest}`",
        f"**SHA-256 of `{xv.MANIFEST.as_posix()}`** (which sheets are keyed, their layout): "
        f"`{_sha(repo / xv.MANIFEST)}`",
        *(f"| `{xv.KEYS_DIR.as_posix()}/{p.name}` | `{_sha(p)}` |" for p in files),
        *(f"| `{n}` | `{h}` |" for n, h in xv.provenance_hashes(repo, names)),
    ]
    broken = [w for w in wanted if w not in text]
    if broken:
        raise SealViolation(f"{len(broken)} hashes don't match {xv.SEALS.as_posix()}, e.g. {broken[0][:120]}")
    return digest


def seal_commit(repo: Path) -> str:
    """The commit that added SEALS.md (the keys were committed and pushed with it)."""
    out = commands._git(repo, "log", "--diff-filter=A", "--format=%H", "--", xv.SEALS.as_posix())
    found = out.stdout.split()
    if out.returncode or len(found) != 1:
        raise SealViolation(f"can't find the one commit that added {xv.SEALS.as_posix()}")
    return found[0]


def check_scoring_code(repo: Path, sealed_at: str) -> None:
    """The scoring rules and the strict scorer at HEAD are the ones sealed."""
    diff = commands._git(repo, "diff", "--quiet", sealed_at, "HEAD", "--", *SCORING_CODE)
    if diff.returncode == 1:
        raise SealViolation(f"{', '.join(SCORING_CODE)} changed since the seal commit {sealed_at[:7]}")
    if diff.returncode:
        raise ConfigError(f"git diff against the seal commit failed: {diff.stderr.strip()}")


def _after_seal(repo: Path, sealed_at: str, commit: str) -> bool:
    return commands._git(repo, "merge-base", "--is-ancestor", sealed_at, commit).returncode == 0


def manifest_rows(repo: Path) -> list[dict[str, str]]:
    with (repo / xv.MANIFEST).open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    for r, name in zip(rows, corpus.xvendor_run_names(rows), strict=True):
        r["run_name"] = name
    return rows


def check_run(settings: config.Settings, store: Store, run_id: str, sealed_at: str) -> dict[str, Any]:
    repo = settings.repo_root
    run = store.run(run_id)
    if run is None:
        raise ConfigError(f"no run {run_id} in the store")
    if run["corpus"] != "xvendor":
        raise SealViolation(f"{run_id} is a {run['corpus']} run, not the cross-vendor corpus")
    if run["prompt_version"] != commands.FROZEN_TAG:
        raise SealViolation(f"{run_id} used prompt {run['prompt_version']}, not {commands.FROZEN_TAG}")
    if run["status"] != "done":
        raise SealViolation(f"{run_id} is {run['status']}, not done: finish the run (or resume it) first")
    record = json.loads(run["commits"] or "{}")
    for commit in sorted({run["commit_hash"], *record.get("ember", {})} - {None, ""}):
        commands.check_frozen(repo, commands.FROZEN_FILES_SEALED, ref=commit)
        if not _after_seal(repo, sealed_at, commit):
            raise SealViolation(f"{run_id} called Ember at {commit}, before the keys were sealed")
    return dict(run)


def score_keyed(repo: Path, store: Store, run_id: str, rows: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Each keyed sheet: its key, what Ember read, and the label of every field."""
    by_name: dict[str, list[dict[str, Any]]] = {}
    for s in store.sheets(run_id):
        by_name.setdefault(s["catalog_file"], []).append(dict(s))
    out = []
    for r in (r for r in rows if r["keyed"] == "y"):
        found = by_name.get(r["run_name"], [])
        if len(found) != 1:
            raise SealViolation(f"{run_id} has {len(found)} sheets for keyed sheet {r['run_name']}")
        sheet = found[0]
        if group_of(r) not in GROUPS:  # every keyed sheet has a row in the per-layout table
            raise ConfigError(
                f"keyed sheet {r['run_name']} has layout {r['layout']}, which no results row covers"
            )
        if sheet["status"] not in ("done", "error"):
            raise SealViolation(f"keyed sheet {r['run_name']} is {sheet['status']}, not finished")
        key = json.loads((repo / xv.KEYS_DIR / xv.key_file_name(r)).read_text(encoding="utf-8"))
        pred = ember_values(sheet)  # an error sheet reads "" everywhere: missing, except not_printed fields
        volts = str(key["fields"]["voltage_v"].get("value", ""))
        labels = {f: xv.match(f, key["fields"][f], pred[f], key_voltage=volts) for f in score.FIELDS}
        out.append({"row": r, "sheet": sheet, "key": key, "pred": pred, "labels": labels})
    return out


def run(settings: config.Settings, run_id: str) -> tuple[Path, Path]:
    """The eval-xvendor command: check, score once, write eval/xvendor_results.md and eval/xvendor.lock."""
    repo = settings.repo_root
    commands.require_clean(repo)  # the scoring code compared with the seal commit is HEAD's: no local edits
    if (repo / LOCK).exists():
        raise SealViolation(f"{LOCK} exists: the cross-vendor eval was already scored and is never re-done")
    if (repo / RESULTS).exists():
        raise SealViolation(f"{RESULTS} exists without {LOCK}: inspect it before anything is scored again")
    digest = verify_seal(repo)
    sealed_at = seal_commit(repo)
    check_scoring_code(repo, sealed_at)
    store = Store.open(settings.store_path, readonly=True)
    try:
        run_row = check_run(settings, store, run_id, sealed_at)
        rows = manifest_rows(repo)
        scored = score_keyed(repo, store, run_id, rows)
        text = results_markdown(store, run_row, rows, scored, sealed_at)
    finally:
        store.close()
    (repo / RESULTS).write_text(text, encoding="utf-8")
    lock = {
        "run_id": run_id,
        "commit": run_row["commit_hash"],
        "prompt_version": run_row["prompt_version"],
        "seal_commit": sealed_at,
        "keys_sha256": digest,
        "manifest_sha256": _sha(repo / xv.MANIFEST),
        "results_sha256": _sha(repo / RESULTS),
        "scored_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (repo / LOCK).write_text(json.dumps(lock, indent=1) + "\n", encoding="utf-8")
    return repo / RESULTS, repo / LOCK


def _pct(n: int, d: int) -> str:
    return f"{100 * n / d:.1f}%" if d else "-"


def _counts(items: list[dict[str, Any]]) -> Counter[str]:
    c: Counter[str] = Counter()
    for i in items:
        c.update(v for v in i["labels"].values() if v is not None)
    return c


def _split(items: list[dict[str, Any]]) -> tuple[str, str]:
    """Correct/scored on printed fields and on fields the key marks not printed (blank expected, rule 2)."""
    printed, blank = Counter[bool](), Counter[bool]()
    for i in items:
        for f, v in i["labels"].items():
            if v is not None:
                (blank if i["key"]["fields"][f].get("not_printed") is True else printed)[v == "ok"] += 1
    return (f"{printed[True]}/{printed.total()} ({_pct(printed[True], printed.total())})",
            f"{blank[True]}/{blank.total()}")  # fmt: skip


def _flag_counts(store: Store, ids: list[int]) -> Counter[str]:
    if not ids:
        return Counter()
    marks = ", ".join("?" for _ in ids)
    rows = store.conn.execute(
        f"SELECT type, COUNT(*) FROM flags WHERE sheet_id IN ({marks}) AND status != 'info' GROUP BY 1", ids
    ).fetchall()
    return Counter({str(t): int(n) for t, n in rows if t in QUEUED_TYPES})


def _tools(store: Store, ids: list[int]) -> Counter[str]:
    if not ids:
        return Counter()
    marks = ", ".join("?" for _ in ids)
    rows = store.conn.execute(
        f"SELECT tool, COUNT(*) FROM tool_calls WHERE sheet_id IN ({marks}) GROUP BY 1", ids
    ).fetchall()
    return Counter({str(t): int(n) for t, n in rows})


def _flags_text(c: Counter[str]) -> str:
    return ", ".join(f"{t} {c[t]}" for t in QUEUED_TYPES if c[t]) or "0"


def results_markdown(
    store: Store,
    run_row: dict[str, Any],
    rows: list[dict[str, str]],
    scored: list[dict[str, Any]],
    sealed_at: str,
) -> str:
    """eval/xvendor_results.md: keyed accuracy per layout and per field; unkeyed sheets apart; errors."""
    sheets = {s["catalog_file"]: dict(s) for s in store.sheets(run_row["id"])}
    total = _counts(scored)
    n_total = sum(total.values())
    lines = [
        f"# Cross-vendor eval: {len(scored)} keyed sheets, scored once",
        "",
        f"Run `{run_row['id']}` · commit `{run_row['commit_hash']}` · prompt {run_row['prompt_version']} · "
        f"keys sealed in commit `{sealed_at[:7]}` (eval/xvendor/SEALS.md); every Ember call of the run is "
        "at or after that commit (checked); that the push to GitHub came before the run is recorded in "
        "docs/GATES.md, not checked here. Scored from the run's saved outputs (what Ember read), no new "
        "Ember calls, with the scoring rules written in SEALS.md before the run and the Phase 0 strict "
        "scorer. An error sheet reads blank everywhere: its fields count as missing, except fields the key "
        "marks not printed, where blank is correct (scoring rule 2).",
        "",
        f"Commits: {describe_commits(run_row)}.",
        "",
        f"Keys: {xv.PROVENANCE}",
        "",
        f"**Strict accuracy on the keyed sheets: {total['ok']} of {n_total} fields "
        f"({_pct(total['ok'], n_total)})**; missing {total['missing']}, wrong {total['wrong']}, "
        f"extra values {total['extra']} (Ember gave a value the key doesn't have, counted as not correct). "
        f"Printed fields: {_split(scored)[0]} correct; fields the key marks not printed (Ember must leave "
        f"them blank): {_split(scored)[1]} correct.",
        "",
        "## Keyed sheets per layout",
        "| layout | sheets | fields scored | correct | missing | wrong | extra | accuracy | printed fields "
        "| not printed (blank expected) | cost/sheet | page-image calls | queued flags |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name in GROUPS:
        group = [i for i in scored if group_of(i["row"]) == name]
        if not group:
            continue
        c = _counts(group)
        n = sum(c.values())
        ids = [i["sheet"]["id"] for i in group]
        cost = sum(float(i["sheet"]["cost_usd"] or 0) for i in group) / len(group)
        lines.append(
            f"| {name} | {len(group)} | {n} | {c['ok']} | {c['missing']} | {c['wrong']} | {c['extra']} | "
            f"{_pct(c['ok'], n)} | {_split(group)[0]} | {_split(group)[1]} | ${cost:.5f} | "
            f"{_tools(store, ids)['get_page_image']} | {_flags_text(_flag_counts(store, ids))} |"
        )
    brands = sorted({i["row"]["brand"] for i in scored if i["row"]["layout"] == "ad_template"})
    lines += ["", "AutomationDirect cut sheets by brand (too few per brand to read alone):", ""]
    for b in brands:
        group = [i for i in scored if i["row"]["layout"] == "ad_template" and i["row"]["brand"] == b]
        c = _counts(group)
        lines.append(f"- {b} ({len(group)} keyed): {c['ok']} of {c.total()} ({_pct(c['ok'], c.total())})")
    lines += [
        "",
        "## Keyed sheets per field",
        "| field | correct | scored | missing | wrong | extra | accuracy |",
        "|---|---|---|---|---|---|---|",
    ]
    for f in score.FIELDS:
        c = Counter(i["labels"][f] for i in scored if i["labels"][f] is not None)
        n = sum(c.values())
        lines.append(
            f"| {f} | {c['ok']} | {n} | {c['missing']} | {c['wrong']} | {c['extra']} | {_pct(c['ok'], n)} |"
        )
    lines += [
        "",
        "## Unkeyed sheets (run, not scored)",
        "| layout / brand | sheets | done | error | cost/sheet | page-image calls | queued flags |",
        "|---|---|---|---|---|---|---|",
    ]
    unkeyed = [r for r in rows if r["keyed"] != "y"]
    for layout, brand in sorted({(r["layout"], r["brand"]) for r in unkeyed}):
        ss = [sheets[r["run_name"]] for r in unkeyed if (r["layout"], r["brand"]) == (layout, brand)
              and r["run_name"] in sheets]  # fmt: skip
        ids = [s["id"] for s in ss]
        done = sum(s["status"] == "done" for s in ss)
        cost = sum(float(s["cost_usd"] or 0) for s in ss) / max(len(ss), 1)
        lines.append(
            f"| {layout} / {brand} | {len(ss)} | {done} | {len(ss) - done} | ${cost:.5f} | "
            f"{_tools(store, ids)['get_page_image']} | {_flags_text(_flag_counts(store, ids))} |"
        )
    not_run = sorted(r["run_name"] for r in unkeyed if r["run_name"] not in sheets)
    outside = sorted(set(sheets) - {r["run_name"] for r in rows})
    lines += ["", f"Unkeyed manifest sheets not in the run: {', '.join(not_run) or 'none'}. Run sheets "
              f"not in the manifest: {', '.join(outside) or 'none'}."]  # fmt: skip
    teco = [sheets[r["run_name"]] for r in rows if r["layout"] == "teco" and r["run_name"] in sheets]
    teco_errors = [s["catalog_file"] for s in teco if s["status"] != "done"]
    keyed_names = {i["row"]["run_name"] for i in scored}
    errors = [s for s in sheets.values() if s["status"] != "done"]
    note = f"TECO submittals: {len(teco) - len(teco_errors)} of {len(teco)} ran without error"
    if teco_errors and all(c.startswith("SUB_XP") for c in teco_errors):
        note += "; every TECO error is an XP (explosion-proof) submittal (GATES Nov 30)"
    keyed_errors = sorted(c["catalog_file"] for c in errors if c["catalog_file"] in keyed_names)
    note += f". Keyed sheets in error: {', '.join(keyed_errors) or 'none'}."
    lines += ["", f"## Error sheets ({len(errors)} of {len(sheets)} run)", note, ""]
    lines += [f"- {s['catalog_file']}: {s['error']}" for s in errors] or ["- none"]
    run_ids = [s["id"] for s in sheets.values()]
    tools = _tools(store, run_ids)
    spent = sum(float(s["cost_usd"] or 0) for s in sheets.values())
    lines += [
        "",
        "## The whole run",
        f"- {len(sheets)} sheets, ${spent:.4f} (${spent / max(len(sheets), 1):.5f}/sheet)",
        "- tool calls: " + ", ".join(f"{t} {n}" for t, n in sorted(tools.items())),
        f"- queued flags: {_flags_text(_flag_counts(store, run_ids))}",
        "",
        "## Per keyed sheet",
        "| sheet | layout | brand | status | correct | scored | not correct: field (label): Ember, key |",
        "|---|---|---|---|---|---|---|",
    ]
    for i in scored:
        fields = i["key"]["fields"]
        bad = [
            f"{f} ({v}): Ember `{i['pred'][f] or '(blank)'}`, key `{xv.truth_of(fields[f], f) or '(blank)'}`"
            for f, v in i["labels"].items()
            if v not in (None, "ok")
        ]
        n = sum(v is not None for v in i["labels"].values())
        ok = sum(v == "ok" for v in i["labels"].values())
        cell = "; ".join(bad).replace("|", "\\|") or "-"
        r = i["row"]
        lines.append(
            f"| {r['run_name']} | {r['layout']} | {r['brand']} | {i['sheet']['status']} | {ok} | {n} |"
            f" {cell} |"
        )
    return "\n".join(lines) + "\n"
