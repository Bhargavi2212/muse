"""Highlights on the demo sheets (marked `data`, local only; Phase 3 spec §4 check 2)."""

from pathlib import Path

import pytest

from backlog import config, pages

SETTINGS = config.load_settings()
pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(not SETTINGS.corpus_dir.is_dir(), reason="CORPUS_DIR not found"),
]


def test_ccpx18346t_page_a_and_page_b_are_boxed() -> None:
    pdf = SETTINGS.corpus_dir / "CCPX18346T.pdf"
    assert pages.boxes(pdf, 2, "XPFC")  # Page A: spec page
    assert pages.boxes(pdf, 6, "TEFC")  # Page B: performance header


def test_ecs100t2h5ef4_page_4_renders() -> None:
    png = pages.render(SETTINGS.corpus_dir / "ECS100T2H5EF4.pdf", 4)
    assert png.startswith(b"\x89PNG") and len(png) > 10_000


def test_ccpx18346t_p2_has_exactly_the_two_xpfc_boxes() -> None:
    found = pages.boxes(SETTINGS.corpus_dir / "CCPX18346T.pdf", 2, "XPFC")
    assert len(found) == 2 and all(0.55 < b.x0 < 0.72 and b.y0 < 0.2 for b in found)  # header + spec table


INDEX_MISMATCH = [("SUM77506-4", 9, "1170"), ("IDVSM4314T", 6, "60"), ("ZDVSM4410T-4", 7, "125"),
                  ("ZDPM18030C-BV", 6, "60")]  # fmt: skip


@pytest.mark.parametrize(("catalog", "n", "text"), INDEX_MISMATCH)
def test_pages_where_pdfium_indexes_differ_from_its_text_do_not_crash(
    catalog: str, n: int, text: str
) -> None:
    """Review U4: search indexes are pdfium char indexes; get_text_range() can be shorter (IndexError)."""
    for rect in pages.boxes(SETTINGS.corpus_dir / f"{catalog}.pdf", n, text):
        assert 0 <= rect.x0 <= rect.x1 <= 1.01 and 0 <= rect.y0 <= rect.y1 <= 1.01


def test_zero_is_not_found_inside_60hp_or_1800rpm() -> None:
    assert pages.boxes(SETTINGS.corpus_dir / "IDVSM4314T.pdf", 6, "0") == []


def test_real_pdfs_from_many_threads() -> None:
    from concurrent.futures import ThreadPoolExecutor

    pdfs = sorted(SETTINGS.corpus_dir.glob("*.pdf"))[:120]

    def job(pdf: Path) -> object:
        pages.render(pdf, 1, 400)
        return pages.boxes(pdf, 1, "HP")

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(job, pdfs))  # any pdfium failure raises here
