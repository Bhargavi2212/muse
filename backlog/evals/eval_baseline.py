"""`backlog baseline` (Phase 4 U5; 04-TRD CLI): the template parser vs the agent on the same sheets, same
keys, same strict scorer. $0, no model.

Packets are rebuilt from the PDFs with the frozen v4.1 intake; each PDF's SHA-256 must equal the stored
sheet's (the agent's saved dev result, or the full run's sheet), else nothing is written and it stops. Dev
keys are the dev JSONs. The sealed motors' keys come from eval_sealed.committed_keys_after_lock (the one
module that reads sealed keys, CLAUDE.md §2.5; Bhargavi option (b), Nov 30): the committed copy, seal-checked,
only after eval/sealed.lock, only for the run the lock names.
Writes eval/baseline/<code>.json per scored sheet (both readers, field by field) and eval/baseline_results.md.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from backlog import config, intake, score
from backlog.baseline.template_parser import parse
from backlog.errors import ConfigError
from backlog.evals.eval_dev import dev_sheets
from backlog.evals.eval_sealed import LOCK, committed_keys_after_lock, ember_values
from backlog.register import product_key, register_catalog
from backlog.store import Store

OUT_DIR = "eval/baseline"
RESULTS = "eval/baseline_results.md"
CANT = ("contradiction", "image_read", "judgement")  # what the template can't produce, by design


@dataclass(frozen=True)
class Scored:
    """One sheet, both readers: values and strict-scorer labels per field (fields without a key: no label)."""

    set_name: str
    code: str
    sha256: str
    source: str  # where the agent's answer comes from (run id)
    baseline: dict[str, str]
    agent: dict[str, str]
    baseline_labels: dict[str, str]
    agent_labels: dict[str, str]
    agent_flags: dict[str, int]  # contradiction / image_read / judgement flags the agent raised


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _labels(
    pred: dict[str, str], key: dict[str, str], doc: str, unknown: Sequence[str] = ()
) -> dict[str, str]:
    return {r.field: r.result for r in score.score_sheet(pred, key, doc, unknown_key_labels=unknown).rows}


def _flag_counts(types: Sequence[str]) -> dict[str, int]:
    return {t: sum(1 for x in types if x == t) for t in CANT}


def score_dev(settings: config.Settings, dev_run: str) -> list[Scored]:
    """The dev sheets against the agent's saved results of `dev_run` (DATA_DIR/runs/<dev_run>/<code>.json)."""
    run_dir = settings.runs_dir / dev_run
    if not run_dir.is_dir():
        raise ConfigError(f"no saved dev run {dev_run} in {settings.runs_dir}")
    out, wrong_hash = [], []
    for sheet in dev_sheets(settings):
        saved_path = run_dir / f"{sheet.code}.json"
        if not saved_path.is_file():
            raise ConfigError(f"{dev_run} has no saved result for {sheet.code}")
        saved = json.loads(saved_path.read_text(encoding="utf-8"))
        sha = _sha(sheet.pdf)
        if saved.get("sha256") != sha:
            wrong_hash.append(sheet.code)
            continue
        key, unknown = score.load_key(sheet.key)
        final = saved.get("final") or {}
        agent = {f: str(((final.get("fields") or {}).get(f) or {}).get("value", "")) for f in score.FIELDS}
        base = parse(intake.packet_text(sheet.pdf))
        doc = intake.plain_text(sheet.pdf)
        out.append(Scored("dev", sheet.code, sha, dev_run, base, agent, _labels(base, key, doc, unknown),
                          _labels(agent, key, doc, unknown),
                          _flag_counts([f.get("type", "") for f in final.get("flags", [])])))  # fmt: skip
    if wrong_hash:
        raise ConfigError(f"PDF differs from {dev_run}'s sheet for {wrong_hash}: stop and ask (plan U5)")
    return out


def score_sealed(settings: config.Settings, store: Store, full_run: str) -> list[Scored]:
    """The 200 sealed motors against the agent's answers in `full_run` (the run eval-sealed scored)."""
    locked, keys, codes = committed_keys_after_lock(settings.repo_root)
    if full_run != locked:  # the agent side must be the run eval-sealed scored, not any run
        raise ConfigError(f"{full_run} is not the run {LOCK} scored ({locked})")
    if store.run(full_run) is None:
        raise ConfigError(f"no run {full_run} in the store")
    wanted = {register_catalog(c) for c in codes}
    sheets = [s for s in store.sheets(full_run) if register_catalog(s["catalog_file"]) in wanted]
    if len(sheets) != len(wanted):
        raise ConfigError(f"{full_run} has {len(sheets)} sheets for the {len(wanted)} sealed motors")
    out, wrong_hash = [], []
    for s in sorted(sheets, key=lambda s: s["catalog_file"]):
        pdf = Path(s["path"])
        sha = _sha(pdf)
        if sha != s["sha256"]:
            wrong_hash.append(s["catalog_file"])
            continue
        product = keys[register_catalog(s["catalog_file"])]
        key = product_key(product)
        unknown = [str(a["text"]) for a in product.get("attributes", [])
                   if a.get("text") and a["text"] not in score.KEY_MAP]  # fmt: skip
        agent = ember_values(s)
        base = parse(intake.packet_text(pdf))
        doc = intake.plain_text(pdf)
        types = [r[0] for r in store.conn.execute(
            "SELECT type FROM flags WHERE sheet_id = ? AND source = 'ember'", (s["id"],))]  # fmt: skip
        out.append(Scored("sealed", s["catalog_file"], sha, full_run, base, agent,
                          _labels(base, key, doc, unknown), _labels(agent, key, doc, unknown),
                          _flag_counts(types)))  # fmt: skip
    if wrong_hash:
        raise ConfigError(f"PDF differs from {full_run}'s sheet for {wrong_hash}: stop and ask (plan U5)")
    return out


