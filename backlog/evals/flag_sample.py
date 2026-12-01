"""`backlog flag-sample` (Phase 4 U7; TRD §7): how many of the queue's flags are real problems on the sheet?

Pool: every flag of the run whose type is queued (contradiction, check_fail, register_mismatch) and whose
status isn't `info`, any other status. `info` covers the flag filters' causes and the register flags that
agree with the register (register_partial, enclosure_naming); open and resolved flags both count, so resolving
cards later can't change the draw. Draw: `random.Random(20261128).sample(sorted pool ids, 30)`, simple random.
The unit is the FLAG (a queue card can hold several flags). Recorded once in eval/flag_sample_draw.json (the
full pool, its SHA-256, the 30 ids), with eval/flag_sample.csv (the marking sheet: `real` y/n + `note`, filled
by Bhargavi against the PDF) and eval/flag_sample.md. `--score` checks the CSV holds exactly the recorded 30
and writes eval/flag_precision.md: precision with a Wilson 95% interval, per type and per type · cause.
$0, no model.
"""

import csv
import hashlib
import json
import math
import random
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from backlog.errors import ConfigError
from backlog.queries import QUEUED_TYPES
from backlog.queue_view import recorded_checks
from backlog.store import Store

SEED = 20261128  # TRD §7
SIZE = 30
CSV_NAME = "eval/flag_sample.csv"
MD_NAME = "eval/flag_sample.md"
DRAW_NAME = "eval/flag_sample_draw.json"
RESULTS_NAME = "eval/flag_precision.md"
COLUMNS = (
    "n", "flag_id", "catalog", "type", "cause", "field", "chosen_value", "chosen_page", "other_value",
    "other_page", "ember_text", "sheet_checks_not_passed", "pdf_url", "real", "note",
)  # fmt: skip
MARKS = {"y": True, "n": False}
# added at marking time (Bhargavi, Dec 1): worth_review y/n by the markers; human_check = Bhargavi's own check
# of a seeded 5 (y = she agrees with the final real and worth_review marks, n = she doesn't, blank = not
# checked)
MARK_COLUMNS = ("worth_review", "human_check")
MARKING_RULES = "eval/flag_marks/MARKING_RULES.md"  # the definitions the markers used
HUMAN_ROWS = (5, 6, 7, 8, 29)  # seed 20261201 (Bhargavi, Dec 1)
SMALL = 10  # a row with fewer marked flags can't be read on its own
# What `real` means, per type (proposed Nov 30; Bhargavi confirms before marking), and what `other` holds
REAL_MEANS = {
    "contradiction": "the sheet really prints both values for this field where the flag says (it disagrees"
    " with itself); n if Ember misread one side or the two don't conflict. other = the second printed value.",
    "check_fail": "the sheet's own printed values really fail the named check (the physics doesn't add up on"
    " the sheet); n if Ember misread a value or the check doesn't apply to this motor. other = the value the"
    " check compared against, when there is one.",
    "register_mismatch": "the sheet really prints Ember's value for this field and it differs from the"
    " register's value (which side is wrong isn't judged); n if Ember misread the sheet or the two say the"
    " same. other = the register's value (page 0 = from the register, not the sheet).",
}


def pool(store: Store, run_id: str) -> list[int]:
    """Every queued-type flag of the run that isn't `info`, by id."""
    marks = ", ".join("?" for _ in QUEUED_TYPES)
    return [
        int(r[0])
        for r in store.conn.execute(
            "SELECT f.id FROM flags f JOIN sheets s ON s.id = f.sheet_id WHERE s.run_id = ?"
            f" AND f.type IN ({marks}) AND f.status != 'info' ORDER BY f.id",
            (run_id, *sorted(QUEUED_TYPES)),
        )
    ]


def draw(ids: Sequence[int]) -> list[int]:
    """TRD §7: simple random, seed 20261128, over the sorted ids; returned in id order."""
    if len(ids) < SIZE:
        raise ConfigError(f"only {len(ids)} queued flags; the sample needs {SIZE}")
    return sorted(random.Random(SEED).sample(sorted(ids), SIZE))


def pool_sha(ids: Sequence[int]) -> str:
    """SHA-256 of the sorted pool ids joined by commas (anyone can recompute it from the draw file)."""
    return hashlib.sha256(",".join(str(i) for i in sorted(ids)).encode()).hexdigest()


def _checks(store: Store, sheet_id: int) -> str:
    """Every check on the sheet that didn't pass (the recorded run_physics_check result; not per field)."""
    return "; ".join(
        f"{c.check} {c.result}: {c.detail}"
        for c in recorded_checks(store.conn, sheet_id)
        if c.result != "PASS"
    )


