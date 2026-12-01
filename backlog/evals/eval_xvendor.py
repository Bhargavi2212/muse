"""Cross-vendor keys (Phase 4 U2; CLAUDE.md §2.4/§2.5, TRD §7): templates filled by hand, and the seal.

`backlog xvendor-templates` writes one key file per keyed sheet of eval/xvendor/manifest.csv into
eval/xvendor/keys/: the 15 fields with **empty** values, plus for each field the pages whose text shows one of
its labels (a code search of the packet text Ember will see; no Ember, no values). Each value is filled
exactly as printed ("v1 ; v2" when the sheet prints several, as the Baldor keys are read by `score.load_key`),
or sets `not_printed: true`.

`backlog xvendor-seal` refuses a key with an empty value not marked `not_printed`, then writes
eval/xvendor/SEALS.md: the SHA-256 of every key file and of their concatenation (sorted by file name).
The keys and SEALS.md are committed and pushed **before** the cross-vendor run; `eval-xvendor` (U6)
verifies the hash.
"""

import csv
import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any

from backlog import config, intake, score
from backlog.errors import ConfigError
from backlog.models import MatchResult

MANIFEST = Path("eval") / "xvendor" / "manifest.csv"
KEYS_DIR = Path("eval") / "xvendor" / "keys"
SEALS = Path("eval") / "xvendor" / "SEALS.md"
XV_DIR = Path("eval") / "xvendor"
KEYING_RULES = XV_DIR / "KEYING_RULES.md"  # the exact instructions both keyers had
# the provenance files fixed by the seal with the keys (Bhargavi, Dec 1): both keyers' own keys, every
# difference between them and how each was settled, the third agent's audit
PROVENANCE_FILES = (KEYING_RULES, XV_DIR / "disagreements.md", XV_DIR / "audit.json")
PROVENANCE_DIRS = (XV_DIR / "keys_a", XV_DIR / "keys_b")
PROVENANCE = (
    "Keys written independently by two Claude agents (not Ember; fresh context, PDFs only, no Ember output, "
    "blind to each other), both following KEYING_RULES.md; every difference between them was formatting "
    "(750/750 fields equal under the scoring rules; 729/750 with units ignored, 21 notation differences "
    "settled by rule; on WEG 00218ET3EBM56CFL-S keying rule (2) also cut 6 fields both keyers agreed on to "
    "the 60 Hz column; disagreements.md); 5 sheets the keyers agreed on under the scoring rules audited "
    "by a third agent, 0 errors (audit.json, 75 fields)."
)
# Bhargavi's keying rules (Nov 30 / Dec 1), applied when the disagreements were settled:
SETTLEMENT_RULES = (
    "(1) 50 Hz alternate ratings are excluded: 60 Hz values only. (2) WEG 00218ET3EBM56CFL-S: the 60 Hz "
    "column only; service factor not_printed (its 60 Hz cell is blank). (3) LS servo power is kept as the "
    "printed watts. (4) NEMA design = the letter only; phase as printed."
)
log = logging.getLogger(__name__)
# Fixed before the run and written into SEALS.md (Bhargavi, Nov 30):
SCORING_RULES = (
    "(1) Percent fields (efficiency, power factor): a key value of 1 or less is a fraction and is read "
    "x100, as Ember's own value is (a printed PF '0.80' is 80 %); a decimal comma ('0,80') is a decimal "
    "point. (2) A field marked not_printed is scored: Ember must leave it blank; any value there is wrong "
    "(as a '-' Baldor key value). (3) Phase in words matches its digit: 'Three Phase' / '3-PHASE' = 3, "
    "'Single Phase' / 'SINGLE PHASE' = 1. (4) NEMA design 'Design B' = 'B' (also 'NEMA Design B', "
    "'Design Code B', 'B (NEMA)'). "
    "Otherwise the Phase 0 strict scorer (score.match), unchanged."
)


