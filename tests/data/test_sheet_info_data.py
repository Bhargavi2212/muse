"""Sheet info on real PDFs (marked `data`, local only): the text-path mirror agrees with frozen intake."""

import json
import random

import pytest

from backlog import config, intake, sheet_info

SETTINGS = config.load_settings()
CC = SETTINGS.phase0_dir / "cc"
pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(not SETTINGS.corpus_dir.is_dir(), reason="CORPUS_DIR not found"),
]


@pytest.mark.parametrize(("catalog", "source"), [("CEUHM3546T", "rebuilt"), ("1251", "rebuilt")])
def test_known_hollow_sheets_are_rebuilt(catalog: str, source: str) -> None:
    pdf = SETTINGS.corpus_dir / f"{catalog}.pdf"
    assert sheet_info.text_source(pdf, intake.packet_text(pdf)) == source


def test_dev_sheets_keep_phase0_layout_text() -> None:
    pdfs = sorted(SETTINGS.dev_dir.glob("*.pdf"))
    assert len(pdfs) == 26
    assert {sheet_info.text_source(p, intake.packet_text(p)) for p in pdfs} == {"layout"}


def test_layout_mirror_matches_intake_on_corpus_sheets() -> None:
    """Where intake kept layout text, its packet pages are exactly the mirror's pages (seeded sample)."""
    pdfs = sorted(SETTINGS.corpus_dir.glob("*.pdf"))
    for pdf in random.Random(20261129).sample(pdfs, 40):
        packet = intake.packet_text(pdf)
        if sheet_info.text_source(pdf, packet) == "layout":
            assert intake.page_texts(packet) == sheet_info._layout_pages(pdf), pdf.name


def test_ccpx18346t_header_and_url() -> None:
    pdf = SETTINGS.corpus_dir / "CCPX18346T.pdf"
    kinds = json.loads((CC / "catalog_kinds.json").read_text(encoding="utf-8"))
    desc = sheet_info.description(intake.packet_text(pdf), "CCPX18346T", kinds)
    assert desc == "3HP, 1755//1465RPM, 3PH, 60HZ, 182TC, XPFC, F1"
    lines = (ln for f in (CC / "index").glob("*__products.jsonl") for ln in f.read_text("utf-8").splitlines())
    assert (
        sheet_info.source_urls(lines)["CCPX18346T"]
        == "https://www.baldor.com/api/products/CCPX18346T/infopacket"
    )
