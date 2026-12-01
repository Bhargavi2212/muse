"""Corpora, folder runs, the motor-word test, duplicates and trial selection (Phase 2 U3; 03 §1, TRD §1.3).

Kept out of intake.py on purpose: `backlog run` refuses unless intake.py is unchanged since the frozen tag
(commands.FROZEN_TAG, plan Q3), because intake decides the packet text Ember sees. Nothing here changes
what Ember sees.
"""

import csv
import json
import logging
import random
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

from backlog.errors import ConfigError
from backlog.intake import Manifests, manifest_motor_type, sha256
from backlog.intake import _norm_catalog as normalise_catalog  # one rule (03 §4); intake.py stays frozen
from backlog.models import SheetRef

log = logging.getLogger(__name__)

MOTOR_PAGES = 3  # spec U3: the motor-word test reads the first 3 pages
# A unit not glued to other letters: "5 HP", "5HP", "3.7kW", "1750RPM" match; "SHPX", "TRPM" don't.
_POWER = re.compile(r"(?<![a-z])(?:hp|kw)(?![a-z])", re.IGNORECASE)
_SPEED = re.compile(r"(?<![a-z])rpm(?![a-z])", re.IGNORECASE)


@dataclass(frozen=True)
class Corpus:
    """The sheets a run would process, plus manifest catalogs with no PDF (listed, not fatal; spec U3)."""

    refs: list[SheetRef]
    missing: list[str]


def _ref(pdf: Path, manifests: Manifests) -> SheetRef:
    return SheetRef(catalog=pdf.stem, pdf=pdf, motor_type_fallback=manifest_motor_type(pdf.stem, manifests))


def baldor_corpus(corpus_dir: Path, manifests: Manifests) -> Corpus:
    """Corpus `baldor`: PDFs in CORPUS_DIR whose catalog is in either manifest (3,433 expected; TRD §1.3)."""
    pdfs: dict[str, Path] = {}
    for p in sorted(corpus_dir.glob("*.pdf", case_sensitive=False)):
        key = normalise_catalog(p.stem)
        if key in pdfs:  # two files, one catalog: refuse rather than silently drop one
            raise ConfigError(f"{pdfs[key].name} and {p.name} are the same catalog {key} in {corpus_dir}")
        pdfs[key] = p
    wanted = sorted(manifests.ac | manifests.dc_or_unclear)
    return Corpus(
        refs=[_ref(pdfs[c], manifests) for c in wanted if c in pdfs],
        missing=[c for c in wanted if c not in pdfs],
    )


def dev_corpus(dev_dir: Path, manifests: Manifests) -> Corpus:
    """Corpus `dev`: the dev PDFs with an answer key next to them (`<catalog>.pdf` + `<catalog>.json`)."""
    pdfs = sorted(p for p in dev_dir.glob("*.pdf", case_sensitive=False) if p.with_suffix(".json").is_file())
    return Corpus(refs=[_ref(p, manifests) for p in pdfs], missing=[])


def folder_corpus(folder: Path, manifests: Manifests) -> Corpus:
    """`--folder <path>`: every PDF under the folder, sorted; motor-word test and duplicates come later."""
    pdfs = sorted(folder.rglob("*.pdf", case_sensitive=False))
    return Corpus(refs=[_ref(p, manifests) for p in pdfs], missing=[])


def is_motor_datasheet(pdf: Path) -> bool:
    """Spec U3 / 03 §1: False only if the PDF has text and its first 3 pages show no HP/kW **and** no RPM.

    A PDF without a text layer is never rejected (plan Q15, 03 §7): Ember reads its pages as images.
    A PDF that can't be read (corrupt, encrypted) is not rejected either: it runs and becomes an error sheet
    with its trace (07 §4: one sheet never stops a run).
    """
    try:
        reader = PdfReader(str(pdf))
        first = [page.extract_text() or "" for page in reader.pages[:MOTOR_PAGES]]
        text = "\n".join(first)
        if _POWER.search(text) or _SPEED.search(text):
            return True
        has_text = any(t.strip() for t in first) or any(
            (page.extract_text() or "").strip() for page in reader.pages[MOTOR_PAGES:]
        )
    except Exception as exc:  # pypdf raises many types on bad files; the agent will record the real error
        log.warning("%s can't be read for the motor test (%s); it will run", pdf.name, exc)
        return True
    return not has_text


