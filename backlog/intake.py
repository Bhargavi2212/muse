"""Intake: hashing, de-duplication, text layer, packet text, single-page PDFs, manifests (TRD §1.2, 03 §1).

`packet_text` is Phase 0's function (research/phase0/run_phase0.py) with the PDF path passed in instead of a
catalog code; its output is byte-identical (tests/data/test_intake_data.py). Ember was measured on this text.
"""

import base64
import hashlib
import io
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pypdf import PdfReader, PdfWriter

from backlog.models import PdfInfo

logging.getLogger("pypdf").setLevel(
    logging.ERROR
)  # Phase 0: silence 'rotated text' warnings on drawing pages
log = logging.getLogger(__name__)

PAGE_HEADER = re.compile(r"=== PAGE (\d+) ===")


def sha256(pdf: Path) -> str:
    """SHA-256 of the file's bytes (the sheet's identity in a run; 05 sheets.sha256)."""
    return hashlib.sha256(pdf.read_bytes()).hexdigest()


def dedupe(paths: Iterable[Path]) -> list[tuple[Path, str]]:
    """Keep the first file per distinct content hash (03-APP-FLOW §1: later copies are status=duplicate)."""
    seen: set[str] = set()
    kept: list[tuple[Path, str]] = []
    for path in paths:
        digest = sha256(path)
        if digest not in seen:
            seen.add(digest)
            kept.append((path, digest))
    return kept


def info(pdf: Path) -> PdfInfo:
    """Page count, text layer yes/no (any page with extractable text), and SHA-256 (07 §2.1)."""
    reader = PdfReader(str(pdf))
    has_text = any((page.extract_text() or "").strip() for page in reader.pages)
    return PdfInfo(pages=len(reader.pages), has_text=has_text, sha256=sha256(pdf))


def packet_text(pdf: Path) -> str:
    """Text of EVERY page, layout mode so table columns stay aligned (Phase 0, unchanged)."""
    out = []
    for i, pg in enumerate(PdfReader(str(pdf)).pages, 1):
        try:
            t = pg.extract_text(extraction_mode="layout")
        except Exception:  # Phase 0 behaviour: fall back to plain extraction for pages layout mode can't read
            log.debug("layout extraction failed on page %d of %s; using plain text", i, pdf.name)
            t = pg.extract_text() or ""
        t = "\n".join(re.sub(r" {3,}", " | ", ln.strip()) for ln in (t or "").splitlines() if ln.strip())
        out.append(f"=== PAGE {i} ===\n{t}")
    return "\n".join(out)


def plain_text(pdf: Path) -> str:
    """All pages, default extraction, joined by spaces: the text Phase 0's scorer searched (`in_document`)."""
    return " ".join((page.extract_text() or "") for page in PdfReader(str(pdf)).pages)


def page_texts(packet: str) -> list[str]:
    """Split a packet back into per-page text; index 0 = page 1 (for the page check, TRD §7)."""
    pages: list[list[str]] = []
    for line in packet.split("\n"):
        if PAGE_HEADER.fullmatch(line):
            pages.append([])
        elif pages:
            pages[-1].append(line)
    return ["\n".join(lines).strip("\n") for lines in pages]


def page_pdf_b64(pdf: Path, page: int) -> tuple[str | None, int]:
    """One page (1-based) as a single-page PDF in base64 for `get_page_image`: (b64 or None, page count)."""
    reader = PdfReader(str(pdf))
    if not 1 <= page <= len(reader.pages):
        return None, len(reader.pages)
    writer = PdfWriter()
    writer.add_page(reader.pages[page - 1])
    buf = io.BytesIO()
    writer.write(buf)
    return base64.b64encode(buf.getvalue()).decode(), len(reader.pages)


def _norm_catalog(catalog: str) -> str:
    """03-APP-FLOW §4: catalog numbers compare upper-case with spaces removed."""
    return re.sub(r"\s+", "", catalog).upper()


@dataclass(frozen=True)
class Manifests:
    """The two corpus manifests (TRD §1.3): AC motors, and DC-or-unclear motors."""

    ac: frozenset[str]
    dc_or_unclear: frozenset[str]

    @property
    def n_ac(self) -> int:
        """Number of catalogs in the AC manifest."""
        return len(self.ac)

    @property
    def n_dc(self) -> int:
        """Number of catalogs in the DC-or-unclear manifest."""
        return len(self.dc_or_unclear)


def load_manifests(ac_manifest: Path, dc_manifest: Path) -> Manifests:
    """AC list: one catalog per line. DC list: `catalog|description` per line (the file GATES hashed)."""
    ac = {_norm_catalog(ln) for ln in ac_manifest.read_text(encoding="utf-8").splitlines() if ln.strip()}
    dc = {
        _norm_catalog(ln.split("|", 1)[0])
        for ln in dc_manifest.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    }
    return Manifests(ac=frozenset(ac), dc_or_unclear=frozenset(dc))


def manifest_motor_type(catalog: str, manifests: Manifests) -> Literal["AC", "unknown"] | None:
    """Manifest fallback for motor type (TRD §2.3): AC list → AC; DC/unclear list → unknown; neither → None.

    The caller maps None to unknown as well (Phase 1 plan Q2); it stays distinct here so intake can report it.
    """
    key = _norm_catalog(catalog)
    if key in manifests.ac:
        return "AC"
    if key in manifests.dc_or_unclear:
        return "unknown"
    return None
