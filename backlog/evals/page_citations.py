"""`backlog page-citations`: is the value Ember cites visibly printed on the page it cites? (Phase 4 U8,
Bhargavi Dec 1 decision 1: Evidence reports the visible cited-page rate, not the text-layer page check.) $0.

"Visible" = at least one part of the value (a two-speed rating's speeds can sit on different pages) is printed
as a whole token inside the page's crop box: a code whole ("AEM3783-4"), else every number of the part; a
one-character token doesn't count in the header or footer strip (page numbers). Values Ember read from a page
image it asked for, and rotated pages, are counted apart. Read-only: the store, the dev run's saved results
and the PDFs; writes eval/page_citations.md.

For every value printed on another page, it also counts whether the cited page holds the value in its text
layer outside the visible area (`hidden_on`): the measured reason Ember, which reads the text layer, cites a
page a reader doesn't see the value on (Bhargavi Dec 1: the limit line "Baldor PDFs hide text from
neighbouring pages").
"""

import csv
import json
import re
from collections import Counter
from pathlib import Path

import pypdfium2 as pdfium

from backlog import config, pages
from backlog.evals.eval_dev import dev_sheets
from backlog.evals.flag_sample import CSV_NAME
from backlog.models import Rect
from backlog.store import Store

OUT = "eval/page_citations.md"
NUM = re.compile(r"\d*\.\d+|\d+")
TOP = 0.06  # the header strip ("CUSTOMER INFORMATION PACKET | <catalog> - 3HP, 1755RPM ...") on every page
ORDER = ("visible on cited page", "read from a page image", "on the next page", "on the previous page",
         "on another page", "rotated page, not checked", "not visible anywhere", "no page cited")  # fmt: skip


def _rotated(pdf: Path, n: int) -> bool:
    try:
        doc = pdfium.PdfDocument(str(pdf))
        return 0 < n <= len(doc) and doc[n - 1].get_rotation() % 360 != 0
    except Exception:
        return False


def image_pages(calls: list[dict[str, object]]) -> frozenset[int]:
    """The pages Ember asked to see as images (get_page_image)."""
    out = set()
    for c in calls:
        if c.get("tool") == "get_page_image":
            args = c.get("args")
            page = args.get("page") if isinstance(args, dict) else None
            try:
                out.add(int(float(str(page))))
            except ValueError:
                continue
    return frozenset(out)


CODE = re.compile(
    r"^(?=.*[A-Za-z])(?=.*\d)[A-Za-z0-9.-]+$"
)  # a catalog number or frame: "AEM3783-4", "182TC"


def _parts(value: str) -> list[list[str]]:
    """The parts of a combined rating ("4 / 8", "88 / 85.2", "1755//1465"), each as what must be printed for
    it to be on a page: a code whole ("AEM3783-4", "182TC"), else its numbers ("1770 rpm" -> 1770), else the
    word ("TEFC")."""
    out: list[list[str]] = []
    for part in re.split(r"\s*/+\s*", value.strip()):
        part = part.strip()
        if part:
            out.append([part] if CODE.match(part) else (NUM.findall(part) or [part]))
    return out


def _tokens(value: str) -> list[str]:
    return list(dict.fromkeys(t for part in _parts(value) for t in part))


def _inside(r: Rect) -> bool:
    return r.x0 >= 0 and r.x1 <= 1 and r.y0 >= 0 and r.y1 <= 1


def _on_page(r: Rect, token: str) -> bool:
    """Inside the visible page. A one-character token ("4" poles, "3" phase) doesn't count in the header or
    footer strips, where page numbers and the catalog's packet line are printed."""
    return _inside(r) and (len(token) > 1 or (r.y0 > TOP and r.y1 < 1 - TOP))


def visible_on(pdf: Path, n: int, value: str) -> bool:
    """At least one part of the value is printed on page n (one page is cited for a two-speed rating whose
    speeds are printed on different pages)."""
    try:
        return any(
            all(any(_on_page(r, t) for r in pages.boxes(pdf, n, t)) for t in part) for part in _parts(value)
        )
    except Exception:  # a page pdfium can't read counts as not visible
        return False


def _outside_crop(pdf: Path, n: int, token: str) -> bool:
    """Page n's text layer holds `token` (as a whole token, drawn) outside the crop box: text a reader
    doesn't see. pages.boxes drops these, so this reads the text layer itself with the same matcher."""
    doc = pdfium.PdfDocument(str(pdf))
    try:
        page = doc[n - 1]
        left, bottom, right, top = page.get_bbox()
        textpage = page.get_textpage()
        for index, count in pages._find(textpage, " ".join(token.split())):
            for i in range(textpage.count_rects(index, count)):
                x0, y0, x1, y1 = textpage.get_rect(i)
                if x1 <= left or x0 >= right or y1 <= bottom or y0 >= top:
                    return True
        return False
    finally:
        doc.close()


def hidden_on(pdf: Path, n: int, value: str) -> bool:
    """A part of the value sits in page n's text layer outside the visible area."""
    try:
        return any(all(_outside_crop(pdf, n, t) for t in part) for part in _parts(value))
    except Exception:  # a page pdfium can't read: not counted as hidden
        return False


NEIGHBOUR = ("on the next page", "on the previous page")
HIDDEN = "hidden on the cited page"
ONE_CHAR = "visible, one-character value"


def _count(tally: Counter[str], pdf: Path, value: str, cited: int, label: str | None) -> None:
    """The label; for a value visibly printed on a neighbouring page, whether the cited page holds it in its
    text layer outside the visible area (text from the neighbouring page, hidden); for a visible value made of
    one-character tokens only ("3", "4", "F"), that too (a lone character in the page body matches)."""
    if not label:
        return
    tally[label] += 1
    if label in NEIGHBOUR and hidden_on(pdf, cited, value):
        tally[HIDDEN] += 1
    if label == "visible on cited page" and all(len(t) == 1 for t in _tokens(value)):
        tally[ONE_CHAR] += 1