def split_duplicates(refs: Iterable[SheetRef]) -> tuple[list[tuple[SheetRef, str]], list[SheetRef]]:
    """(first copy per content hash + its sha256, later copies). 03 §1: later copies are skipped.

    05 sheets is UNIQUE(run_id, sha256), so a later copy has no row of its own: runs count them (n_found vs
    n_sheets) and the CLI lists them.
    """
    seen: set[str] = set()
    kept: list[tuple[SheetRef, str]] = []
    dupes: list[SheetRef] = []
    for ref in refs:
        digest = sha256(ref.pdf)
        if digest in seen:
            dupes.append(ref)
        else:
            seen.add(digest)
            kept.append((ref, digest))
    return kept, dupes


def select_trial(
    refs: list[SheetRef], n: int, seed: int, include_dc: int, exclude: set[str]
) -> list[SheetRef]:
    """Spec U3 / §4 R1: a deterministic trial of `n` sheets, exactly `include_dc` from the DC-or-unclear list.

    Pools are sorted by catalog, catalogs in `exclude` (normalised) are removed, then `random.Random(seed)`
    samples each pool; the result is sorted by catalog. Raises ValueError if a pool is too small.
    """
    blocked = {normalise_catalog(c) for c in exclude}
    pool = sorted((r for r in refs if normalise_catalog(r.catalog) not in blocked), key=lambda r: r.catalog)
    dc = [r for r in pool if r.on_dc_list]
    ac = [r for r in pool if not r.on_dc_list]
    if not 0 <= include_dc <= n:
        raise ValueError(f"include_dc={include_dc} must be between 0 and n={n}")
    if len(dc) < include_dc or len(ac) < n - include_dc:
        raise ValueError(
            f"trial needs {include_dc} DC + {n - include_dc} AC; only {len(dc)} + {len(ac)} left"
        )
    rng = random.Random(seed)
    return sorted(rng.sample(dc, include_dc) + rng.sample(ac, n - include_dc), key=lambda r: r.catalog)


def load_codes(path: Path) -> set[str]:
    """A JSON list of catalog codes, e.g. eval/eval_codes.json (the 200 sealed motors; codes, no keys)."""
    codes = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(codes, list) or not all(isinstance(c, str) for c in codes):
        raise ValueError(f"{path} is not a JSON list of catalog codes")
    return set(codes)


# --- cross-vendor set (Phase 4 U2) --------------------------------------------------------------------------
# A written rule over the first pages' text: AutomationDirect cut sheets whose item is a motor, WEG data
# sheets, TECO submittals with nameplate data, IronHorse data sheets. Bhargavi, Nov 30: all are run; keyed:
# all WEG, 8 TECO, 3 per AD brand; IronHorse data sheets are run unkeyed; LS servo motors are their own row.
XV_PAGES = 2
XV_PAGES_TECO = 8  # TECO submittals can start their nameplate block on page 5 or later (Bhargavi, Nov 30)
AD_BRANDS = ("IronHorse", "LS Electric", "Leeson", "Marathon", "Toshiba", "WEG Electric")
KEY_BRANDS = ("IronHorse", "LS Electric", "Leeson", "Marathon", "Toshiba")  # 3 keyed each (GATES Nov 28)
TECO_KEYED = 8
XV_SEED = 20261130
# counts found on disk Nov 30 (GATES): a later scan off by more than 20% stops for Bhargavi. ad_template
# counts every AD cut-sheet motor (68 keyed-brand + 2 WEG Electric).
XV_EXPECTED = {"ad_template": 70, "weg": 27, "teco": 52, "ironhorse_ds": 19}  # teco: 54 - 2 PERF duplicates
_AD_ITEM = re.compile(
    r"\bBrand\s+(?P<brand>[A-Za-z][A-Za-z ]*?)\s+Item\s+(?P<item>Servo motor|Motor)\s+"
    r"(?!starter\b|protector\b|brushes\b|base\b|controller\b)"
)


