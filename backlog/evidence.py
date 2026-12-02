"""Evidence (Phase 4 U8; 02 §4.6, TRD §3 `GET /evidence`, replay `evidence.json`).

Reads committed files only. Every number is copied out of its source file by a pattern; a source that is
missing, or a pattern that no longer matches, stops the build (ConfigError), so a stale or hand-typed number
can't reach the screen. Each item names its sources; `sources` hashes every file read.
"""

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from backlog.errors import ConfigError
from backlog.models import (
    EvidenceItem,
    EvidenceOut,
    EvidencePlain,
    EvidenceSection,
    EvidenceSource,
    EvidenceTable,
)

REPO_URL = "https://github.com/Bhargavi2212/muse"
SEALED = "eval/sealed_results.md"
SEALS = "eval/SEALS.md"  # linked, not read: the hashes of the held-out answer files
DEV = "eval/dev_variance_agent-v4.md"
RUN_JSON = "web/public/replay/runs/full-42060e7/run.json"
PRECISION = "eval/flag_precision.md"
F12 = "eval/f12_check.md"
GATES = "docs/GATES.md"
BASELINE = "eval/baseline_results.md"
BASELINE_XV = "eval/baseline_xvendor_results.md"
XV = "eval/xvendor_results.md"
XV_CONTRA = "eval/xvendor_contradictions.md"
COST = "eval/cost.md"
PHYSICS = "eval/physics_tests.md"
ABLATIONS = "eval/ablations.md"
CITATIONS = "eval/page_citations.md"
SIDE_BY_SIDE = ("eval/baseline/CCPX18346T.json", "eval/baseline/xvendor/weg__00218ET3E56CFL-S.json")
QUEUED = ("contradiction", "check_fail", "register_mismatch")