def sheet_json(item: Scored) -> dict[str, Any]:
    """eval/baseline/<code>.json: what each reader found, and the scorer's verdict, field by field."""
    return {
        "code": item.code,
        "set": item.set_name,
        "pdf_sha256": item.sha256,
        "agent_source": item.source,
        "fields": {
            f: {
                "baseline": item.baseline.get(f, ""),
                "baseline_verdict": item.baseline_labels.get(f),
                "agent": item.agent.get(f, ""),
                "agent_verdict": item.agent_labels.get(f),
            }
            for f in score.FIELDS
        },
        "agent_flags": item.agent_flags,
        "baseline_flags": dict.fromkeys(CANT, 0),
    }


def totals(labels: Sequence[dict[str, str]]) -> tuple[int, int, int, int, int]:
    """(scored, correct, missing, wrong, other): other = doc_vs_db + extra_in_doc, the strict scorer's two
    "not ok, but printed on the sheet" labels (TRD §7); the five add up to scored."""
    flat = [v for d in labels for v in d.values()]
    n, ok, miss, wrong = len(flat), flat.count("ok"), flat.count("missing"), flat.count("wrong")
    return n, ok, miss, wrong, n - ok - miss - wrong


def _pct(n: int, d: int) -> str:
    return f"{n / d:.1%}" if d else "-"


def results_markdown(sets: dict[str, list[Scored]], labels: dict[str, str]) -> str:
    lines = [
        "# Baseline: template parser vs the agent",
        "",
        "The template parser (backlog/baseline/template_parser.py, built with Claude Code, no model) reads"
        ' Baldor\'s "Label | value" rows: the first value of each of the 15 labels, continuation lines'
        " joined, the catalog from the page header. Same sheets, same keys, same strict scorer (TRD §7) as"
        " the agent; packets rebuilt with the frozen v4.1 intake, each PDF's SHA-256 equal to the stored"
        " sheet's.",
        "",
        "**Developed on the dev set, with one fix from outside it:** the U5 review read the sealed packets'"
        ' text (no keys, no scores) and found page footers ("Page 2 of 11") absorbed into a multi-rating'
        " value; footers and page markers now end a value. That fix can only have helped the baseline. Run"
        " once on the sealed set after it, as written.",
        "",
        "## Accuracy",
        "| set | agent answers from | sheets | fields scored | reader | correct | missing | wrong | other |"
        " accuracy |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for name, items in sets.items():
        source = ", ".join(sorted({i.source for i in items}))
        for reader, got in (("baseline", [i.baseline_labels for i in items]),
                            ("agent", [i.agent_labels for i in items])):  # fmt: skip
            n, ok, miss, wrong, other = totals(got)
            lines.append(f"| {name} | `{source}` ({labels[name]}) | {len(items)} | {n} | {reader} | {ok} |"
                         f" {miss} | {wrong} | {other} | {_pct(ok, n)} |")  # fmt: skip
    lines += [
        "",
        "other = not ok but printed on the sheet (doc≠DB, extra-but-printed: TRD §7); the five columns add up"
        " to fields scored. Agent numbers are one stored run each (dev: a saved eval-dev run; sealed: the run"
        " eval-sealed scored).",
        "",
        "## What the template can't do, by design",
        "| set | | baseline | agent |",
        "|---|---|---|---|",
    ]
    names = {"contradiction": "contradictions found", "image_read": "values read from page images",
             "judgement": "judgement calls recorded"}  # fmt: skip
    for name, items in sets.items():
        for t in CANT:
            lines.append(f"| {name} | {names[t]} | 0 | {sum(i.agent_flags[t] for i in items)} |")
    for name, items in sets.items():
        lines += ["", f"## Per field ({name})", "| field | scored | baseline | agent |", "|---|---|---|---|"]
        for f in score.FIELDS:
            b = [i.baseline_labels[f] for i in items if f in i.baseline_labels]
            a = [i.agent_labels[f] for i in items if f in i.agent_labels]
            lines.append(
                f"| {f} | {len(b)} | {_pct(b.count('ok'), len(b))} | {_pct(a.count('ok'), len(a))} |"
            )
    lines += ["", "Per sheet: eval/baseline/<code>.json (both readers' values and verdicts)."]
    return "\n".join(lines) + "\n"


def write(
    settings: config.Settings, sets: dict[str, list[Scored]], labels: dict[str, str], checks: list[str]
) -> tuple[Path, int]:
    """eval/baseline/<code>.json for every scored sheet + eval/baseline_results.md. Returns (results, n)."""
    repo = settings.repo_root
    out_dir = repo / OUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    n = 0
    for items in sets.values():
        for item in items:
            path = out_dir / f"{item.code}.json"
            path.write_text(
                json.dumps(sheet_json(item), indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
            )
            n += 1
    text = (
        results_markdown(sets, labels).rstrip("\n")
        + "\n\n## How the agent runs are labelled\n"
        + "\n".join(checks)
    )
    (repo / RESULTS).write_text(text + "\n", encoding="utf-8")
    return repo / RESULTS, n


def sealed_prompt(settings: config.Settings, full_run: str) -> str:
    """The stored prompt version of the run (eval-sealed checked it is the frozen tag)."""
    store = Store.open(settings.store_path, readonly=True)
    try:
        run = store.run(full_run)
    finally:
        store.close()
    return str(run["prompt_version"]) if run else "prompt version not verified"