@dataclass(frozen=True)
class XvSheet:
    code: str
    layout: str  # ad_template | weg | teco | ironhorse_ds
    brand: str

    @property
    def key(self) -> str:
        """Unique per document: one motor can have an AD cut sheet and a WEG data sheet."""
        return f"{self.layout}:{self.code}"


def classify_xvendor(folder: str, stem: str, text: str) -> XvSheet | None:
    """Layout and brand of one cross-vendor PDF from its first pages' text; None if not a motor sheet."""
    flat = " ".join(text.split())
    if "Cut Sheet" in flat and "automationdirect" in flat.lower():
        m = _AD_ITEM.search(flat)
        if m and m.group("brand") in AD_BRANDS:
            return XvSheet(stem.removesuffix("_cutsheet").upper(), "ad_template", m.group("brand"))
        return None
    if "DATA SHEET" in flat and "WEG" in flat and re.search(r"induction motor", flat, re.IGNORECASE):
        m = re.search(r"Catalog #\s*:\s*(\S+)", flat)
        return XvSheet(m.group(1).upper() if m else stem.upper(), "weg", "WEG")
    # the motor data sheet page is headed "NAMEPLATE INFORMATION", or only "TYPICAL PERFORMANCE" on some
    if folder.upper() == "TECO" and ("NAMEPLATE INFORMATION" in flat or "TYPICAL PERFORMANCE" in flat):
        return XvSheet(stem.upper(), "teco", "TECO")
    if "Premium Efficiency Motor" in flat and "DATA SHEET" in flat:
        m = re.search(r"\bMTS[A-Z0-9]+(?:-[A-Z0-9]+)+", flat)  # the printed catalog, as on its cut sheet
        return XvSheet(m.group(0) if m else stem.upper(), "ironhorse_ds", "IronHorse")
    return None


def first_pages_text(pdf: Path, pages: int = XV_PAGES) -> str:
    """The text of the first pages, page by page: a page pypdf can't read is skipped, not the whole file
    ('' only when no page is readable: such a PDF is not classified). Classification only: what Ember gets
    is the frozen intake's packet, checked separately."""
    try:
        reader = PdfReader(str(pdf))
        doc_pages = list(reader.pages[:pages])
    except Exception:
        log.warning("cross-vendor scan: %s can't be read", pdf.name)
        return ""
    texts = []
    for i, page in enumerate(doc_pages, 1):
        try:
            texts.append(page.extract_text() or "")
        except Exception:
            log.debug("cross-vendor scan: %s page %d can't be read", pdf.name, i)
    if not any(t.strip() for t in texts):
        log.warning("cross-vendor scan: %s has no readable text in its first %d pages", pdf.name, pages)
    return "\n".join(texts)


def draw_keyed(
    sheets: Iterable[XvSheet], seed: int = XV_SEED, unreadable: frozenset[str] = frozenset()
) -> set[str]:
    """Keys (`layout:code`) of the sheets Bhargavi keys: all WEG, TECO_KEYED TECO, 3 per AD brand in
    KEY_BRANDS (deterministic)."""
    by: dict[tuple[str, str], list[str]] = {}
    for s in sheets:
        if s.key not in unreadable:  # a packet the frozen intake can't read is run, never keyed (Nov 30)
            by.setdefault((s.layout, s.brand), []).append(s.key)

    def draw(group: tuple[str, str], n: int) -> set[str]:
        # one generator per group: a change in one group's sheets never moves another group's picks
        return set(random.Random(f"{seed}:{group[0]}:{group[1]}").sample(sorted(by.get(group, [])), n))

    keyed = set(by.get(("weg", "WEG"), []))
    keyed |= draw(("teco", "TECO"), TECO_KEYED)
    for brand in KEY_BRANDS:
        keyed |= draw(("ad_template", brand), 3)
    return keyed


