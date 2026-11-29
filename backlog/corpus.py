"""Corpora, folder runs, the motor-word test, duplicates and trial selection (Phase 2 U3; 03 §1, TRD §1.3).

Kept out of intake.py on purpose: `backlog run` refuses unless intake.py is unchanged since the frozen tag
(commands.FROZEN_TAG, plan Q3), because intake decides the packet text Ember sees. Nothing here changes
what Ember sees.
"""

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
