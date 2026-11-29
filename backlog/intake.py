"""Intake: hashing, de-duplication, text layer, packet text, single-page PDFs, manifests (TRD §1.2, 03 §1).

`packet_text` is Phase 0's function (research/phase0/run_phase0.py) with the PDF path passed in instead of a
catalog code; on every dev sheet its output is byte-identical (tests/data/test_intake_data.py). Ember was
measured on this text.

agent-v4.1 (Bhargavi, Nov 28): on most Common Crawl corpus PDFs every page's content is drawn inside a form
XObject, which pypdf's layout mode doesn't read, so layout text is only the page header while plain
extraction has the whole table. For such a hollow sheet only (no page with more than SPARSE_LAYOUT_CHARS
of layout text), pages are rebuilt from the positions of their text: pieces on one
baseline become one "a | b | c" line, top to bottom, like layout mode's output (pypdfium2 reads the form
XObjects; it is already the page renderer, TRD §1.1). Any sheet with a real layout page (all 26 dev sheets)
keeps Phase 0's exact text.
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

import pypdfium2 as pdfium
from pypdf import PdfReader, PdfWriter

from backlog.models import PdfInfo

logging.getLogger("pypdf").setLevel(
    logging.ERROR
)  # Phase 0: silence 'rotated text' warnings on drawing pages
log = logging.getLogger(__name__)

PAGE_HEADER = re.compile(r"=== PAGE (\d+) ===")
SPARSE_LAYOUT_CHARS = 150  # agent-v4.1: layout text this short (cleaned) is the page header only
RICH_TEXT_CHARS = 500  # ...while the positioned text holds the page's table
ROW_TOLERANCE = 2.0  # points: text pieces this close vertically are one row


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
    """Text of EVERY page, layout mode so table columns stay aligned (Phase 0), with the agent-v4.1 fallback.

    agent-v4.1: only when NO page of the sheet has more than SPARSE_LAYOUT_CHARS of layout text (a sheet
    whose whole content is in form XObjects), each page with more than RICH_TEXT_CHARS of positioned text
    is rebuilt from positions. A sheet with any real layout page is exactly Phase 0's text.
    """
    pages = PdfReader(str(pdf)).pages
    out = []
    for i, pg in enumerate(pages, 1):
        try:
            t = pg.extract_text(extraction_mode="layout")
        except Exception:  # Phase 0 behaviour: fall back to plain extraction for pages layout mode can't read
            log.debug("layout extraction failed on page %d of %s; using plain text", i, pdf.name)
            t = pg.extract_text() or ""
        lines = (re.sub(r" {3,}", " | ", ln.strip()) for ln in (t or "").splitlines() if ln.strip())
        out.append("\n".join(lines))
    if all(len(t) <= SPARSE_LAYOUT_CHARS for t in out):  # hollow sheet: layout mode saw headers only
        for i in range(len(pages)):
            rows = positioned_rows(pdf, i)
            if len(rows) > RICH_TEXT_CHARS:
                out[i] = rows
    return "\n".join(f"=== PAGE {i} ===\n{t}" for i, t in enumerate(out, 1))


def positioned_rows(pdf: Path, index: int) -> str:
    """Page `index` (0-based) rebuilt into rows from pypdfium2's text rectangles (agent-v4.1).

    pdfium reads the text drawn inside form XObjects (pypdf's layout mode doesn't). Each text rectangle's
    baseline is grouped within ROW_TOLERANCE points; rows run top to bottom, pieces left to right, joined
    with " | " as packet_text's tables are. Chosen over a pypdf position rebuild, which left the later rows
    of the table as unlabelled values (Bhargavi's comparison, Nov 29: CEUHM3546T p2-4, 1251 p2-3).
    """
    try:
        doc = pdfium.PdfDocument(str(pdf))
        try:
            page = doc[index]
            textpage = page.get_textpage()
            pieces = []
            for i in range(textpage.count_rects()):
                left, bottom, right, top = textpage.get_rect(i)
                text = " ".join(textpage.get_text_bounded(left, bottom, right, top).split())
                if text:
                    pieces.append((bottom, left, text))
        finally:
            doc.close()
    except Exception:  # an unreadable page keeps the layout text it had
        log.debug("pdfium text extraction failed on page %d of %s; keeping layout text", index + 1, pdf.name)
        return ""
    rows: list[tuple[float, list[tuple[float, str]]]] = []
    for y, x, text in sorted(pieces, key=lambda p: -p[0]):
        if rows and abs(rows[-1][0] - y) <= ROW_TOLERANCE:
            rows[-1][1].append((x, text))
        else:
            rows.append((y, [(x, text)]))
    return "\n".join(" | ".join(t for _, t in sorted(cells)) for _, cells in rows)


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