def normalise_value(field: str, value: str, *, key: bool) -> str:
    """Rules 1, 3, 4 (Bhargavi, Nov 30) before score.match. Rule 1 (fractions x100) is for the key only:
    score.match already scales Ember's own value, so scaling it here too would count it twice."""
    v = value
    if field in score.PERCENT_FIELDS and key:  # rule 1
        v = re.sub(
            r"(\d),(\d{1,2})(?!\d)", r"\1.\2", v
        )  # a decimal comma ("0,80", "95,4") is a decimal point
        # value numbers only: not the parts of a fraction such as "1/2 load"
        v = re.sub(r"(?<![\d./])(\d*\.\d+|\d+)(?![\d.]*/\d)", lambda m: _pct(m.group(1)), v)
    if field == "phase":  # rule 3
        v = re.sub(r"(?i)\b(?:single|one)(?:[\s-]*phases?)?\b", "1", v)
        v = re.sub(r"(?i)\bthree(?:[\s-]*phases?)?\b", "3", v)
        v = re.sub(r"(?i)\b([13])[\s-]*(?:phases?|ph)\b", r"\1", v)
    if (
        field == "nema_design_code"
    ):  # rule 4: "Design B", "NEMA Design B", "Design Code B", "NEMA B", "B (NEMA)"
        v = re.sub(r"(?i)\(\s*nema\s*\)", "", v)
        v = re.sub(r"(?i)\b(?:nema\s+)?(?:design(?:\s+code)?|nema)\b\s*:?\s*", "", v)
    return v.strip()


def _pct(number: str) -> str:
    x = float(number)
    return f"{x * 100:g}" if x <= 1 else number


def truth_of(entry: dict[str, Any], field: str) -> str:
    """The value a key field is scored against: '-' when not printed (rule 2), else the normalised value."""
    if entry.get("not_printed") is True:
        return "-"
    return normalise_value(field, str(entry.get("value", "")), key=True)


def match(field: str, entry: dict[str, Any], pred: str, *, key_voltage: str = "") -> MatchResult | None:
    """One cross-vendor field: the rules, then the strict scorer, which (as for Baldor) only requires the
    currents at the key's rated voltages: pass the key's voltage_v as `key_voltage`."""
    truth = truth_of(entry, field)
    return score.match(field, truth, normalise_value(field, pred, key=False), key_voltage=key_voltage)


# Labels that name each field on the three layouts (AD cut sheet, WEG data sheet, TECO submittal) and the
# IronHorse data sheet; only used to point Bhargavi at pages, never to fill a value.
LABELS: dict[str, tuple[str, ...]] = {
    "catalog_number": ("catalog", "model", "part number", "product code", "item"),
    "rated_power_hp": ("hp", "horsepower", "output", "kw"),
    "voltage_v": ("volt", "voltage", "volts"),
    "frequency_hz": ("hz", "frequency"),
    "full_load_current_a": ("amps", "amperes", "current", "fla", "full load amp"),
    "rated_speed_rpm": ("rpm", "speed"),
    "number_of_poles": ("poles", "pole"),
    "frame": ("frame",),
    "enclosure": ("enclosure", "tefc", "odp", "tenv", "teao", "degree of protection"),
    "efficiency_full_load_pct": ("efficiency", "eff"),
    "insulation_class": ("insulation", "ins. class", "insul"),
    "service_factor": ("service factor", "s.f.", "sf"),
    "power_factor_pct": ("power factor", "p.f.", "pf"),
    "phase": ("phase", "ph"),
    "nema_design_code": ("design", "nema"),
}
_LABEL_RE = {
    f: re.compile(
        r"(?<![a-z0-9])(?:" + "|".join(re.escape(w) for w in words) + r")(?![a-z0-9])", re.IGNORECASE
    )
    for f, words in LABELS.items()
}


def label_pages(page_texts: list[str]) -> dict[str, list[int]]:
    """For each field, the 1-based pages whose text shows one of its labels."""
    return {f: [i for i, text in enumerate(page_texts, 1) if rx.search(text)] for f, rx in _LABEL_RE.items()}


