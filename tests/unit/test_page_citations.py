"""page-citations (Phase 4 U8, fixed Dec 1): what counts as visibly printed on the cited page, and the hidden
text-layer count behind the limit line. The PDFs aren't in the repo: the page search is stubbed."""

from collections import Counter
from pathlib import Path

import pytest

from backlog.evals import page_citations as pc
from backlog.models import Rect

PDF = Path("x.pdf")


def _rect(y0: float, y1: float, x0: float = 0.4, x1: float = 0.5) -> Rect:
    return Rect(x0=x0, y0=y0, x1=x1, y1=y1)


def test_parts_split_combined_ratings_and_keep_codes_whole() -> None:
    assert pc._parts("4 / 8") == [["4"], ["8"]]
    assert pc._parts("1755//1465") == [["1755"], ["1465"]]
    assert pc._parts("AEM3783-4") == [["AEM3783-4"]]  # a catalog number, not 3783 and 4
    assert pc._parts("1770 rpm") == [["1770"]]
    assert pc._parts("TEFC") == [["TEFC"]]
    assert pc._parts("97.3%") == [["97.3"]]
    assert pc._parts("") == []


def test_one_character_tokens_dont_count_in_the_header_or_footer() -> None:
    assert pc._on_page(_rect(0.02, 0.04), "1755")  # the header strip prints the rating: it is visible
    assert not pc._on_page(_rect(0.02, 0.04), "4")  # a page number or catalog digit up there
    assert not pc._on_page(_rect(0.96, 0.98), "4")
    assert pc._on_page(_rect(0.5, 0.52), "4")
    assert not pc._on_page(_rect(-0.5, -0.4), "1755")  # outside the crop box


@pytest.fixture
def printed(monkeypatch: pytest.MonkeyPatch) -> dict[tuple[int, str], list[Rect]]:
    where: dict[tuple[int, str], list[Rect]] = {}
    monkeypatch.setattr(pc.pages, "boxes", lambda pdf, n, t: where.get((n, t), []))
    monkeypatch.setattr(pc, "_rotated", lambda pdf, n: False)
    return where


def test_classify(printed: dict[tuple[int, str], list[Rect]]) -> None:
    printed[(2, "XPFC")] = [_rect(0.3, 0.32)]
    printed[(3, "1.15")] = [_rect(0.3, 0.32)]
    printed[(5, "88")] = [_rect(0.3, 0.32)]
    assert pc.classify(PDF, "XPFC", 2, 8) == "visible on cited page"
    assert pc.classify(PDF, "1.15", 2, 8) == "on the next page"
    assert pc.classify(PDF, "88 / 85.2", 5, 8) == "visible on cited page"  # one speed printed there
    assert pc.classify(PDF, "93.7", 4, 8, frozenset({4})) == "read from a page image"
    assert pc.classify(PDF, "93.7", 4, 8) == "not visible anywhere"
    assert pc.classify(PDF, "", 4, 8) is None
    assert pc.classify(PDF, "XPFC", 0, 8) == "no page cited"


def test_off_page_values_count_hidden_text_on_the_cited_page(
    printed: dict[tuple[int, str], list[Rect]], monkeypatch: pytest.MonkeyPatch
) -> None:
    printed[(3, "1.15")] = [_rect(0.3, 0.32)]
    monkeypatch.setattr(pc, "_outside_crop", lambda pdf, n, t: (n, t) == (2, "1.15"))
    tally: Counter[str] = Counter()
    pc._count(tally, PDF, "1.15", 2, pc.classify(PDF, "1.15", 2, 8))
    pc._count(tally, PDF, "XPFC", 2, "visible on cited page")
    pc._count(tally, PDF, "4", 2, "visible on cited page")
    assert tally == Counter({"on the next page": 1, pc.HIDDEN: 1, "visible on cited page": 2, pc.ONE_CHAR: 1})
    text = pc.markdown(tally, tally, "eval-dev-x")
    assert "2 of 3 cited values are visible on the cited page (67%)" in text
    assert (
        "Of the 1 cited values printed on the next or previous page, 1 are in the cited page's text" in text
    )
    assert "1 of the visible values are one character" in text
    assert pc.HIDDEN not in text.split("| where")[1]  # the hidden count isn't a row of the table


def test_image_pages_reads_get_page_image_calls() -> None:
    calls = [
        {"tool": "get_page_image", "args": {"page": 4}},
        {"tool": "get_page_image", "args": {"page": "5"}},
        {"tool": "get_page_image", "args": {"page": "x"}},
        {"tool": "run_physics_check", "args": {"page": 9}},
    ]
    assert pc.image_pages(calls) == frozenset({4, 5})
