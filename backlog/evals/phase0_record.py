"""`backlog phase0-record`: eval/ablations.md and eval/physics_tests.md, copied from their sources (Phase 4
U8;
Bhargavi Dec 1: no hand-typed numbers; each value copied from its research/phase0 or GATES source with the
path and the source file's SHA-256; tests/integration/test_phase0_record.py checks every value is in it). $0.

After any edit to docs/GATES.md (its SHA-256 and line numbers move): `backlog phase0-record`, then
`backlog evidence-export`; the tests fail until both are re-run.
"""

import hashlib
import re
from pathlib import Path

from backlog.errors import ConfigError

SUMMARY = "research/phase0/summary.md"
RUNNER = "research/phase0/run_phase0.py"
AGENT = "research/phase0/agent_phase0.py"
LENIENT = "research/phase0/lenient_nov26/summary_lenient_nov26.md"
GATES = "docs/GATES.md"
ABLATIONS = "eval/ablations.md"
PHYSICS = "eval/physics_tests.md"
# What each Phase 0 variant sent to Ember, as run_phase0.py builds it (pdf_variant/body) and agent_phase0.py
# for the agent loop. Words only: every number in the files below is copied from SUMMARY or GATES.
VARIANTS = {
    "agent": "the agent (agent_phase0.py): packet text + physics check, search, page image tools",
    "agent2": "the agent with a revised prompt (agent_phase0.py variant agent2)",
    "coverv3": "the fewest pages (at most three) that mention every field, as PDF, v3 instructions",
    "full": "the whole PDF",
    "p1": "the first PDF page only",
    "p12": "the first two PDF pages",
    "spec": "the spec page code picked, as PDF",
    "spec2": "the two spec pages code picked, as PDF",
    "spec2v2": "the two spec pages, v2 instructions",
    "textv3": "the text layer only (no PDF), v3 instructions",
}


def committed_sha(path: Path) -> str:
    """SHA-256 of the file as committed (LF: these sources are text=auto eol=lf, .gitattributes)."""
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _lines(repo: Path, rel: str) -> list[str]:
    path = repo / rel
    if not path.is_file():
        raise ConfigError(f"{rel} is missing")
    return path.read_text(encoding="utf-8").splitlines()


def ablations(repo: Path) -> str:
    lines = _lines(repo, SUMMARY)
    head = next(i for i, ln in enumerate(lines) if ln.startswith("| variant |"))
    rows = [ln for ln in lines[head + 2 :] if ln.startswith("|")]
    rows = rows[: next((i for i, ln in enumerate(rows) if not ln.startswith("| ")), len(rows))]
    unknown = [r.split("|")[1].strip() for r in rows if r.split("|")[1].strip() not in VARIANTS]
    if unknown:
        raise ConfigError(f"{SUMMARY}: variants without a description: {unknown}")
    total = next(ln for ln in lines if ln.startswith("Total spend (ledger):"))
    sha = committed_sha(repo / SUMMARY)
    out = [
        "# Phase 0 ablations: what Ember was given, and how well it read the dev set",
        "",
        f"Copied from `{SUMMARY}` (SHA-256 `{sha}`, lines {head + 1}-{head + 2 + len(rows)}); variant"
        f" meanings from `{RUNNER}` (`cover_pages`, `pdf_variant`, `body`) and `{AGENT}`. Dev set, strict"
        " scorer, Phase 0, before the product was built. Not re-run.",
        "",
        f"Earlier figures in docs/GATES.md's Phase 0 tables (for example the full PDF and the two spec pages)"
        f" came from the first, lenient scorer (`{LENIENT}`); this table is the strict rescore.",
        "",
        f"{total} (source line {lines.index(total) + 1}).",
        "",
        "| what Ember was given | " + lines[head].removeprefix("| "),
        "|---|" + lines[head + 1].removeprefix("|"),
    ]
    out += [f"| {VARIANTS[r.split('|')[1].strip()]} | " + r.removeprefix("| ") for r in rows]
    return "\n".join(out) + "\n"


def physics(repo: Path) -> str:
    lines = _lines(repo, GATES)
    at = next(i for i, ln in enumerate(lines) if ln.startswith("Physics check tested free before any spend:"))
    line = lines[at]
    rates = re.findall(r"([A-Za-z0-9/ x-]+?) (\d+/\d+)", line.split("planted-error catch rates:")[1])
    sha = committed_sha(repo / GATES)
    out = [
        "# Physics check tests (Phase 0, before any spend)",
        "",
        f"Copied from `{GATES}` line {at + 1} (SHA-256 `{sha}`), verbatim:",
        "",
        f"> {line}",
        "",
        "## Planted-error catch rates",
        "| planted error | caught |",
        "|---|---|",
        *(f"| {name.strip(' ,')} | {rate} |" for name, rate in rates),
    ]
    return "\n".join(out) + "\n"


def write(repo: Path) -> tuple[Path, Path]:
    (repo / ABLATIONS).write_text(ablations(repo), encoding="utf-8")
    (repo / PHYSICS).write_text(physics(repo), encoding="utf-8")
    return repo / ABLATIONS, repo / PHYSICS
