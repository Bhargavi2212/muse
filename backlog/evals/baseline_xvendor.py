"""`backlog baseline-xvendor --run <id>`: the Baldor template parser vs the agent on the 50 cross-vendor keyed
sheets (Phase 4 U5 order: "the cross-vendor baseline score runs right after U6's eval, with the sealed
cross-vendor keys"). $0, no model.

Only after eval/xvendor.lock, only for the run it names; every SEALS.md hash checked again. The parser
(backlog/baseline/template_parser.py) and the scoring code must be unchanged since the seal commit: the
parser was written for Baldor's layout and is run on the other vendors as it is. Both readers are scored with
the sealed cross-vendor rules (eval_xvendor.match), so the agent's numbers equal eval-xvendor's. Each PDF's
SHA-256 must equal the stored sheet's. Writes eval/baseline/xvendor/<layout>__<code>.json per keyed sheet and
eval/baseline_xvendor_results.md.
"""

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from backlog import commands, config, intake, score
from backlog.baseline.template_parser import parse
from backlog.errors import ConfigError, SealViolation
from backlog.evals import eval_xvendor as xv
from backlog.evals import xvendor_score as xs
from backlog.evals.eval_baseline import CANT
from backlog.evals.eval_sealed import ember_values
from backlog.store import Store

OUT_DIR = "eval/baseline/xvendor"
RESULTS = "eval/baseline_xvendor_results.md"
PARSER = "backlog/baseline/template_parser.py"
INTAKE = "backlog/intake.py"  # rebuilds the packets the parser reads


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _labels(key: dict[str, Any], pred: dict[str, str]) -> dict[str, str]:
    volts = str(key["fields"]["voltage_v"].get("value", ""))
    out = {f: xv.match(f, key["fields"][f], pred.get(f, ""), key_voltage=volts) for f in score.FIELDS}
    return {f: v for f, v in out.items() if v is not None}


def check_parser(repo: Path, sealed_at: str) -> None:
    """The parser is the one that existed when the keys were sealed (not adapted after)."""
    diff = commands._git(repo, "diff", "--quiet", sealed_at, "HEAD", "--", PARSER, INTAKE)
    if diff.returncode == 1:
        raise SealViolation(f"{PARSER} or {INTAKE} changed since the seal commit {sealed_at[:7]}")
    if diff.returncode:
        raise ConfigError(f"git diff against the seal commit failed: {diff.stderr.strip()}")


def score_run(settings: config.Settings, run_id: str) -> list[dict[str, Any]]:
    """Both readers on every keyed sheet of the run eval-xvendor scored."""
    repo = settings.repo_root
    lock_path = repo / xs.LOCK
    if not lock_path.is_file():
        raise SealViolation(f"{xs.LOCK} doesn't exist: run `backlog eval-xvendor` first")
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    if lock.get("run_id") != run_id:
        raise ConfigError(f"{run_id} is not the run {xs.LOCK} scored ({lock.get('run_id')})")
    if xs.verify_seal(repo) != lock.get("keys_sha256"):
        raise SealViolation(f"the keys' SHA-256 differs from the one {xs.LOCK} recorded")
    sealed_at = xs.seal_commit(repo)
    xs.check_scoring_code(repo, sealed_at)
    check_parser(repo, sealed_at)
    rows = xs.manifest_rows(repo)
    store = Store.open(settings.store_path, readonly=True)
    try:
        scored = xs.score_keyed(repo, store, run_id, rows)
        out, wrong_hash = [], []
        for i in scored:
            s = i["sheet"]
            pdf = Path(s["path"])
            if not pdf.is_file():
                raise ConfigError(f"{s['catalog_file']}: {pdf} not found (PHASE0_DIR moved?)")
            if _sha(pdf) != s["sha256"]:
                wrong_hash.append(s["catalog_file"])
                continue
            base = parse(intake.packet_text(pdf))
            types = [r[0] for r in store.conn.execute(
                "SELECT type FROM flags WHERE sheet_id = ? AND source = 'ember'", (s["id"],))]  # fmt: skip
            out.append({
                "row": i["row"], "key": i["key"], "sha256": s["sha256"],
                "baseline": base, "agent": ember_values(s),
                "baseline_labels": _labels(i["key"], base),
                "agent_labels": _labels(i["key"], ember_values(s)),
                "agent_flags": {t: types.count(t) for t in CANT},
            })  # fmt: skip
    finally:
        store.close()
    if wrong_hash:
        raise ConfigError(f"PDF differs from {run_id}'s sheet for {wrong_hash}: stop and ask (plan U5)")
    return out


def _totals(items: list[dict[str, Any]], reader: str) -> Counter[str]:
    c: Counter[str] = Counter()
    for i in items:
        c.update(i[f"{reader}_labels"].values())
    return c