class _Reader:
    """Reads committed files once and remembers which were read (for `sources`)."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo
        self.read: dict[str, str] = {}

    def text(self, path: str) -> str:
        if path not in self.read:
            p = self.repo / path
            if not p.is_file():
                raise ConfigError(f"Evidence source {path} is missing")
            self.read[path] = p.read_text(encoding="utf-8")
        return self.read[path]

    def find(self, path: str, pattern: str) -> re.Match[str]:
        m = re.search(pattern, self.text(path), re.MULTILINE)
        if m is None:
            raise ConfigError(f"Evidence source {path} no longer matches {pattern!r}")
        return m

    def line(self, path: str, start: str) -> str:
        """The whole line that starts with `start` (markdown bold kept out)."""
        return self.find(path, rf"^{re.escape(start)}.*$").group(0).replace("**", "")

    def table(self, path: str, heading: str, caption: str) -> EvidenceTable:
        """The markdown table under `heading` (the first table after it)."""
        lines = self.text(path).splitlines()
        try:
            at = next(i for i, ln in enumerate(lines) if ln.strip() == heading)
        except StopIteration:
            raise ConfigError(f"Evidence source {path} has no heading {heading!r}") from None
        rows = []
        for ln in lines[at + 1 :]:
            if ln.startswith("|"):
                rows.append([c.strip().replace("**", "") for c in re.split(r"(?<!\\)\|", ln.strip())[1:-1]])
            elif rows:
                break
        if len(rows) < 3:
            raise ConfigError(f"Evidence source {path}: no table under {heading!r}")
        return EvidenceTable(caption=caption, columns=rows[0], rows=rows[2:], source=path)

    def json(self, path: str) -> Any:
        return json.loads(self.text(path))


def _item(label: str, value: str, *sources: str) -> EvidenceItem:
    return EvidenceItem(label=label, value=value, sources=list(sources))


def _sealed(r: _Reader) -> EvidenceSection:
    m = r.find(SEALED, r"^\| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| ([\d.]+%)")
    run = r.find(SEALED, r"Run `([^`]+)` · commit `(\w+)` · prompt ([\w.-]+)")
    commit = r.find("CLAUDE.md", r"seal commit (\w{7})").group(1)
    return EvidenceSection(
        id="sealed",
        title=f"Sealed eval: {m[1]} Baldor motors held out, scored once",
        items=[
            _item(
                "Strict accuracy",
                f"{m[6]}: {m[3]} of {m[2]} fields correct on {m[1]} sealed motors "
                f"(missing {m[4]}, wrong {m[5]}); run {run[1]}, prompt {run[3]}",
                SEALED,
            ),
            _item("Answer-file hashes (fixed before any run)", f"{REPO_URL}/blob/main/{SEALS}", "CLAUDE.md"),
            _item("Seal commit (keys hashed before any run)", f"{REPO_URL}/commit/{commit}", "CLAUDE.md"),
            _item(
                "Error sheets in the sealed set",
                r.find(SEALED, r"^## (Error sheets \(\d+, scored all-missing\))")[1],
                SEALED,
            ),
        ],
        tables=[r.table(SEALED, "## Per field", "Per field (strict scorer)")],
    )


def _dev(r: _Reader) -> EvidenceSection:
    n = r.find(DEV, r"Dev set \((\d+) sheets")[1]
    runs = r.find(DEV, r"^# agent-v4 run-to-run variance: (\d+) eval-dev runs")[1]
    return EvidenceSection(
        id="dev",
        title=f"Dev set: {n} sheets, {runs} runs of the same code (tuning set, not held out)",
        items=[_item("", r.find(DEV, r"^¹ .*$")[0], DEV), _item("", r.find(DEV, r"^² .*$")[0], DEV)],
        tables=[
            r.table(DEV, "## Accuracy and cost per run", "Accuracy and cost per run"),
            r.table(DEV, "## Real contradictions: how many runs queued each", "Real contradictions, per run"),
        ],
    )


def _flags(r: _Reader) -> EvidenceSection:
    run = r.json(RUN_JSON)
    queued: dict[str, int] = {}
    info: dict[str, int] = {}
    for f in run["flags"]:
        (info if f["status"] == "info" else queued)[f["type"]] = (
            info if f["status"] == "info" else queued
        ).get(f["type"], 0) + int(f["n"])
    types = sorted(set(queued) | set(info), key=lambda t: (t not in QUEUED, t))
    rows = [[t, str(queued.get(t, 0)), str(info.get(t, 0))] for t in types]
    return EvidenceSection(
        id="flags",
        title=f"Flags in the full run ({run['id']}, {run['n_sheets']:,} sheets)",
        items=[
            _item(
                "Queued for review",
                f"{sum(queued.values()):,} flags; info only: {sum(info.values()):,}",
                RUN_JSON,
            )
        ],
        tables=[
            EvidenceTable(
                caption="By type (queued = open for review; info = shown, not queued)",
                columns=["type", "queued", "info"],
                rows=rows,
                source=RUN_JSON,
            )
        ],
    )


def _precision(r: _Reader) -> EvidenceSection:
    n = r.find(PRECISION, r"^# Flag precision: `[^`]+`, (\d+) sampled flags")[1]
    return EvidenceSection(
        id="precision",
        title=f"Flag precision: {n} flags drawn at random from the full run's queue",
        items=[
            _item("Real", r.line(PRECISION, "**Precision (real):"), PRECISION),
            _item("Worth review", r.line(PRECISION, "**Worth review:"), PRECISION),
            _item(
                "Human check",
                r.find(PRECISION, r"^(?:\*\*)?Bhargavi.*$").group(0).replace("**", ""),
                PRECISION,
            ),
            _item(
                "How marked",
                "Flags marked independently by two Claude agents against the PDFs; "
                f"{r.find(PRECISION, r'(\d+) disagreements settled by Bhargavi')[1]} disagreements settled"
                " by Bhargavi.",
                PRECISION,
            ),
            _item("Finding (not a rule change)", r.line(PRECISION, "Both markers judged"), PRECISION),
        ],
        tables=[
            r.table(PRECISION, "## Per type · cause", "Per type · cause"),
            r.table(PRECISION, "## Per flag", "Per flag, with each marker's note and the vendor PDF"),
        ],
    )


def _f12(r: _Reader) -> EvidenceSection:
    reasons = r.find(F12, r"Ember's reasons on the (\d+): ([^.]+)\.")
    return EvidenceSection(
        id="f12",
        title="Why the sheet and the register differ (F12): Ember's reasons, partly checked",
        items=[
            _item(
                "Checked",
                f"{r.find(F12, r'^## Result: (.*)$')[1]}. Ember's reasons on the {reasons[1]}: "
                f"{reasons[2]}. {r.line(F12, 'The other ')}",
                F12,
            ),
        ],
        tables=[r.table(F12, "## Result: " + r.find(F12, r"^## Result: (.*)$")[1], "The check")],
    )


def _revisions(r: _Reader) -> EvidenceSection:
    caption = r.find(GATES, r'"(14 sheets re-checked against[^"]+)"')[1]
    return EvidenceSection(id="revisions", title="Revisions", items=[_item("", caption, GATES)])


def _side_by_side(r: _Reader, path: str) -> EvidenceTable:
    doc = r.json(path)
    has_key = any("key" in v for v in doc["fields"].values())
    cols = ["field", *(["key"] if has_key else []), "template parser", "verdict", "agent", "verdict"]
    rows = [
        [
            f,
            *([v.get("key", "")] if has_key else []),
            v["baseline"] or "(blank)",
            v["baseline_verdict"] or "-",
            v["agent"] or "(blank)",
            v["agent_verdict"] or "-",
        ]
        for f, v in doc["fields"].items()
    ]
    return EvidenceTable(caption=f"{doc['code']}, field by field", columns=cols, rows=rows, source=path)


def _baseline(r: _Reader) -> EvidenceSection:
    dev_b = r.find(BASELINE, r"^\| dev \|[^\n]*\| baseline \|[^\n]*\| ([\d.]+%) \|$")[1]
    dev_a = r.find(BASELINE, r"^\| dev \|[^\n]*\| agent \|[^\n]*\| ([\d.]+%) \|$")[1]
    xb = r.find(BASELINE_XV, r"^\| all keyed sheets \| (\d+) \| baseline \| ([^|]+) \|")
    xa = r.find(BASELINE_XV, r"^\| all keyed sheets \| \d+ \| agent \| ([^|]+) \|")
    r.find(BASELINE, r"^\| dev \| contradictions found \| 0 \|")  # the template's 0s, as measured
    r.find(BASELINE, r"^\| dev \| values read from page images \| 0 \|")
    pct = re.compile(r"\(([\d.]+%)\)")
    b_pct, a_pct = pct.search(xb[2])[1], pct.search(xa[1])[1]  # type: ignore[index]
    sentence = (
        f"A regex can copy Baldor's own layout ({dev_b} vs {dev_a} on dev); it can't check the sheet "
        f"(0 contradictions, 0 image reads) or read another vendor's layout ({b_pct} vs {a_pct} of "
        f"printed fields on {xb[1]} cross-vendor sheets)."
    )
    return EvidenceSection(
        id="baseline",
        title="What a regex can and can't do (template parser vs the agent)",
        items=[_item("", sentence, BASELINE, BASELINE_XV)],
        tables=[
            r.table(BASELINE, "## Accuracy", "Baldor: dev and sealed, same keys and scorer"),
            r.table(BASELINE, "## What the template can't do, by design", "What the template can't do"),
            r.table(BASELINE_XV, "## Accuracy per layout", "Other vendors, same sealed keys and rules"),
            *(_side_by_side(r, p) for p in SIDE_BY_SIDE),
        ],
    )


def _xvendor(r: _Reader) -> EvidenceSection:
    head = r.find(XV, r"Strict accuracy on the keyed sheets: (\d+) of (\d+) fields \(([\d.]+%)\)")
    printed = r.find(XV, r"Printed fields: ([^;]+) correct")[1]
    n = r.find(XV, r"^# Cross-vendor eval: (\d+) keyed sheets")[1]
    return EvidenceSection(
        id="xvendor",
        title="Other vendors: AutomationDirect, WEG, TECO",
        items=[
            _item(
                "Accuracy",
                f"{head[1]} of {head[2]} fields ({head[3]}; printed fields {printed}) on {n} sheets "
                "keyed by two independent agents",
                XV,
            ),
            _item("Contradictions", r.line(XV_CONTRA, "**Contradictions found by the keyers"), XV_CONTRA),
            _item("TECO intake", r.find(XV, r"^TECO submittals: [^\n]*$")[0], XV),
            _item("Keys", r.find(XV, r"^Keys: Keys written[^\n]*$")[0].removeprefix("Keys: "), XV),
        ],
        tables=[r.table(XV, "## Keyed sheets per layout", "Keyed sheets per layout")],
    )


def _physics(r: _Reader) -> EvidenceSection:
    return EvidenceSection(
        id="physics",
        title="Physics check tests (Phase 0, before any spend)",
        items=[_item("", r.find(PHYSICS, r"^> (.*)$")[1], PHYSICS)],
        tables=[r.table(PHYSICS, "## Planted-error catch rates", "Planted-error catch rates")],
    )


def _ablations(r: _Reader) -> EvidenceSection:
    return EvidenceSection(
        id="ablations",
        title="Phase 0 ablations: what Ember was given",
        items=[_item("", r.find(ABLATIONS, r"^Copied from .*$")[0], ABLATIONS)],
        tables=[
            r.table(
                ABLATIONS,
                "# Phase 0 ablations: what Ember was given, and how well it read the dev set",
                "Dev set, strict scorer",
            )
        ],
    )


def _citations(r: _Reader) -> EvidenceSection:
    """eval/page_citations.md (Phase 4 U8, method fixed Dec 1): the headline lines, each with its table."""
    dev_line = r.find(CITATIONS, r"^\*\*Dev set .*$")[0]
    sample_line = r.find(CITATIONS, r"^\*\*Flag sample .*$")[0]
    return EvidenceSection(
        id="citations",
        title="Page citations: is each value visibly printed on the page Ember cites?",
        items=[
            _item("Dev set", dev_line.replace("**", ""), CITATIONS),
            _item("Flag sample", sample_line.replace("**", ""), CITATIONS),
        ],
        tables=[
            r.table(CITATIONS, dev_line, "Dev set: where the cited value is printed"),
            r.table(CITATIONS, sample_line, "Flag sample: where the cited value is printed"),
        ],
    )


def _cost(r: _Reader) -> EvidenceSection:
    return EvidenceSection(
        id="cost",
        title="Cost, from the ledger",
        items=[
            _item("Full run", r.line(COST, "**Full run "), COST),
            _item("Project", r.line(COST, "**Project total:"), COST),
            _item("Tokens", r.line(COST, "Full-run tokens:"), COST),
        ],
        tables=[r.table(COST, "## Per run", "Per run and purpose (agent sheets, F12 explanations)")],
    )


def _limits(r: _Reader) -> EvidenceSection:
    xv_c = r.find(XV_CONTRA, r"Ember flagged (\d) of the (\d) contradictions")
    frac = r.find(XV_CONTRA, r"In this run, (\d+) of the (\d+)\s+queued `check_fail` flags")
    teco = r.find(XV, r"TECO submittals: (\d+) of (\d+) ran without error")
    swap = r.find(GATES, r"PF/eff swapped (\d+/\d+) \(not catchable by physics")[1]  # Phase 0 planted errors
    dc = r.find(SEALED, r"^\| DC \| (\d+) \| (\d+) \| ([\d.]+%) \|$")
    keyed_teco = r.find(XV, r"^\| TECO submittal \| (\d+) \|")[1]
    reg = r.find(GATES, r"(\d+) dev sheets now; the (\d+) sealed keys become a register only after")
    n_xv = r.find(XV, r"^# Cross-vendor eval: (\d+) keyed sheets")[1]
    run_id = r.find(SEALED, r"Run `([^`]+)`")[1]
    dev_runs = r.find(DEV, r"^# agent-v4 run-to-run variance: (\d+) eval-dev runs")[1]
    cite = r.find(
        CITATIONS,
        r"^\*\*Flag sample .*Of the (\d+) cited values printed on the next or previous page, (\d+) are",
    )
    return EvidenceSection(
        id="limits",
        title="Honest limits",
        items=[
            _item(
                "",
                f"On other vendors Ember read the values correctly but flagged {xv_c[1]} of {xv_c[2]} sheet "
                "contradictions the keyers found (each second value was only in a page image Ember didn't "
                "open).",
                XV_CONTRA,
            ),
            _item(
                "",
                f"{frac[1]} of the {frac[2]} queued check_fail flags on other vendors are 1/3 or 1/2 HP "
                "motors that our frozen physics check reads as 1 HP: false flags from the checker.",
                XV_CONTRA,
            ),
            _item(
                "",
                f"One main vendor: the full run is Baldor only; the cross-vendor set is {n_xv} keyed sheets.",
                XV,
            ),
            _item(
                "",
                f"The frozen intake read {teco[1]} of {teco[2]} TECO submittals; every failure is an "
                "explosion-proof (XP) submittal.",
                XV,
            ),
            _item(
                "",
                f"The physics check can't catch a power factor / efficiency swap ({swap} caught among "
                "Phase 0's planted errors).",
                GATES,
            ),
            _item(
                "",
                f"Small samples: {keyed_teco} keyed TECO sheets; {dc[1]} DC motors in the sealed set "
                f"({dc[2]} fields, {dc[3]}).",
                XV,
                SEALED,
            ),
            _item(
                "",
                f"The register the sheets are compared with is our own answer keys ({reg[1]} dev motors, "
                f"plus the {reg[2]} sealed motors after the sealed lock), not a customer's register.",
                GATES,
            ),
            _item(
                "",
                'Ember\'s explanations can misstate the method: on CD1803R it said "AC formula" while '
                "the DC branch ran.",
                GATES,
            ),
            _item(
                "",
                "The CXT31004T-5 frame difference (405TC vs 405TSC) was not flagged in any agent-v4 run.",
                DEV,
            ),
            _item(
                "",
                f"One full run: the sealed and full-run numbers come from {run_id} alone; run-to-run "
                f"variance was measured on the dev set only ({dev_runs} runs).",
                SEALED,
                DEV,
            ),
            _item("", f"F12: {r.find(F12, r'^## Result: (.*)$')[1]}; {r.line(F12, 'The other ')}", F12),
            _item(
                "",
                "Ember sometimes points to the page next to where a value is printed (Baldor PDFs hide"
                f" text from neighbouring pages): in the flag sample, {cite[2]} of {cite[1]} cited values"
                " printed on the next or previous page are in the cited page's text layer outside its visible"
                " area.",
                CITATIONS,
            ),
        ],
    )


def _plain(r: _Reader) -> EvidencePlain:
    """The plain-language sentences' numbers (PHASE-4-plain-language §5), from the same sources."""
    s = r.find(SEALED, r"^\| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| ([\d.]+)%")
    base_sealed = r.find(BASELINE, r"^\| sealed \|[^\n]*\| baseline \|[^\n]*\| ([\d.]+)% \|$")[1]
    xb = r.find(BASELINE_XV, r"^\| all keyed sheets \| (\d+) \| baseline \| \*\*(\d+)/(\d+) ")
    xa = r.find(BASELINE_XV, r"^\| all keyed sheets \| \d+ \| agent \| \*\*(\d+)/(\d+) ")
    real = r.find(PRECISION, r"^\*\*Precision \(real\): (\d+) of (\d+) ")
    worth = r.find(PRECISION, r"^\*\*Worth review: (\d+) of \d+ ")
    human = r.find(PRECISION, r"^\*\*Bhargavi checked (\d+) of \d+ herself\*\*.*agreed on (\d+)/\d+")
    cost = r.find(COST, r"^\*\*Full run `[^`]+` \(the agent's calls\): \$([\d.]+) .*= \$([\d.]+) per 1,000")
    contra = r.find(XV_CONTRA, r"Ember flagged (\d) of the (\d) contradictions")
    teco = r.find(XV, r"TECO submittals: (\d+) of (\d+) ran without error")
    return EvidencePlain(
        sealed_motors=int(s[1]),
        sealed_correct=int(s[3]),
        sealed_scored=int(s[2]),
        sealed_per100=int(s[3]) * 100 // int(s[2]),  # rounded down
        sealed_pct=s[6],
        sealed_baseline_pct=base_sealed,
        xv_sheets=int(xb[1]),
        xv_printed_per100=int(xa[1]) * 100 // int(xa[2]),  # Ember's: rounded down
        xv_baseline_printed_per100=round(int(xb[2]) * 100 / int(xb[3])),  # the parser's: to nearest
        precision_n=int(real[2]),
        precision_real=int(real[1]),
        precision_worth=int(worth[1]),
        human_checked=int(human[1]),
        human_agreed=int(human[2]),
        full_run_usd=float(cost[1]),
        per_1000_usd=float(cost[2]),
        xv_contradictions_found=int(contra[2]),
        xv_contradictions_flagged=int(contra[1]),
        teco_unread=int(teco[2]) - int(teco[1]),
    )


def build(repo: Path) -> EvidenceOut:
    """Every section, from committed files; ConfigError if a source is missing or no longer matches."""
    r = _Reader(repo)
    plain = _plain(r)
    sections = [
        _sealed(r),
        _dev(r),
        _flags(r),
        _precision(r),
        _f12(r),
        _revisions(r),
        _baseline(r),
        _xvendor(r),
        _citations(r),
        _cost(r),
        _physics(r),
        _ablations(r),
        _limits(r),
    ]

    def committed(path: str) -> bytes:
        data = (repo / path).read_bytes()
        stored_as_is = path.startswith(("eval/", "web/public/replay/"))  # .gitattributes: -text
        return data if stored_as_is else data.replace(b"\r\n", b"\n")

    sources = [
        EvidenceSource(path=p, sha256=hashlib.sha256(committed(p)).hexdigest()) for p in sorted(r.read)
    ]
    return EvidenceOut(repo_url=REPO_URL, plain=plain, sections=sections, sources=sources)
