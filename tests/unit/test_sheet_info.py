"""Sheet info for the screens (Phase 3 U1, plan D15): description, text path, vendor URL. $0."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from backlog import intake, sheet_info

KINDS = {"CCPX1": {"kind": "motor", "desc": "3HP XP MOTOR"}, "EMPTY": {"kind": "other", "desc": ""}}


def test_description_is_the_packet_header_line_for_this_catalog() -> None:
    packet = (
        "=== PAGE 1 ===\n\n=== PAGE 2 ===\n"
        "CUSTOMER INFORMATION PACKET | OTHER9 - 1HP, 3600RPM\n"  # a different catalog's header is skipped
        "Customer Information Packet | ccpx1 - 3HP, 1755//1465RPM, 3PH, 60HZ, 182TC, XPFC, F1\n"
    )
    assert sheet_info.description(packet, "CCPX1", KINDS) == "3HP, 1755//1465RPM, 3PH, 60HZ, 182TC, XPFC, F1"


def test_description_falls_back_to_the_catalog_page_then_none() -> None:
    assert sheet_info.description("=== PAGE 1 ===\nno header", "CCPX1", KINDS) == "3HP XP MOTOR"
    assert sheet_info.description("=== PAGE 1 ===\n", "EMPTY", KINDS) is None
    assert sheet_info.description("=== PAGE 1 ===\n", "NOPE", KINDS) is None


def _row(code: str, stamp: str, status: str = "200", path: str = "infopacket") -> str:
    url = f"https://www.baldor.com/api/products/{code}/{path}"
    return json.dumps({"url": url, "status": status, "timestamp": stamp})


def test_source_urls_take_the_newest_archived_infopacket() -> None:
    lines = [
        _row("A1", "20240101000000"),
        _row("A1", "20240601000000"),
        _row("A1", "20241201000000", status="404"),  # not a capture of the PDF
        _row("B2", "20240101000000", path="infopacket/"),  # trailing slash is the same URL
        _row("C3", "20240101000000", path="catalog"),
        "",
    ]
    urls = sheet_info.source_urls(lines)
    assert urls == {
        "A1": "https://www.baldor.com/api/products/A1/infopacket",
        "B2": "https://www.baldor.com/api/products/B2/infopacket",
    }


def test_text_source_names_the_path_intake_took(
    make_pdf: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    blank = make_pdf("blank.pdf", ["", ""])
    assert sheet_info.text_source(blank, intake.packet_text(blank)) == "image_only"
    text = make_pdf("text.pdf", ["Frame | 213T\n" + "x" * 600])  # a real layout page: Phase 0's text
    assert sheet_info.text_source(text, intake.packet_text(text)) == "layout"
    short = make_pdf("short.pdf", ["Frame | 213T"])  # hollow by the rule, but nothing was rebuilt
    assert sheet_info.text_source(short, intake.packet_text(short)) == "layout"
    # hollow and a page rebuilt from positions (agent-v4.1): the packet differs from the layout text
    monkeypatch.setattr(intake, "positioned_rows", lambda pdf, index: "Enclosure | TEFC\n" + "y" * 600)
    assert sheet_info.text_source(short, intake.packet_text(short)) == "rebuilt"


def test_a_page_with_no_layout_text_rebuilt_from_positions_is_rebuilt(
    make_pdf: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review U1: an empty layout page that pdfium reads (form XObject) is rebuilt, not image_only."""
    blank = make_pdf("hollow.pdf", ["", ""])
    rows = "Frame | 213T " + "z" * 600
    monkeypatch.setattr(intake, "positioned_rows", lambda pdf, index: rows)
    assert sheet_info.text_source(blank, intake.packet_text(blank)) == "rebuilt"


def test_a_page_layout_mode_cannot_read_falls_back_like_intake(
    make_pdf: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypdf import PageObject

    pdf = make_pdf("odd.pdf", ["Frame | 213T " + "x" * 600])
    real = PageObject.extract_text

    def layout_fails(self: PageObject, *args: object, **kwargs: object) -> str:
        if kwargs.get("extraction_mode") == "layout":
            raise ValueError("layout mode can't read this page")
        return real(self)

    monkeypatch.setattr(PageObject, "extract_text", layout_fails)
    packet = intake.packet_text(pdf)
    assert sheet_info._layout_pages(pdf) == intake.page_texts(packet)  # same plain-text fallback
    assert sheet_info.text_source(pdf, packet) == "layout"
