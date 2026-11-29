"""Page renders and highlight boxes for the screens (Phase 3 U4; spec §2, TRD §3). Pure on a PDF path (L1).

pypdfium2 renders the page to PNG (it already renders pages for get_page_image's PDFs, TRD §1.1) and finds
text on it. A box is drawn only where the text is found on that page: no match, no box, never a guess.
Boxes are page-relative (0-1, origin top-left of the rendered crop box, as the PNG is drawn).

PDFium is not thread-safe, and a crash from two threads leaves it broken for the whole process (review U4:
1,400 of 1,500 calls failed with two workers). Every pdfium call in this process takes PDFIUM_LOCK: these
functions do, and any other in-process caller (the API's in-process runner, Phase 3 U5) must too.

Not drawn: text on a rotated page, text pdfium marks invisible (render mode 3 or 7) or white, and rects
outside the page. Known limit: text hidden under an image (e.g. a nameplate drawing laid over its own text
on ECS100T2H5EF4 p4) is ordinary text to pdfium and can still get a box.
"""

import ctypes
import io
import threading
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from backlog.models import Rect

RENDER_WIDTH = 1600  # px (spec §2)
PDFIUM_LOCK = threading.RLock()  # one pdfium call at a time in this process (see the module docstring)
INVISIBLE_MODES = frozenset({3, 7})  # FPDF_TEXTRENDERMODE_INVISIBLE, ..._CLIP
WHITE = 250  # fill channels at or above this on all of r, g, b: white text, not drawn for a reader
EDGE = 0.002  # rects may touch the page edge by this much (rounding), no further


class PageError(Exception):
    """The PDF can't be opened or has no such page."""


def page_count(pdf: Path) -> int:
    with PDFIUM_LOCK:
        doc = _open(pdf)
        try:
            return len(doc)
        finally:
            doc.close()


def render(pdf: Path, n: int, width: int = RENDER_WIDTH) -> bytes:
    """Page `n` (1-based) as a PNG `width` px wide."""
    with PDFIUM_LOCK:
        doc = _open(pdf)
        try:
            page = _page(doc, n)
            bitmap = page.render(scale=width / page.get_width(), may_draw_forms=True)
            image = bitmap.to_pil()
            bitmap.close()  # freed inside the lock (the image owns its own buffer)
        finally:
            doc.close()
    out = io.BytesIO()
    image.save(out, format="PNG", optimize=True)
    return out.getvalue()


def boxes(pdf: Path, n: int, text: str) -> list[Rect]:
    """Every place `text` appears on page `n` (1-based) as a whole token: case-insensitive, runs of spaces
    as one; no letter or digit right before it; after it, no letter or digit when it ends in a letter, and
    no digit (or decimal point and digit) when it ends in a digit, so "60" boxes "60HZ" but not "600" or
    "60.5", and "5" never boxes the 5 in "ECI2A10P5" or "1.15"."""
    query = " ".join(text.split())
    if not query:
        return []
    with PDFIUM_LOCK:
        doc = _open(pdf)
        try:
            page = _page(doc, n)
            if page.get_rotation() % 360:
                return []
            left, bottom, right, top = page.get_bbox()  # the crop box the render draws
            width, height = right - left, top - bottom
            textpage = page.get_textpage()
            found = _find(textpage, query)
            if not found and " " in query and not _digits_around_spaces(query):
                found = _find(textpage, query.replace(" ", ""))
            rects = []
            for index, count in found:
                for i in range(textpage.count_rects(index, count)):
                    x0, y0, x1, y1 = textpage.get_rect(i)
                    rect = Rect(x0=(x0 - left) / width, y0=(top - y1) / height,
                                x1=(x1 - left) / width, y1=(top - y0) / height)  # fmt: skip
                    if _on_page(rect):
                        rects.append(rect)
            return rects
        finally:
            doc.close()


def _open(pdf: Path) -> pdfium.PdfDocument:
    try:
        return pdfium.PdfDocument(str(pdf))
    except pdfium.PdfiumError as exc:
        raise PageError(f"{pdf.name} can't be read: {exc}") from exc


def _page(doc: pdfium.PdfDocument, n: int) -> pdfium.PdfPage:
    if not 1 <= n <= len(doc):
        raise PageError(f"no page {n} ({len(doc)} pages)")
    try:
        return doc[n - 1]
    except pdfium.PdfiumError as exc:
        raise PageError(f"page {n} can't be read: {exc}") from exc


def _find(textpage: pdfium.PdfTextPage, query: str) -> list[tuple[int, int]]:
    searcher = textpage.search(query, match_case=False)
    total = textpage.count_chars()
    hits = []
    while (hit := searcher.get_next()) is not None:
        index, count = hit
        if _whole_token(textpage, total, index, count, query) and _visible(textpage, index, count):
            hits.append((index, count))
    return hits


def _char(textpage: pdfium.PdfTextPage, total: int, i: int) -> str:
    """Character `i` by pdfium's own char index (search results index these, not get_text_range())."""
    if not 0 <= i < total:
        return ""
    code = pdfium_c.FPDFText_GetUnicode(textpage.raw, i)
    return chr(code) if 0 < code < 0x110000 else ""


def _whole_token(textpage: pdfium.PdfTextPage, total: int, index: int, count: int, query: str) -> bool:
    before, before2 = _char(textpage, total, index - 1), _char(textpage, total, index - 2)
    after, after2 = _char(textpage, total, index + count), _char(textpage, total, index + count + 1)
    if query[0].isalnum() and (before.isalnum() or (before in ".," and before2.isdigit())):
        return False
    if query[-1].isalpha() and after.isalnum():
        return False
    return not (query[-1].isdigit() and (after.isdigit() or (after in ".," and after2.isdigit())))


def _visible(textpage: pdfium.PdfTextPage, index: int, count: int) -> bool:
    """False when every char of the match is drawn invisible or white (it isn't on the page a reader sees)."""
    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    for i in range(index, index + count):
        obj = pdfium_c.FPDFText_GetTextObject(textpage.raw, i)
        if obj and pdfium_c.FPDFTextObj_GetTextRenderMode(obj) in INVISIBLE_MODES:
            continue
        if (
            pdfium_c.FPDFText_GetFillColor(textpage.raw, i, r, g, b, a)
            and min(r.value, g.value, b.value) >= WHITE
        ):
            continue
        return True
    return False


def _on_page(rect: Rect) -> bool:
    return rect.x0 >= -EDGE and rect.x1 <= 1 + EDGE and rect.y0 >= -EDGE and rect.y1 <= 1 + EDGE


def _digits_around_spaces(query: str) -> bool:
    """'5 0' must not become '50' (a different number) in the no-space retry."""
    return any(query[i - 1].isdigit() and query[i + 1].isdigit() for i, c in enumerate(query) if c == " ")