def key_template(row: dict[str, str], page_texts: list[str]) -> dict[str, Any]:
    """One empty key: the 15 fields (score.FIELDS order), no values, with their label pages."""
    pages = label_pages(page_texts)
    return {
        "code": row["code"],
        "layout": row["layout"],
        "brand": row["brand"],
        "url": row["url"],
        "pages": len(page_texts),
        "fields": {f: {"value": "", "not_printed": False, "label_pages": pages[f]} for f in score.FIELDS},
    }


def key_file_name(row: dict[str, str]) -> str:
    """`<layout>__<code>.json` (codes can start with a dot, e.g. AutomationDirect's '.2518ES1BW56C-S')."""
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", row["code"])
    return f"{row['layout']}__{safe}.json"


def keyed_rows(repo: Path) -> list[dict[str, str]]:
    path = repo / MANIFEST
    if not path.is_file():
        raise ConfigError(f"{path} is missing: run `backlog xvendor-list` first")
    with path.open(encoding="utf-8", newline="") as fh:
        return [r for r in csv.DictReader(fh) if r["keyed"] == "y"]


def write_templates(settings: config.Settings) -> list[Path]:
    """A template for every keyed sheet that has none yet; a key already started is never overwritten."""
    out = settings.repo_root / KEYS_DIR
    out.mkdir(parents=True, exist_ok=True)
    phase0 = settings.require("phase0_dir")
    written: list[Path] = []
    unreadable: list[str] = []
    for row in keyed_rows(settings.repo_root):
        target = out / key_file_name(row)
        if target.exists():
            continue
        try:
            texts = intake.page_texts(intake.packet_text(phase0 / row["path"]))
        except Exception as exc:  # the frozen intake can't read it: no template, reported
            unreadable.append(row["code"])
            log.warning("%s: the intake can't read the packet (%s): no template", row["code"], exc)
            continue
        target.write_text(json.dumps(key_template(row, texts), indent=2, ensure_ascii=False) + "\n", "utf-8")
        written.append(target)
    if unreadable:
        log.warning("no template for %d keyed sheets the intake can't read: %s", len(unreadable), unreadable)
    return written


def check_key(name: str, key: dict[str, Any], row: dict[str, str] | None = None) -> list[str]:
    """What stops a seal: a key for another sheet, a missing field, a value that isn't text, or an empty value
    not marked not_printed (or both set)."""
    problems = []
    if row is not None and (key.get("code"), key.get("layout")) != (row["code"], row["layout"]):
        problems.append(f"{name}: code/layout {key.get('code')}/{key.get('layout')} is not this sheet's")
    fields = key.get("fields", {})
    for f in score.FIELDS:
        entry = fields.get(f)
        if not isinstance(entry, dict):
            problems.append(f"{name}: {f} missing")
            continue
        if not isinstance(entry.get("value", ""), str) or not isinstance(
            entry.get("not_printed", False), bool
        ):
            problems.append(f"{name}: {f} value must be text in quotes and not_printed true/false")
            continue
        value, not_printed = entry.get("value", "").strip(), entry.get("not_printed") is True
        if not value and not not_printed:
            problems.append(f"{name}: {f} is empty and not marked not_printed")
        if value and not_printed:
            problems.append(f"{name}: {f} has a value and not_printed")
    return problems


