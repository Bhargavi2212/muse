"""Page renders and highlight boxes (Phase 3 U4): cached PNGs, boxes only where the text is, 404s."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader, PdfWriter

from backlog import config, pages
from backlog.api.app import create_app
from backlog.store import Store
from tests.conftest import write_text_pdf
from tests.integration.test_api_read import RUN, _sheet


@pytest.fixture
def sheet(settings: config.Settings, tmp_path: Path) -> tuple[TestClient, int, Path]:
    pdf = write_text_pdf(tmp_path / "S1.pdf", ["Enclosure XPFC\nService factor 1.15\nPoles 15", "Frame 213T"])
    store = Store.open(settings.store_path)
    store.create_run(RUN, corpus="baldor", prompt_version="agent-v4.1", effort="minimal", commit="abc1234")
    sid = _sheet(store, "S1")
    store.conn.execute("UPDATE sheets SET path = ?, pages = 2 WHERE id = ?", (str(pdf), sid))
    store.conn.commit()
    return TestClient(create_app(settings), base_url="http://127.0.0.1"), sid, pdf


def test_boxes_only_where_the_text_is(sheet: tuple[TestClient, int, Path]) -> None:
    client, sid, _ = sheet
    xpfc = client.get(f"/sheets/{sid}/pages/1/boxes?text=xpfc").json()  # case-insensitive
    assert len(xpfc) == 1
    box = xpfc[0]
    assert 0 <= box["x0"] < box["x1"] <= 1 and 0 <= box["y0"] < box["y1"] <= 1
    assert box["y0"] < 0.2  # first line of the page: top-left origin, like the PNG
    assert client.get(f"/sheets/{sid}/pages/2/boxes?text=XPFC").json() == []  # not on page 2
    assert client.get(f"/sheets/{sid}/pages/1/boxes?text=TEFC").json() == []  # never a guessed box
    assert len(client.get(f"/sheets/{sid}/pages/1/boxes?text=Service%20%20factor").json()) == 1  # spaces


def test_numbers_match_whole_numbers_only(sheet: tuple[TestClient, int, Path]) -> None:
    client, sid, _ = sheet
    assert len(client.get(f"/sheets/{sid}/pages/1/boxes?text=15").json()) == 1  # "Poles 15", not "1.15"
    assert len(client.get(f"/sheets/{sid}/pages/1/boxes?text=1.15").json()) == 1
    assert client.get(f"/sheets/{sid}/pages/1/boxes?text=1.1").json() == []


def test_render_is_cached(
    sheet: tuple[TestClient, int, Path], settings: config.Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, sid, _ = sheet
    calls: list[int] = []
    real = pages.render
    monkeypatch.setattr(
        pages, "render", lambda pdf, n, width=pages.RENDER_WIDTH: calls.append(n) or real(pdf, n)
    )
    first = client.get(f"/sheets/{sid}/pages/1.png")
    assert first.status_code == 200 and first.headers["content-type"] == "image/png"
    assert first.content.startswith(b"\x89PNG")
    again = client.get(f"/sheets/{sid}/pages/1.png")
    assert again.content == first.content and calls == [1]  # rendered once
    assert list((settings.data_dir / "pages").glob("*/1.png"))  # 05 §2 cache path


def test_missing_pages_sheets_and_files_are_404(sheet: tuple[TestClient, int, Path]) -> None:
    client, sid, pdf = sheet
    assert client.get(f"/sheets/{sid}/pages/3.png").status_code == 404
    assert client.get(f"/sheets/{sid}/pages/0/boxes?text=x").status_code == 404
    assert client.get("/sheets/999/pages/1.png").status_code == 404
    assert client.get(f"/sheets/{sid}/pdf").content.startswith(b"%PDF")
    pdf.unlink()
    assert client.get(f"/sheets/{sid}/pdf").status_code == 404
    assert client.get(f"/sheets/{sid}/pages/1.png").status_code == 404


def test_letters_and_short_values_match_whole_tokens_only(tmp_path: Path) -> None:
    """Review U4: insulation "F" isn't every f on the page; "5" isn't the 5 in a part number; units stay."""
    pdf = write_text_pdf(tmp_path / "t.pdf", ["Field winding F\nPART ECI2A10P5\nRated 5HP 60HZ\nXPFCX XPFC"])
    assert len(pages.boxes(pdf, 1, "F")) == 1
    assert len(pages.boxes(pdf, 1, "5")) == 1  # "5HP" yes, "P5" no
    assert len(pages.boxes(pdf, 1, "60")) == 1  # "60HZ": a unit after a number is fine
    assert len(pages.boxes(pdf, 1, "XPFC")) == 1  # not inside "XPFCX"
    assert pages.boxes(pdf, 1, "5 0") == []  # no-space retry never makes a different number ("50")


def _raw_pdf(path: Path, content: str, crop: str = "") -> Path:
    """A one-page PDF with this content stream (and an optional /CropBox)."""
    stream = content.encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] {crop} /Resources << /Font << /F1 5 0 R >> >>"
        " /Contents 4 0 R >>".encode(),
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    path.write_bytes(out)
    return path


def test_invisible_white_and_off_page_text_gets_no_box(tmp_path: Path) -> None:
    pdf = _raw_pdf(
        tmp_path / "h.pdf",
        "BT /F1 11 Tf 72 700 Td (SEEN TEFC) Tj ET "
        "BT 3 Tr /F1 11 Tf 72 600 Td (GHOST TEFC) Tj ET "  # render mode 3: invisible
        "BT 1 1 1 rg /F1 11 Tf 72 500 Td (WHITE TEFC) Tj ET "  # white on white
        "BT 0 0 0 rg /F1 11 Tf -300 400 Td (OFFPAGE TEFC) Tj ET",
    )
    found = pages.boxes(pdf, 1, "TEFC")
    assert len(found) == 1 and found[0].y0 < 0.15  # only the visible one, near the top


def test_boxes_are_relative_to_the_crop_box(tmp_path: Path) -> None:
    """Review U4: pdfium rects are in page space; the render shows the crop box."""
    pdf = _raw_pdf(
        tmp_path / "c.pdf", "BT /F1 11 Tf 100 740 Td (XPFC) Tj ET", crop="/CropBox [50 50 612 792]"
    )
    [box] = pages.boxes(pdf, 1, "XPFC")
    assert 0.05 < box.x0 < 0.15 and 0 < box.y0 < 0.1  # (100-50)/562 across, near the top


def test_unreadable_pdfs_and_pages_are_404(sheet: tuple[TestClient, int, Path]) -> None:
    client, sid, pdf = sheet
    pdf.write_bytes(b"%PDF-1.4 this is not a pdf")
    assert client.get(f"/sheets/{sid}/pages/1.png").status_code == 404
    assert client.get(f"/sheets/{sid}/pages/1/boxes?text=XPFC").status_code == 404


def test_pdfium_calls_from_many_threads_all_succeed(tmp_path: Path) -> None:
    """Review U4: pdfium isn't thread-safe; every call holds pages.PDFIUM_LOCK."""
    from concurrent.futures import ThreadPoolExecutor

    pdfs = [write_text_pdf(tmp_path / f"p{i}.pdf", [f"Enclosure XPFC {i}"]) for i in range(24)]

    def job(pdf: Path) -> int:
        pages.render(pdf, 1, 300)
        return len(pages.boxes(pdf, 1, "XPFC"))

    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(job, pdfs * 3)) == [1] * 72


def test_a_rotated_page_gets_no_boxes(tmp_path: Path) -> None:
    src = write_text_pdf(tmp_path / "r.pdf", ["Enclosure XPFC"])
    writer = PdfWriter()
    writer.add_page(PdfReader(src).pages[0])
    writer.pages[0].rotate(90)
    rotated = tmp_path / "rotated.pdf"
    with rotated.open("wb") as fh:
        writer.write(fh)
    assert pages.boxes(src, 1, "XPFC") and pages.boxes(rotated, 1, "XPFC") == []