def _split(items: list[dict[str, Any]], reader: str) -> tuple[str, str]:
    """Correct/scored on printed fields, and on fields the key marks not printed."""
    printed, blank = Counter[bool](), Counter[bool]()
    for i in items:
        for f, v in i[f"{reader}_labels"].items():
            (blank if i["key"]["fields"][f].get("not_printed") is True else printed)[v == "ok"] += 1
    return (f"{printed[True]}/{printed.total()} ({_pct(printed[True], printed.total())})",
            f"{blank[True]}/{blank.total()}")  # fmt: skip


def _pct(n: int, d: int) -> str:
    return f"{n / d:.1%}" if d else "-"


def results_markdown(run_id: str, items: list[dict[str, Any]], parser_commit: str) -> str:
    lines = [
        "# Baseline on other vendors: template parser vs the agent",
        "",
        "The template parser (backlog/baseline/template_parser.py, built with Claude Code, no model) reads"
        ' Baldor\'s "Label | value" rows. It is run here unchanged (last changed in'
        f" `{parser_commit}`, before the cross-vendor keys were sealed) on the {len(items)} keyed"
        f" cross-vendor sheets of `{run_id}`. Same keys, same sealed scoring rules and strict scorer as"
        " eval-xvendor (eval/xvendor_results.md); packets rebuilt with the frozen v4.1 intake, each PDF's"
        " SHA-256 equal to the stored sheet's. It was not adapted to these layouts.",
        "",
        "A field the key marks not printed is correct when left blank (scoring rule 2), so a reader that"
        " finds nothing still scores on those; the printed-fields column leaves them out.",
        "",
        "## Accuracy per layout",
        "| layout | sheets | reader | printed fields correct | fields scored | correct | missing | wrong"
        " | extra | accuracy (all fields) | not printed (blank expected) |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    groups = [(g, [i for i in items if xs.group_of(i["row"]) == g]) for g in xs.GROUPS]
    for name, group in [*groups, ("all keyed sheets", items)]:
        if not group:
            continue
        for reader in ("baseline", "agent"):
            c = _totals(group, reader)
            n = c.total()
            printed, blank = _split(group, reader)
            lines.append(f"| {name} | {len(group)} | {reader} | **{printed}** | {n} | {c['ok']} |"
                         f" {c['missing']} | {c['wrong']} | {c['extra']} | {_pct(c['ok'], n)} |"
                         f" {blank} |")  # fmt: skip
    notation = sum(
        1 for i in items if i["baseline_labels"].get("insulation_class") == "wrong"
        and i["baseline"].get("insulation_class", "").strip().lower().removeprefix("class").strip()
        == xv.truth_of(i["key"]["fields"]["insulation_class"], "insulation_class").strip().lower()
    )  # fmt: skip
    lines += ["", f"Of the baseline's wrong values, {notation} are insulation classes read with the word"
              " (\"Class F\" for key \"F\"): the right class in a notation the strict scorer rejects, as it"
              " would for the agent (sealed rules, unchanged)."]  # fmt: skip
    names = {"contradiction": "contradictions found", "image_read": "values read from page images",
             "judgement": "judgement calls recorded"}  # fmt: skip
    lines += ["", "## What the template can't do, by design", "| | baseline | agent |", "|---|---|---|"]
    lines += [f"| {names[t]} | 0 | {sum(i['agent_flags'][t] for i in items)} |" for t in CANT]
    lines += ["", "## Per field", "| field | scored | baseline | agent |", "|---|---|---|---|"]
    for f in score.FIELDS:
        b = [i["baseline_labels"][f] for i in items if f in i["baseline_labels"]]
        a = [i["agent_labels"][f] for i in items if f in i["agent_labels"]]
        lines.append(f"| {f} | {len(b)} | {_pct(b.count('ok'), len(b))} | {_pct(a.count('ok'), len(a))} |")
    lines += ["", f"Per sheet: {OUT_DIR}/<layout>__<code>.json (both readers' values and verdicts)."]
    return "\n".join(lines) + "\n"


def write(settings: config.Settings, run_id: str, items: list[dict[str, Any]]) -> Path:
    repo = settings.repo_root
    out_dir = repo / OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    for i in items:
        doc = {
            "code": i["row"]["code"], "layout": i["row"]["layout"], "brand": i["row"]["brand"],
            "pdf_sha256": i["sha256"], "agent_source": run_id,
            "fields": {f: {"key": xv.truth_of(i["key"]["fields"][f], f),
                           "baseline": i["baseline"].get(f, ""),
                           "baseline_verdict": i["baseline_labels"].get(f),
                           "agent": i["agent"].get(f, ""), "agent_verdict": i["agent_labels"].get(f)}
                       for f in score.FIELDS},
            "agent_flags": i["agent_flags"], "baseline_flags": dict.fromkeys(CANT, 0),
        }  # fmt: skip
        path = out_dir / xv.key_file_name(i["row"])
        path.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    log = commands._git(repo, "log", "-1", "--format=%h", "--", PARSER)
    (repo / RESULTS).write_text(results_markdown(run_id, items, log.stdout.strip() or "?"), encoding="utf-8")
    return repo / RESULTS