def rows(store: Store, flag_ids: Sequence[int]) -> list[dict[str, Any]]:
    out = []
    for n, fid in enumerate(flag_ids, 1):
        f = store.conn.execute(
            "SELECT f.*, s.catalog_file, s.source_url FROM flags f JOIN sheets s ON s.id = f.sheet_id"
            " WHERE f.id = ?",
            (fid,),
        ).fetchone()
        out.append({
            "n": n, "flag_id": fid, "catalog": f["catalog_file"], "type": f["type"], "cause": f["cause"],
            "field": f["field"], "chosen_value": f["chosen_value"], "chosen_page": f["chosen_page"],
            "other_value": f["other_value"], "other_page": f["other_page"], "ember_text": f["detail"],
            "sheet_checks_not_passed": _checks(store, f["sheet_id"]) if f["type"] == "check_fail" else "",
            "pdf_url": f["source_url"] or "", "real": "", "note": "",
        })  # fmt: skip
    return out


def write_sample(repo: Path, store: Store, run_id: str, commit: str) -> tuple[int, int]:
    """Draw once: the draw record, the CSV and the MD. Refused if any exists (the CSV holds the marks).
    Returns (pool size, sampled)."""
    for name in (DRAW_NAME, CSV_NAME):
        if (repo / name).exists():
            raise ConfigError(
                f"{name} exists: the sample is drawn once (the CSV holds the marks); use --score"
            )
    if store.run(run_id) is None:
        raise ConfigError(f"no run {run_id} in the store")
    ids = pool(store, run_id)
    picked = draw(ids)
    sample = rows(store, picked)
    record = {"run_id": run_id, "commit": commit, "seed": SEED, "size": SIZE, "pool_size": len(ids),
              "pool_sha256": pool_sha(ids), "sample_ids": picked, "pool_ids": ids}  # fmt: skip
    (repo / DRAW_NAME).write_text(json.dumps(record) + "\n", encoding="utf-8")
    with (repo / CSV_NAME).open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(sample)
    (repo / MD_NAME).write_text(sample_markdown(record, sample), encoding="utf-8")
    return len(ids), len(sample)


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _page(page: object) -> str:
    return f"p{page}" if str(page) not in ("", "0") else "-"