def pick_demo_card(weg_with_url: Iterable[str], seed: int = XV_SEED) -> str:  # keys of WEG sheets
    """The WEG demo card, chosen before the run by rule (seed over WEG sheets with a vendor URL)."""
    return random.Random(seed).choice(sorted(weg_with_url))


def teco_perf_duplicates(sheets: Iterable[XvSheet]) -> set[str]:
    """TECO PERF_<x> performance sheets that repeat page 2 of the SUB_<x> submittal (same motor): dropped."""
    codes = {s.code for s in sheets if s.layout == "teco"}
    return {f"teco:{c}" for c in codes if c.startswith("PERF_") and "SUB_" + c.removeprefix("PERF_") in codes}


def xvendor_problems(sheets: Iterable[XvSheet]) -> list[str]:
    """Why the list needs Bhargavi before keying: a layout > 20% off, a keyed AD brand with < 3 sheets, fewer
    TECO than TECO_KEYED, or no WEG sheet with a vendor URL (checked before any draw)."""
    sheets = list(sheets)
    out = []
    if sum(1 for s in sheets if s.layout == "teco") < TECO_KEYED:
        out.append(f"fewer than {TECO_KEYED} TECO sheets to key")
    for layout, expected in XV_EXPECTED.items():
        n = sum(1 for s in sheets if s.layout == layout)
        if abs(n - expected) > 0.2 * expected:
            out.append(f"{layout}: {n} found, {expected} expected (more than 20% off)")
    for brand in KEY_BRANDS:
        n = sum(1 for s in sheets if s.layout == "ad_template" and s.brand == brand)
        if n < 3:
            out.append(f"AD brand {brand}: {n} sheets, 3 needed for keying")
    return out


def xvendor_run_names(rows: list[dict[str, str]]) -> list[str]:
    """Each manifest row's name in a run (its sheets.catalog_file): the code, or `<code>@cutsheet` /
    `<code>@datasheet` when one code is printed on documents of two layouts."""
    layouts_of: dict[str, set[str]] = {}
    for r in rows:
        layouts_of.setdefault(r["code"], set()).add(r["layout"])
    suffix = {"ad_template": "@cutsheet", "ironhorse_ds": "@datasheet"}
    return [r["code"] + (suffix.get(r["layout"], "") if len(layouts_of[r["code"]]) > 1 else "") for r in rows]


def xvendor_corpus(manifest: Path, phase0: Path) -> Corpus:
    """Corpus `xvendor`: every sheet of eval/xvendor/manifest.csv (keyed or not), PDFs under PHASE0_DIR.

    The catalog is the sheet's code. A code printed on two documents of one motor (an AD cut sheet and a WEG
    or IronHorse data sheet) is told apart: `<code>@cutsheet` / `<code>@datasheet` for the AD and IronHorse
    data-sheet copies. Names are unique over the corpus. No manifest motor type: Ember decides."""
    if not manifest.is_file():
        raise ConfigError(f"{manifest} is missing: run `backlog xvendor-list` first")
    with manifest.open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    refs, missing = [], []
    for r, catalog in zip(rows, xvendor_run_names(rows), strict=True):
        pdf = phase0 / r["path"]
        if pdf.is_file():
            refs.append(SheetRef(catalog=catalog, pdf=pdf, motor_type_fallback=None))
        else:
            missing.append(catalog)
    names = [r.catalog for r in refs] + missing
    if len(names) != len(set(names)):
        dup = sorted({n for n in names if names.count(n) > 1})
        raise ConfigError(f"{manifest}: two sheets would share a run name: {dup}")
    return Corpus(refs=refs, missing=missing)
