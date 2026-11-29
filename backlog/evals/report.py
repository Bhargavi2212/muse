"""The eval-dev report, eval/dev_<commit>.md (Phase 1 spec U10; 04-TRD §7; 06 §1.1 and Phase 1 done-when).

Pure: takes per-sheet records (already scored), returns markdown. Sections 1-5 are the spec's; section 6
restates the Phase 1 acceptance numbers from the same data as PASS/FAIL so the gate reads at a glance.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from backlog import config
from backlog.score import FIELDS

QUEUED_TYPES = ("contradiction", "check_fail")  # 03-APP-FLOW §2 (register_mismatch comes in Phase 2)
INFO_TYPES = ("judgement", "image_read", "expected_variation")

# 06 §1.1: the queued flags Phase 0 agent2 found on the dev set, each verified in the PDF (GATES round 6).
EXPECTED: list[tuple[str, str, str, str]] = [
    ("AFM3529", "enclosure", "contradiction", "perf_header_enclosure"),
    ("CCPX18346T", "enclosure", "contradiction", "perf_header_enclosure"),
    ("CESSWDM3546-5", "enclosure", "contradiction", "perf_header_enclosure"),
    ("ECTM3774T-G-AO", "enclosure", "contradiction", "perf_header_enclosure"),
    ("EJMM4107T-G", "insulation_class", "contradiction", "nameplate_vs_spec"),
    ("CTM1763T", "efficiency_full_load_pct", "contradiction", "printed_zero"),
    ("CTM1763T", "power_factor_pct", "contradiction", "printed_zero"),
    ("M1711T", "efficiency_full_load_pct", "contradiction", "printed_zero"),
    ("M1711T", "power_factor_pct", "contradiction", "printed_zero"),
]
EXPECTED_SHEETS = sorted({sheet for sheet, *_ in EXPECTED})
PM_MOTORS = ("CFSSP5M3615T-E-G", "ECS100T2H5EF4", "ECS101M0H1DC4")  # 06 §1.1: judgement / sync_speed
IMAGE_SHEET = "ECS100T2H5EF4"  # 06 §1.1: image_read flags
DEV_SHEETS = 26
MIN_ACCURACY = 0.96
MAX_AVG_COST = 0.0010
MAX_SHEET_COST = 0.003


@dataclass(frozen=True)
class SheetRecord:
    """One dev sheet after the run: the agent's result plus its strict score and page checks."""

    code: str
    status: str
    final: dict[str, Any] | None
    error: str | None
    tool_calls: list[dict[str, Any]]
    cost_usd: float
    seconds: float
    turns: int
    usage: dict[str, int]
    scores: list[tuple[str, str, str]] = field(
        default_factory=list
    )  # (field, label, label with enclosure map)
    page_checks: list[bool] = field(default_factory=list)
    unknown_key_labels: list[str] = field(default_factory=list)  # key labels the scorer doesn't map (Q9)

    @property
    def flags(self) -> list[dict[str, Any]]:
        return list((self.final or {}).get("flags", []))

    @property
    def called_check(self) -> bool:
        return any(c.get("tool") == "run_physics_check" for c in self.tool_calls)


@dataclass(frozen=True)
class Summary:
    sheets: int
    fields_scored: int
    correct: int
    missing: int
    wrong: int
    doc_vs_db: int
    extra_in_doc: int
    accuracy: float
    mapped_accuracy: float
    avg_cost: float
    max_cost: float
    avg_input: float
    avg_reasoning: float
    avg_seconds: float
    page_check_rate: float
    cached_share: float
    avg_tool_calls: float
    sheets_called_check: int
    valid_finals: int