def provenance_hashes(repo: Path, key_names: set[str]) -> list[tuple[str, str]]:
    """SHA-256 of each provenance file, and of each keyer's folder: the SHA-256 of its `name sha256` lines in
    name order (names covered). Each keyer must have exactly the keyed sheets' files."""
    out = []
    for f in PROVENANCE_FILES:
        if not (repo / f).is_file():
            raise ConfigError(f"{f.as_posix()} is missing: the seal fixes it with the keys")
        out.append((f.as_posix(), hashlib.sha256((repo / f).read_bytes()).hexdigest()))
    for d in PROVENANCE_DIRS:
        names = sorted(p for p in (repo / d).glob("*.json")) if (repo / d).is_dir() else []
        if {p.name for p in names} != key_names:
            raise ConfigError(
                f"{d.as_posix()}/ has {len(names)} keys, not the {len(key_names)} keyed sheets' files: the"
                " seal fixes both keyers' keys"
            )
        lines = "".join(f"{p.name} {hashlib.sha256(p.read_bytes()).hexdigest()}\n" for p in names)
        whole = hashlib.sha256(lines.encode("utf-8")).hexdigest()
        out.append((f"{d.as_posix()}/ ({len(names)} files; SHA-256 of their `name sha256` lines)", whole))
    return out


def seal(settings: config.Settings) -> tuple[str, int]:
    """Check every key, then write SEALS.md once: per-file SHA-256 and the SHA-256 of their concatenation."""
    repo = settings.repo_root
    if (repo / SEALS).exists():
        raise ConfigError(f"{SEALS} exists: the cross-vendor keys are sealed once")
    rows = keyed_rows(repo)
    by_file = {key_file_name(r): r for r in rows}
    provenance = provenance_hashes(repo, set(by_file))  # refuses before the key checks; nothing is written
    files = [repo / KEYS_DIR / name for name in by_file]
    missing = [p.name for p in files if not p.is_file()]
    if missing:
        raise ConfigError(f"keys missing for {len(missing)} keyed sheets: {', '.join(missing[:5])}")
    present = {p.name for p in (repo / KEYS_DIR).iterdir() if p.is_file()}
    extra = sorted(present - set(by_file))
    if extra:  # the seal covers exactly the keyed sheets: nothing unsealed sits beside them
        raise ConfigError(f"files in {KEYS_DIR.as_posix()} that are no keyed sheet's key: {', '.join(extra)}")
    problems: list[str] = []
    for p in files:
        try:
            key = json.loads(p.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ConfigError(f"{p.name} is not valid JSON ({exc}); fix it and run again") from exc
        problems += check_key(p.name, key, by_file[p.name])
    if problems:
        raise ConfigError(f"{len(problems)} key problems, not sealed: " + "; ".join(problems[:10]))
    files.sort(key=lambda p: p.name)
    whole = hashlib.sha256()
    lines = []
    for p in files:
        data = p.read_bytes()
        whole.update(data)
        lines.append(f"| `{KEYS_DIR.as_posix()}/{p.name}` | `{hashlib.sha256(data).hexdigest()}` |")
    digest = whole.hexdigest()
    manifest_sha = hashlib.sha256((repo / MANIFEST).read_bytes()).hexdigest()
    (repo / SEALS).write_text(
        "# Cross-vendor keys: seal\n\n"
        f"{PROVENANCE} "
        "Sealed by `backlog xvendor-seal` and committed and "
        "pushed **before** the cross-vendor run (CLAUDE.md §2.4/§2.5). `backlog eval-xvendor` verifies these "
        "hashes and scores once.\n\n"
        f"**SHA-256 of all {len(files)} key files concatenated in file-name order:** `{digest}`\n\n"
        f"**SHA-256 of `{MANIFEST.as_posix()}`** (which sheets are keyed, their layout): `{manifest_sha}`\n\n"
        f"Keying rules, fixed before the run: {SETTLEMENT_RULES} The keyers' instructions: "
        f"`{KEYING_RULES.as_posix()}` (hash below).\n\n"
        f"Scoring rules, fixed before the run: {SCORING_RULES}\n\n"
        "Provenance, sealed with the keys:\n\n| File | SHA-256 |\n|---|---|\n"
        + "\n".join(f"| `{n}` | `{h}` |" for n, h in provenance)
        + "\n\n"
        "| File | SHA-256 |\n|---|---|\n" + "\n".join(lines) + "\n",
        encoding="utf-8",
    )
    return digest, len(files)