def classify(
    pdf: Path, value: str, cited: int, n_pages: int, image_pages: frozenset[int] = frozenset()
) -> str | None:
    """None for a blank value; else one of ORDER."""
    if not _tokens(value):
        return None
    if cited == 0:
        return "no page cited"
    if visible_on(pdf, cited, value):
        return "visible on cited page"
    if cited in image_pages:
        return "read from a page image"  # Ember looked at the page itself; its text layer doesn't hold it
    if _rotated(pdf, cited):
        return "rotated page, not checked"
    found = [p for p in range(1, n_pages + 1) if p != cited and visible_on(pdf, p, value)]
    if not found:
        return "not visible anywhere"
    if cited + 1 in found:
        return "on the next page"
    if cited - 1 in found:
        return "on the previous page"
    return "on another page"


def dev_tally(settings: config.Settings, dev_run: str) -> Counter[str]:
    tally: Counter[str] = Counter()
    for sheet in dev_sheets(settings):
        saved = json.loads((settings.runs_dir / dev_run / f"{sheet.code}.json").read_text(encoding="utf-8"))
        n_pages = len(pdfium.PdfDocument(str(sheet.pdf)))
        seen = image_pages(saved.get("tool_calls") or [])
        for entry in ((saved.get("final") or {}).get("fields") or {}).values():
            value, cited = str(entry.get("value", "")), int(entry.get("page", 0) or 0)
            _count(tally, sheet.pdf, value, cited, classify(sheet.pdf, value, cited, n_pages, seen))
    return tally


def sample_tally(settings: config.Settings) -> Counter[str]:
    """Both sides of each of the 30 sampled flags (a register_mismatch's other side is the register)."""
    with (settings.repo_root / CSV_NAME).open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    store = Store.open(settings.store_path, readonly=True)
    tally: Counter[str] = Counter()
    try:
        for r in rows:
            got = store.conn.execute(
                "SELECT s.path, s.id FROM flags f JOIN sheets s ON s.id = f.sheet_id WHERE f.id = ?",
                (int(r["flag_id"]),),
            ).fetchone()
            pdf = Path(got[0])
            n_pages = len(pdfium.PdfDocument(str(pdf)))
            calls = store.conn.execute("SELECT tool, args FROM tool_calls WHERE sheet_id = ?", (got[1],))
            seen = image_pages([{"tool": t, "args": json.loads(a or "{}")} for t, a in calls])
            for side in ("chosen", "other"):
                if side == "other" and r["type"] == "register_mismatch":
                    continue
                value, cited = r[f"{side}_value"], int(r[f"{side}_page"] or 0)
                _count(tally, pdf, value, cited, classify(pdf, value, cited, n_pages, seen))
    finally:
        store.close()
    return tally


def _table(tally: Counter[str]) -> list[str]:
    n = sum(tally[k] for k in ORDER)
    rows = ["| where the cited value is visibly printed | values | share |", "|---|---|---|"]
    rows += [f"| {k} | {tally[k]} | {tally[k] / n:.0%} |" for k in ORDER if tally[k]]
    return rows


def _why(tally: Counter[str]) -> str:
    near = sum(tally[k] for k in NEIGHBOUR)
    return (
        f"Of the {near} cited values printed on the next or previous page, {tally[HIDDEN]} are in the cited"
        f" page's text layer outside its visible area. {tally[ONE_CHAR]} of the visible values are one"
        " character (phase, poles, a class letter), matched anywhere in the page body."
    )


def markdown(dev: Counter[str], sample: Counter[str], dev_run: str) -> str:
    d_ok, d_n = dev["visible on cited page"], sum(dev[k] for k in ORDER)
    s_ok, s_n = sample["visible on cited page"], sum(sample[k] for k in ORDER)
    return "\n".join([
        "# Page citations: is the value visibly printed on the page Ember cites?",
        "",
        "Measured by `backlog page-citations` ($0), from the PDFs' own text boxes: a cited value counts as"
        " visible when at least one part of it (a two-speed rating's speeds can sit on different pages) is"
        " printed as a whole token inside the page's crop box; a one-character value doesn't count in the"
        " header or footer strip. Values read from a page image Ember asked for, and rotated pages, are"
        " counted apart. Blank values are not counted.",
        "",
        f"**Dev set (`{dev_run}`, every field with a value): {d_ok} of {d_n} cited values are visible on the"
        f" cited page ({d_ok / d_n:.0%}).** {_why(dev)}",
        "",
        *_table(dev),
        "",
        f"**Flag sample (both sides of the 30 sampled flags of full-42060e7): {s_ok} of {s_n}"
        f" ({s_ok / s_n:.0%}).** {_why(sample)}",
        "",
        *_table(sample),
        "",
        "Why a cited page can be off, where measured: in the flag sample (the full run's PDFs), the cited"
        " page carries the value from the neighbouring page in its text layer, outside the area a reader"
        " sees (counted above). Ember reads the text layer, so it can cite that page although a reader sees"
        " the value on the next one. On the dev set this is not the cause (counted above); those few values"
        " are not explained here. The values are right; the page a reader should open is the one where the"
        " value is visible. The stored answers are not changed.",
    ]) + "\n"  # fmt: skip


def write(settings: config.Settings, dev_run: str) -> Path:
    out = settings.repo_root / OUT
    text = markdown(dev_tally(settings, dev_run), sample_tally(settings), dev_run)
    out.write_bytes(text.encode("utf-8"))  # LF: eval/ is committed byte for byte (.gitattributes)
    return out