def _avg(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def summarise(records: Sequence[SheetRecord]) -> Summary:
    labels = [label for r in records for _, label, _ in r.scores]
    mapped = [m for r in records for _, _, m in r.scores]
    checks = [c for r in records for c in r.page_checks]
    total_in = sum(r.usage.get("input_tokens", 0) for r in records)
    return Summary(
        sheets=len(records),
        fields_scored=len(labels),
        correct=labels.count("ok"),
        missing=labels.count("missing"),
        wrong=labels.count("wrong"),
        doc_vs_db=labels.count("doc_vs_db"),
        extra_in_doc=labels.count("extra_in_doc"),
        accuracy=labels.count("ok") / len(labels) if labels else 0.0,
        mapped_accuracy=mapped.count("ok") / len(mapped) if mapped else 0.0,
        avg_cost=_avg([r.cost_usd for r in records]),
        max_cost=max((r.cost_usd for r in records), default=0.0),
        avg_input=_avg([r.usage.get("input_tokens", 0) for r in records]),
        avg_reasoning=_avg([r.usage.get("reasoning_tokens", 0) for r in records]),
        avg_seconds=_avg([r.seconds for r in records]),
        page_check_rate=checks.count(True) / len(checks) if checks else 0.0,
        cached_share=sum(r.usage.get("cached_tokens", 0) for r in records) / total_in if total_in else 0.0,
        avg_tool_calls=_avg([len(r.tool_calls) for r in records]),
        sheets_called_check=sum(r.called_check for r in records),
        valid_finals=sum(r.final is not None for r in records),
    )


def _found(
    records: Sequence[SheetRecord], sheet: str, fld: str, type_: str, cause: str
) -> dict[str, Any] | None:
    for r in records:
        if r.code == sheet:
            for f in r.flags:
                if (f.get("field"), f.get("type"), f.get("cause")) == (fld, type_, cause):
                    return f
    return None


def expected_flags_for(code: str) -> list[dict[str, Any]]:
    """The expected flags of one sheet as flag dicts (used to build fixtures)."""
    return [
        {
            "type": t,
            "cause": c,
            "field": f,
            "detail": "",
            "chosen_value": "",
            "chosen_page": 0,
            "other_value": "",
            "other_page": 0,
        }
        for s, f, t, c in EXPECTED
        if s == code
    ]


def _extras(records: Sequence[SheetRecord]) -> list[tuple[str, dict[str, Any]]]:
    expected = set(EXPECTED)
    return [
        (r.code, f)
        for r in records
        for f in r.flags
        if f.get("type") in QUEUED_TYPES
        and (r.code, f.get("field"), f.get("type"), f.get("cause")) not in expected
    ]


def done_when(summary: Summary, records: Sequence[SheetRecord]) -> list[tuple[str, bool]]:
    """Phase 1 spec §5 checks 2-6 (1 = tests/lint, 7 = the commit and tag, are outside the report)."""
    pm_ok = all(_found(records, code, "rated_speed_rpm", "judgement", "sync_speed") for code in PM_MOTORS)
    image_ok = any(
        r.code == IMAGE_SHEET and any(f.get("type") == "image_read" for f in r.flags) for r in records
    )
    return [
        (f"strict accuracy >= {MIN_ACCURACY:.0%}", summary.accuracy >= MIN_ACCURACY),
        (
            f"{DEV_SHEETS}/{DEV_SHEETS} sheets call run_physics_check",
            summary.sheets == DEV_SHEETS and summary.sheets_called_check == DEV_SHEETS,
        ),
        (
            f"{DEV_SHEETS}/{DEV_SHEETS} valid final answers",
            summary.sheets == DEV_SHEETS and summary.valid_finals == DEV_SHEETS,
        ),
        (f"cost <= ${MAX_AVG_COST:.4f}/sheet (avg)", summary.avg_cost <= MAX_AVG_COST),
        (f"no sheet > ${MAX_SHEET_COST:.3f}", summary.max_cost <= MAX_SHEET_COST),
        (f"all {len(EXPECTED)} expected flags FOUND", all(_found(records, *e) for e in EXPECTED)),
        ("3 PM motors: judgement / sync_speed on rated_speed_rpm", pm_ok),
        (f"{IMAGE_SHEET}: image_read flags", image_ok),
    ]


def _row(*cells: object) -> str:
    """One markdown table row."""
    return "| " + " | ".join(str(c) for c in cells) + " |"


def _value_page(flag: dict[str, Any], side: str) -> str:
    return f"{flag.get(side + '_value')} (p{flag.get(side + '_page')})"


def _pct(x: float) -> str:
    return f"{x:.1%}"


def build(
    records: Sequence[SheetRecord], *, commit: str, ledger_total: float, not_run: Sequence[str] = ()
) -> str:
    s = summarise(records)
    out = [
        f"# eval-dev {commit} ({config.PROMPT_VERSION}, effort {config.EFFORT})",
        "",
        f"Dev set (26 sheets; tuning set, not held out). Commit `{commit}`. Strict scorer (TRD §7).",
        "",
        "## 1. Summary",
        _row(
            "variant",
            "effort",
            "sheets",
            "fields scored",
            "correct",
            "missing",
            "wrong",
            "accuracy",
            "+name mapping",
            "avg $/sheet",
            "avg input tok",
            "avg reasoning tok",
            "avg s",
            "page check",
            "cached input",
            "tool calls/sheet",
            "called the check",
        ),
        "|" + "---|" * 17,
        _row(
            config.PROMPT_VERSION,
            config.EFFORT,
            s.sheets,
            s.fields_scored,
            s.correct,
            s.missing,
            s.wrong,
            f"{_pct(s.accuracy)} (+{s.doc_vs_db} doc≠DB, +{s.extra_in_doc} extra-but-printed)",
            _pct(s.mapped_accuracy),
            f"{s.avg_cost:.5f}",
            f"{s.avg_input:.0f}",
            f"{s.avg_reasoning:.0f}",
            f"{s.avg_seconds:.1f}",
            _pct(s.page_check_rate),
            _pct(s.cached_share),
            f"{s.avg_tool_calls:.1f}",
            f"{s.sheets_called_check}/{s.sheets}",
        ),
    ]
    errors = [r for r in records if r.status != "done"]
    if errors:
        out += ["", "Sheets with errors (scored all-missing; re-running the same commit retries them):"]
        out += [f"- {r.code}: {r.error}" for r in errors]
    if not_run:
        out += ["", f"Sheets not run (budget stop): {', '.join(not_run)}"]
    unknown = sorted({label for r in records for label in r.unknown_key_labels})
    if unknown:
        out += ["", f"Answer-key labels the scorer does not map (not scored): {', '.join(unknown)}"]
    out += [
        "",
        "## 2. Per field",
        "| field | correct | missing | wrong | doc≠DB | extra-but-printed |",
        "|---|---|---|---|---|---|",
    ]
    for fld in FIELDS:
        labels = [label for r in records for f, label, _ in r.scores if f == fld]
        if labels:
            counts = [labels.count(x) for x in ("missing", "wrong", "doc_vs_db", "extra_in_doc")]
            out.append(_row(fld, f"{labels.count('ok')}/{len(labels)}", *counts))
    out += [
        "",
        "## 3. Expected queued flags (06 §1.1)",
        "| sheet | field | expected | status | Ember's values |",
        "|---|---|---|---|---|",
    ]
    for sheet, fld, type_, cause in EXPECTED:
        hit = _found(records, sheet, fld, type_, cause)
        values = f"{_value_page(hit, 'chosen')} vs {_value_page(hit, 'other')}" if hit else ""
        out.append(f"| {sheet} | {fld} | {type_} / {cause} | {'FOUND' if hit else 'MISSING'} | {values} |")
    extras = _extras(records)
    out += [
        "",
        f"EXTRA queued flags ({len(extras)}): check each against the PDF and mark real or false.",
        "| sheet | field | type | cause | chosen (page) | other (page) | detail | real? |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for code, f in extras:
        out.append(
            _row(
                code,
                f.get("field"),
                f.get("type"),
                f.get("cause"),
                _value_page(f, "chosen"),
                _value_page(f, "other"),
                f.get("detail"),
                "",
            )
        )
    info = Counter(
        (f.get("type"), f.get("cause")) for r in records for f in r.flags if f.get("type") in INFO_TYPES
    )
    out += ["", "## 4. Info flags (not queued)", "| type | cause | count |", "|---|---|---|"]
    out += [f"| {t} | {c} | {n} |" for (t, c), n in sorted(info.items())]
    out += [
        "",
        "## 5. Cost",
        f"- total for these {s.sheets} sheets: ${sum(r.cost_usd for r in records):.4f} "
        "(includes results reused from an earlier run of this commit, e.g. the --limit 1 smoke sheet)",
        f"- per sheet: avg ${s.avg_cost:.5f}, max ${s.max_cost:.5f}",
        f"- ledger total after the run (Phase 0 opening included): ${ledger_total:.4f}",
    ]
    out += ["", "## 6. Phase 1 done-when checks (spec §5)", "| check | result |", "|---|---|"]
    out += [f"| {name} | {'PASS' if ok else 'FAIL'} |" for name, ok in done_when(s, records)]
    out += ["| every EXTRA flag hand-checked by Bhargavi | (to do) |", ""]
    return "\n".join(out)


def _image_pages(r: SheetRecord) -> int:
    return sum(c.get("tool") == "get_page_image" for c in r.tool_calls)


def _pred(r: SheetRecord, field_name: str) -> str:
    entry = ((r.final or {}).get("fields") or {}).get(field_name) or {}
    return str(entry.get("value", ""))


def compare_sources(
    corpus: Sequence[SheetRecord],
    dev: Sequence[SheetRecord],
    *,
    commit: str,
    compare: str,
    ledger_total: float,
    not_run: Sequence[str] = (),
) -> str:
    """eval/dev_corpus_<commit>.md: the same dev motors read from corpus PDFs vs dev PDFs (Bhargavi, Nov 29).

    Same keys, same strict scorer; every field whose value differs between the two runs is listed.
    """
    a, b = summarise(corpus), summarise(dev)
    lines = [
        f"# eval-dev on corpus PDFs {commit} ({config.PROMPT_VERSION}, effort {config.EFFORT})",
        "",
        f"The {a.sheets} dev motors that are in the corpus, read from their Common Crawl corpus PDFs and "
        "scored against the dev keys (strict scorer, TRD §7); compared with the same "
        f"{b.sheets} sheets of the dev-PDF run `{compare}`. Dev set: tuning set, not held out.",
        "",
        "| PDFs | run | sheets | fields scored | correct | missing | wrong | accuracy | +name mapping | "
        "avg $/sheet | avg tool calls | page images opened |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for label, run, s, records in (
        ("corpus", f"eval-dev-corpus-{commit}", a, corpus),
        ("dev", compare, b, dev),
    ):
        lines.append(
            f"| {label} | `{run}` | {s.sheets} | {s.fields_scored} | {s.correct} | {s.missing} | {s.wrong} | "
            f"{_pct(s.accuracy)} | {_pct(s.mapped_accuracy)} | {s.avg_cost:.5f} | {s.avg_tool_calls:.1f} | "
            f"{sum(_image_pages(r) for r in records)} |"
        )
    lines += ["", f"Accuracy difference (corpus - dev): {100 * (a.accuracy - b.accuracy):+.1f} points.", ""]
    by_code = {r.code: r for r in dev}
    diffs = []
    for r in corpus:
        d = by_code.get(r.code)
        if d is None:
            continue
        labels_a = {f: lab for f, lab, _ in r.scores}
        labels_b = {f: lab for f, lab, _ in d.scores}
        for field_name in sorted({*labels_a, *labels_b} | {f for f, *_ in r.scores}):
            va, vb = _pred(r, field_name), _pred(d, field_name)
            if va != vb or labels_a.get(field_name) != labels_b.get(field_name):
                diffs.append(
                    _row(
                        r.code,
                        field_name,
                        vb or "-",
                        labels_b.get(field_name, "not scored"),
                        va or "-",
                        labels_a.get(field_name, "not scored"),
                    )
                )
    lines += [
        f"## Every field that differs ({len(diffs)})",
        "",
        "| sheet | field | dev PDF value | dev score | corpus PDF value | corpus score |",
        "|---|---|---|---|---|---|",
        *diffs,
    ]
    errors = [r for r in corpus if r.status != "done"]
    if errors:
        lines += ["", "Sheets with errors (corpus run):", *(f"- {r.code}: {r.error}" for r in errors)]
    if not_run:
        lines += ["", f"Sheets not run (budget stop): {', '.join(not_run)}"]
    lines += ["", f"Ledger total after the run (Phase 0 opening included): ${ledger_total:.4f}"]
    return "\n".join(lines) + "\n"
