"""Intake on generated PDFs (Phase 1 spec U6; 07 §2.1 intake.info / packet_text)."""

import base64
import hashlib
import io
from collections.abc import Callable
from pathlib import Path

import pytest
from pypdf import PdfReader
from pypdf._page import PageObject

from backlog import intake


def test_sha256_and_info(make_pdf: Callable[..., Path]) -> None:
    pdf = make_pdf("a.pdf", ["Speed | 1775 RPM", "Frame | 213T"])
    info = intake.info(pdf)
    assert info.pages == 2
    assert info.has_text is True
    assert info.sha256 == hashlib.sha256(pdf.read_bytes()).hexdigest() == intake.sha256(pdf)


def test_no_text_layer(make_pdf: Callable[..., Path]) -> None:
    assert intake.info(make_pdf("blank.pdf", ["", ""])).has_text is False


def test_dedupe_keeps_first_copy(make_pdf: Callable[..., Path], tmp_path: Path) -> None:
    a = make_pdf("a.pdf", ["one"])
    b = tmp_path / "b.pdf"
    b.write_bytes(a.read_bytes())
    c = make_pdf("c.pdf", ["two"])
    kept = intake.dedupe([a, b, c])
    assert [p for p, _ in kept] == [a, c]
    assert kept[0][1] == intake.sha256(a)


def test_packet_text_marks_every_page(make_pdf: Callable[..., Path]) -> None:
    text = intake.packet_text(make_pdf("p.pdf", ["Voltage | 460", "", "Frame | 213T"]))
    assert text.splitlines()[0] == "=== PAGE 1 ==="
    assert "=== PAGE 2 ===" in text and "=== PAGE 3 ===" in text
    assert "460" in text and "213T" in text


def test_page_texts_split_the_packet() -> None:
    packet = "=== PAGE 1 ===\nVoltage | 460\n=== PAGE 2 ===\n=== PAGE 3 ===\nFrame | 213T\nTEFC"
    assert intake.page_texts(packet) == ["Voltage | 460", "", "Frame | 213T\nTEFC"]


def test_page_pdf_b64_returns_one_page(make_pdf: Callable[..., Path]) -> None:
    pdf = make_pdf("p.pdf", ["first", "second page", "third"])
    b64, n = intake.page_pdf_b64(pdf, 2)
    assert n == 3 and b64 is not None
    one = PdfReader(io.BytesIO(base64.b64decode(b64)))
    assert len(one.pages) == 1 and "second page" in one.pages[0].extract_text()


def test_page_pdf_b64_out_of_range(make_pdf: Callable[..., Path]) -> None:
    pdf = make_pdf("p.pdf", ["only"])
    assert intake.page_pdf_b64(pdf, 0) == (None, 1)
    assert intake.page_pdf_b64(pdf, 2) == (None, 1)


def test_manifest_motor_type(tmp_path: Path) -> None:
    ac = tmp_path / "ac.txt"
    ac.write_text("1215W\nCEM3207T-G\n", encoding="utf-8")
    dc = tmp_path / "dc.txt"
    dc.write_text("AP7401|.13HP, 1725RPM, DC, 2424P, TENV\nCD1803R|DC1811ATCZ, 3HP\n", encoding="utf-8")
    m = intake.load_manifests(ac, dc)
    assert (m.n_ac, m.n_dc) == (2, 2)
    assert intake.manifest_motor_type("CEM3207T-G", m) == "AC"
    assert intake.manifest_motor_type(" cem3207t-g ", m) == "AC"  # normalised like 03-APP-FLOW §4
    assert intake.manifest_motor_type("AP7401", m) == "unknown"  # DC-or-unclear list -> unknown (Q2)
    assert intake.manifest_motor_type("NOT-LISTED", m) is None


def test_packet_text_falls_back_to_plain_extraction(
    make_pdf: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Phase 0 behaviour: if layout extraction raises, use plain extraction for that page."""
    real = PageObject.extract_text

    def flaky(self: PageObject, *args: object, **kwargs: object) -> str:
        if kwargs.get("extraction_mode") == "layout":
            raise ValueError("layout mode failed")
        return real(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(PageObject, "extract_text", flaky)
    text = intake.packet_text(make_pdf("p.pdf", ["Speed | 1775 RPM"]))
    assert text.splitlines()[0] == "=== PAGE 1 ===" and "1775" in text


def test_plain_text_joins_default_extraction(make_pdf: Callable[..., Path]) -> None:
    pdf = make_pdf("p.pdf", ["Eff 88", "", "Frame 213T"])
    expected = " ".join((pg.extract_text() or "") for pg in PdfReader(str(pdf)).pages)
    assert intake.plain_text(pdf) == expected
    assert "88" in expected and "213T" in expected


# --- agent-v4.1: hollow sheets (Bhargavi, Nov 28-29) --------------------------------------------------------
TABLE = "\n".join(f"Label {i:02d} | value {i:02d} with some words to fill the row" for i in range(14))


def test_positioned_rows_rebuild_label_value_rows(make_pdf: Callable[..., Path]) -> None:
    pdf = make_pdf("t.pdf", ["CUSTOMER INFORMATION PACKET X\nEnclosure TEFC\nFrame 213T"])
    rows = intake.positioned_rows(pdf, 0).splitlines()
    assert rows[0].startswith("CUSTOMER INFORMATION PACKET X") and "Enclosure TEFC" in rows
    assert intake.positioned_rows(pdf, 5) == ""  # no such page: keeps the layout text


def test_a_sheet_with_a_real_layout_page_is_phase0_text(
    make_pdf: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a hollow sheet (every page header-only in layout mode) is rebuilt; others stay Phase 0's."""
    pdf = make_pdf("real.pdf", ["CUSTOMER INFORMATION PACKET X\n" + TABLE, "header only"])
    called: list[int] = []
    monkeypatch.setattr(intake, "positioned_rows", lambda p, i: called.append(i) or "x" * 600)
    packet = intake.packet_text(pdf)
    assert called == [] and "x" * 600 not in packet


def test_a_hollow_sheet_gets_rebuilt_pages(
    make_pdf: Callable[..., Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf = make_pdf("hollow.pdf", ["CUSTOMER INFORMATION PACKET X", "CUSTOMER INFORMATION PACKET X"])
    rebuilt = {0: "short", 1: "Enclosure | TEFC\n" + "y" * 600}
    monkeypatch.setattr(intake, "positioned_rows", lambda p, i: rebuilt[i])
    pages = intake.page_texts(intake.packet_text(pdf))
    assert pages[0] == "CUSTOMER INFORMATION PACKET X"  # rebuilt text too short: layout text kept
    assert pages[1].startswith("Enclosure | TEFC")