def sample_markdown(record: dict[str, Any], sample: Sequence[dict[str, Any]]) -> str:
    run_id = record["run_id"]
    lines = [
        f"# Flag-precision sample: {len(sample)} of {record['pool_size']} queued flags of `{run_id}`",
        "",
        "**Pool:** every flag of the run whose type is queued (contradiction, check_fail, register_mismatch)"
        " and whose status isn't `info` (that leaves out the flag filters' causes and the register flags that"
        f" agree with the register), any other status. {record['pool_size']} flags, ids in {DRAW_NAME},"
        f" SHA-256 of the sorted ids joined by commas `{record['pool_sha256']}`; drawn at commit"
        f" `{record['commit']}`.",
        "",
        f"**Draw** (TRD §7): `random.Random({SEED}).sample(sorted pool ids, {SIZE})`, simple random, shown in"
        " id order. **The unit is the flag** (a queue card can hold several flags).",
        "",
        "**Marking** (eval/flag_sample.csv, save as *CSV UTF-8*): `real` = y or n against the PDF, `note` ="
        " what the PDF shows. What `real` means:",
        "",
        *[f"- **{t}**: y if {text}" for t, text in REAL_MEANS.items()],
        "",
        f"Then `backlog flag-sample --run {run_id} --score`.",
        "",
        "| # | flag | sheet | type · cause | field | Ember chose | other | Ember's text | sheet's checks not"
        " passed | PDF | real? (y/n) · note |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in sample:
        lines.append("| " + " | ".join(_cell(c) for c in (
            r["n"], r["flag_id"], r["catalog"], f"{r['type']} · {r['cause']}", r["field"],
            f"{r['chosen_value'] or '(blank)'} ({_page(r['chosen_page'])})",
            f"{r['other_value'] or '(blank)'} ({_page(r['other_page'])})", r["ember_text"],
            r["sheet_checks_not_passed"] or "-", f"[PDF]({r['pdf_url']})" if r["pdf_url"] else "-", "",
        )) + " |")  # fmt: skip
    sheets = sorted({r["catalog"] for r in sample})
    lines += ["", f"Sheets in the sample ({len(sheets)}; their page renders count toward the replay's ≤ 75):",
              ", ".join(sheets)]  # fmt: skip
    return "\n".join(lines) + "\n"


def _read_csv(path: Path) -> list[dict[str, str]]:
    """utf-8 with or without Excel's BOM; cp1252 (Excel's plain "CSV") as the fallback."""
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            with path.open(encoding=encoding, newline="") as fh:
                reader = csv.DictReader(fh)
                found = list(reader)
                header = tuple(reader.fieldnames or ())
        except UnicodeDecodeError:
            continue
        extra = set(header) - set(COLUMNS)
        if (
            not set(COLUMNS) <= set(header)
            or not extra <= set(MARK_COLUMNS)
            or len(header) != len(set(header))
        ):
            raise ConfigError(
                f"{CSV_NAME}: columns are {list(header)[:4]}…, not {list(COLUMNS)[:4]}… (save it as"
                " CSV UTF-8, comma-separated, columns unchanged)"
            )
        for r in found:
            for col in MARK_COLUMNS:
                r.setdefault(col, "")
                r[col] = r[col] or ""
        return found
    raise ConfigError(f"{CSV_NAME} is neither UTF-8 nor cp1252: save it as CSV UTF-8")


def read_marks(repo: Path, run_id: str) -> list[dict[str, str]]:
    """The marked CSV, checked against the draw record: same run, exactly the recorded flags."""
    if not (repo / CSV_NAME).exists() or not (repo / DRAW_NAME).exists():
        raise ConfigError(f"no {CSV_NAME} / {DRAW_NAME}: draw the sample first")
    record = json.loads((repo / DRAW_NAME).read_text(encoding="utf-8"))
    if record["run_id"] != run_id:
        raise ConfigError(f"the sample was drawn from {record['run_id']}, not {run_id}")
    if pool_sha(record["pool_ids"]) != record["pool_sha256"]:
        raise ConfigError(f"{DRAW_NAME}: the pool ids don't match their SHA-256")
    marked = _read_csv(repo / CSV_NAME)
    ids = sorted(int(r["flag_id"]) for r in marked)
    if ids != sorted(record["sample_ids"]):
        raise ConfigError(
            f"{CSV_NAME} holds {len(ids)} flags that aren't the {len(record['sample_ids'])} drawn: rows"
            " added, removed or changed"
        )
    for col in ("real", *MARK_COLUMNS):
        bad = [r["n"] for r in marked if r[col].strip().lower() not in ("", *MARKS)]
        if bad:
            raise ConfigError(f"rows {bad}: `{col}` must be y or n (or blank while unmarked)")
    return marked


def _precision(rs: Sequence[dict[str, str]], col: str = "real") -> tuple[int, int]:
    marked = [r for r in rs if r[col].strip().lower() in MARKS]
    return sum(MARKS[r[col].strip().lower()] for r in marked), len(marked)


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval (95% by default) for a proportion: fair at n = 30 and near 0% or 100%."""
    if n == 0:
        return 0.0, 1.0
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def _rate(got: int, total: int) -> str:
    if not total:
        return "-"
    note = " (too few to read alone)" if total < SMALL else ""
    return f"{got / total:.0%}{note}"


def _headline(name: str, got: int, n: int, of_what: str) -> str:
    if not n:
        return f"**{name}: no flag marked yet.**"
    low, high = wilson(got, n)
    return (f"**{name}: {got} of {n} {of_what} ({got / n:.0%}; Wilson 95% interval {low:.0%} to"
            f" {high:.0%})**")  # fmt: skip


def score_markdown(
    run_id: str, marked: Sequence[dict[str, str]], *, finding: str = "", rules_sha: str = ""
) -> str:
    real, n = _precision(marked)
    review, n_review = _precision(marked, "worth_review")
    unmarked = len(marked) - n
    human = [r for r in marked if r["human_check"].strip().lower() in MARKS]
    agreed = sum(MARKS[r["human_check"].strip().lower()] for r in human)
    lines = [
        f"# Flag precision: `{run_id}`, {len(marked)} sampled flags",
        "",
        f"Sample: eval/flag_sample.csv, drawn as recorded in {DRAW_NAME} (seed {SEED}, simple random over"
        " every queued flag that isn't `info`, any status; TRD §7). The unit is the flag.",
        "",
        "**How it was marked:** flags marked independently by two Claude agents against the PDFs (not Ember;"
        " marks in eval/flag_marks/marks_a.json and marks_b.json); 6 disagreements settled by Bhargavi. The"
        f" definitions they used, exactly: {MARKING_RULES}"
        + (f" (SHA-256 `{rules_sha}`)." if rules_sha else ".")
        + " real = the flag points at something the sheet really prints as described; worth_review = a"
        " maintenance planner would want to look at it before trusting the value (if real = n, worth_review ="
        " n).",
        "",
        _headline("Precision (real)", real, n, "marked flags are real"),
        "",
        _headline("Worth review", review, n_review, "marked flags are worth a planner's review"),
    ]
    if unmarked:
        lines.append(f"\n{unmarked} flags not marked yet: this is not the final number.")
    rows_named = ", ".join(map(str, HUMAN_ROWS))
    if human:
        check = (f"**Bhargavi checked {len(human)} of {len(marked)} herself** (rows {rows_named}, seed"
                 f" 20261201): agreed on {agreed}/{len(human)}.")  # fmt: skip
    else:
        check = f"Bhargavi's own check of rows {rows_named} (seed 20261201): not done yet."
    lines += ["", check]
    groups = (("type", "Per type", lambda r: r["type"]),
              ("type · cause", "Per type · cause", lambda r: f"{r['type']} · {r['cause']}"))  # fmt: skip
    for head, title, key in groups:
        lines += ["", f"## {title}", f"| {head} | marked | real | precision | worth review | rate |",
                  "|---|---|---|---|---|---|"]  # fmt: skip
        for value in sorted({key(r) for r in marked}):
            rows_ = [r for r in marked if key(r) == value]
            got, total = _precision(rows_)
            rv, rv_total = _precision(rows_, "worth_review")
            lines.append(
                f"| {value} | {total} | {got} | {_rate(got, total)} | {rv} | {_rate(rv, rv_total)} |"
            )
    if finding:
        lines += ["", "## Finding (not a rule change)", finding]
    lines += ["", "## Per flag",
              "| # | flag | sheet | type · cause | field | real | worth review | human check | note | PDF |",
              "|---|---|---|---|---|---|---|---|---|---|"]  # fmt: skip
    for r in marked:
        lines.append("| " + " | ".join(_cell(c) for c in (
            r["n"], r["flag_id"], r["catalog"], f"{r['type']} · {r['cause']}", r["field"],
            r["real"] or "(unmarked)", r["worth_review"] or "-", r["human_check"] or "-", r["note"],
            f"[PDF]({r['pdf_url']})" if r["pdf_url"] else "-",
        )) + " |")  # fmt: skip
    return "\n".join(lines) + "\n"


def finding_text(store: Store, run_id: str) -> str:
    """The markers' finding, measured exactly from the store (Bhargavi, Dec 1): printed_zero placeholders and
    enclosure flags with OPEN on one side, as shares of the pool. No rule changes; any demotion would be a
    later decision, disclosed as made after the sample."""
    marks = ", ".join("?" for _ in QUEUED_TYPES)
    base = (f"FROM flags f JOIN sheets s ON s.id = f.sheet_id WHERE s.run_id = ? AND f.type IN ({marks})"
            " AND f.status != 'info'")  # fmt: skip
    args = (run_id, *sorted(QUEUED_TYPES))
    is_open = "(upper(trim(f.chosen_value)) = 'OPEN' OR upper(trim(f.other_value)) = 'OPEN')"
    shut = "('TEFC', 'TENV', 'XPFC')"
    closed = f"(upper(trim(f.chosen_value)) IN {shut} OR upper(trim(f.other_value)) IN {shut})"

    def count(where: str) -> int:
        return int(store.conn.execute(f"SELECT COUNT(*) {base} AND {where}", args).fetchone()[0])

    pool_n = count("1")
    zero = count("f.cause = 'printed_zero'")
    open_n = count(f"f.field = 'enclosure' AND {is_open}")
    open_closed = count(f"f.field = 'enclosure' AND {is_open} AND {closed}")
    both = count(f"(f.cause = 'printed_zero' OR (f.field = 'enclosure' AND {is_open}))")
    return (
        f'Both markers judged printed_zero placeholders (a "0" printed where a value is missing) and "OPEN"'
        f" enclosure headers not worth review. Measured on the whole queue of `{run_id}`: {zero} printed_zero"
        f" flags and {open_n} enclosure flags with OPEN on one side; {both} of {pool_n} queued flags"
        f" ({both / pool_n:.0%}) together. Not all OPEN flags are harmless: {open_closed} set OPEN against a"
        " closed enclosure (TEFC, TENV, XPFC), which is a real difference. No flag rule was changed; any"
        " demotion is Bhargavi's later decision and would be disclosed as made after this sample."
    )


def write_score(repo: Path, run_id: str, finding: str = "") -> tuple[int, int, int]:
    """Score the marked CSV → eval/flag_precision.md. Returns (real, marked, sampled)."""
    marked = read_marks(repo, run_id)
    rules = repo / MARKING_RULES
    rules_sha = hashlib.sha256(rules.read_bytes()).hexdigest() if rules.is_file() else ""
    text = score_markdown(run_id, marked, finding=finding, rules_sha=rules_sha)
    (repo / RESULTS_NAME).write_text(text, encoding="utf-8")
    real, n = _precision(marked)
    return real, n, len(marked)
