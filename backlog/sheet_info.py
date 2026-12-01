"""Sheet info for the screens: description line, which text path intake used, vendor URL (Phase 3 U1, $0).

Sheet detail's header shows the catalog description and the text-layer note, and "open source PDF" links
to where the PDF came from (Phase 3 plan D15). None of this changes what Ember saw: `text_source` re-reads
the PDF with the frozen `intake` functions (agent-v4.1) and only names the path they took.
"""

import json
import re
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any, Literal

from pypdf import PdfReader

from backlog import intake

TextSource = Literal["layout", "rebuilt", "image_only"]
TEXT_SOURCES: tuple[TextSource, ...] = ("layout", "rebuilt", "image_only")
# "CUSTOMER INFORMATION PACKET | CCPX18346T - 3HP, 1755//1465RPM, 3PH, 60HZ, 182TC, XPFC, F1"
_HEADER = re.compile(r"customer information packet\s*\|\s*(\S+)\s+-\s+(.+)", re.IGNORECASE)
_INFOPACKET = re.compile(r"/api/products/([^/?#]+)/infopacket$")


def description(packet: str, catalog: str, kinds: Mapping[str, Mapping[str, Any]]) -> str | None:
    """The packet's header line for this catalog ("3HP, 1755//1465RPM, 3PH, ..."), else the Common Crawl
    catalog page's short description (`phase0/cc/catalog_kinds.json`), else None."""
    for line in packet.splitlines():
        m = _HEADER.search(line)
        if m and m.group(1).upper() == catalog.upper():
            return m.group(2).strip()
    desc = str((kinds.get(catalog) or {}).get("desc") or "").strip()
    return desc or None


def text_source(pdf: Path, packet: str) -> TextSource:
    """Which path `intake.packet_text` took for this PDF (agent-v4.1, intake's module docstring).

    image_only: no page of the packet has text. rebuilt: the sheet is hollow by intake's own rule (no page's
    layout text longer than `intake.SPARSE_LAYOUT_CHARS`) and the packet differs from that layout text, so
    some page was rebuilt from positions. Otherwise layout (Phase 0's text). The layout pass mirrors the first
    loop of `intake.packet_text`, which is frozen and can't be split; tests/data checks they agree.
    """
    if not any(p.strip() for p in intake.page_texts(packet)):
        return "image_only"
    layout = _layout_pages(pdf)
    hollow = all(len(t) <= intake.SPARSE_LAYOUT_CHARS for t in layout)
    if hollow and intake.page_texts(packet) != layout:
        return "rebuilt"
    return "layout"


def _layout_pages(pdf: Path) -> list[str]:
    """Each page's layout-mode text, cleaned the way `intake.packet_text` cleans it."""
    out = []
    for page in PdfReader(str(pdf)).pages:
        try:
            text = page.extract_text(extraction_mode="layout")
        except Exception:  # intake's rule: a page layout mode can't read falls back to plain text
            text = page.extract_text() or ""
        lines = (re.sub(r" {3,}", " | ", ln.strip()) for ln in (text or "").splitlines() if ln.strip())
        out.append("\n".join(lines))
    return out


def source_urls(index_lines: Iterable[str]) -> dict[str, str]:
    """Catalog → the vendor URL its PDF was archived from: the newest status-200 capture of
    `/api/products/<code>/infopacket` in Phase 0's Common Crawl index (the rule `cc_collect.best_rows` used
    to pick which capture to download)."""
    best: dict[str, tuple[str, str]] = {}
    for line in index_lines:
        if not line.strip():
            continue
        row = json.loads(line)
        url = str(row.get("url", "")).rstrip("/")
        m = _INFOPACKET.search(url)
        if m is None or str(row.get("status")) != "200":
            continue
        stamp = str(row.get("timestamp", ""))
        if m.group(1) not in best or stamp > best[m.group(1)][0]:
            best[m.group(1)] = (stamp, url)
    return {code: url for code, (_, url) in best.items()}


def extra_urls(index_lines: Iterable[str]) -> dict[str, str]:
    """PDF file name (lower case) → the vendor URL it was archived from: the newest status-200 capture in
    Phase 0's Common Crawl index of the cross-vendor folders (Phase 4 U2). No capture, no URL."""
    best: dict[str, tuple[str, str]] = {}
    for line in index_lines:
        if not line.strip():
            continue
        row = json.loads(line)
        url = str(row.get("url", ""))
        if str(row.get("status")) != "200" or not url.lower().split("?")[0].endswith(".pdf"):
            continue
        name = url.split("?")[0].rsplit("/", 1)[-1].lower()
        stamp = str(row.get("timestamp", ""))
        if name not in best or stamp > best[name][0]:
            best[name] = (stamp, url)
    return {name: url for name, (_, url) in best.items()}
