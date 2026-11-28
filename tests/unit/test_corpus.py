"""Corpora, folder runs, motor-word test, duplicates, trial selection (Phase 2 U3; temp folders only)."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from backlog import corpus
from backlog.intake import Manifests
from backlog.models import SheetRef

MANIFESTS = Manifests(ac=frozenset({"AAA1", "BBB2", "CCC3"}), dc_or_unclear=frozenset({"DDD4"}))
MOTOR = "CUSTOMER INFORMATION PACKET X\nRated HP | 5\nSpeed | 1775 RPM"


def test_baldor_corpus_lists_missing_pdfs_without_failing(
    make_pdf: Callable[..., Path], tmp_path: Path
) -> None:
    for code in ("AAA1", "BBB2", "DDD4", "ZZZ9"):  # ZZZ9 is in no manifest: not in the corpus
        make_pdf(f"{code}.pdf", [MOTOR])
    c = corpus.baldor_corpus(tmp_path, MANIFESTS)
    assert [r.catalog for r in c.refs] == ["AAA1", "BBB2", "DDD4"]
    assert c.missing == ["CCC3"]
    assert [r.motor_type_fallback for r in c.refs] == ["AC", "AC", "unknown"]


def test_dev_corpus_needs_the_key_file(make_pdf: Callable[..., Path], tmp_path: Path) -> None:
    make_pdf("AAA1.pdf", [MOTOR])
    make_pdf("NOKEY.pdf", [MOTOR])
    (tmp_path / "AAA1.json").write_text("{}", encoding="utf-8")
    assert [r.catalog for r in corpus.dev_corpus(tmp_path, MANIFESTS).refs] == ["AAA1"]


def test_folder_corpus_finds_pdfs_in_subfolders(make_pdf: Callable[..., Path], tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    make_pdf("b.pdf", [MOTOR])
    make_pdf("sub/a.pdf", [MOTOR])
    refs = corpus.folder_corpus(tmp_path, MANIFESTS).refs
    assert sorted(r.pdf.name for r in refs) == ["a.pdf", "b.pdf"]
    assert all(r.motor_type_fallback is None for r in refs)  # in neither manifest


@pytest.mark.parametrize(
    ("pages", "motor"),
    [
        ([MOTOR], True),
        (["Encoder manual\nResolution | 1024 PPR", "Wiring"], False),  # no HP/kW and no RPM → unsupported
        (["Grinder\nSpeed 3450 RPM"], True),  # RPM alone is enough
        (["Brake\n7.5 kW"], True),  # kW alone is enough
        (["", ""], True),  # no text layer: never rejected (plan Q15, 03 §7)
        (["intro", "contents", "notes", "Rated HP | 5"], False),  # only the first 3 pages count
        (["SHPX bracket", "TRPM part"], False),  # units glued to other letters don't count
        (["10HP 1800RPM, 3PH"], True),  # ...but glued to digits they do (review U3)
        (["Rating 3.7kW"], True),
    ],
)
def test_motor_word_test(make_pdf: Callable[..., Path], pages: list[str], motor: bool) -> None:
    assert corpus.is_motor_datasheet(make_pdf("x.pdf", pages)) is motor


def test_unreadable_pdf_is_not_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"%PDF-1.4 not really a pdf")
    assert corpus.is_motor_datasheet(bad) is True  # it runs and becomes an error sheet


def test_catalog_case_and_extension_case(make_pdf: Callable[..., Path], tmp_path: Path) -> None:
    make_pdf("aaa1.pdf", [MOTOR])
    make_pdf("BBB2.PDF", [MOTOR])
    c = corpus.baldor_corpus(tmp_path, MANIFESTS)
    assert [r.catalog for r in c.refs] == ["aaa1", "BBB2"] and c.missing == ["CCC3", "DDD4"]
    assert c.refs[0].motor_type_fallback == "AC"


def test_two_files_one_catalog_is_refused(make_pdf: Callable[..., Path], tmp_path: Path) -> None:
    from backlog.errors import ConfigError

    make_pdf("AAA1.pdf", [MOTOR])
    make_pdf("A AA1.pdf", [MOTOR])  # normalises to AAA1 too (spaces removed, 03 §4)
    with pytest.raises(ConfigError, match="same catalog"):
        corpus.baldor_corpus(tmp_path, MANIFESTS)


def test_split_duplicates_keeps_the_first_copy(make_pdf: Callable[..., Path]) -> None:
    a = make_pdf("a.pdf", [MOTOR])
    b = make_pdf("b.pdf", ["other " + MOTOR])
    copy = make_pdf("a_copy.pdf", [MOTOR])
    refs = [SheetRef(p.stem, p, None) for p in (a, b, copy)]
    kept, dupes = corpus.split_duplicates(refs)
    assert [r.catalog for r, _ in kept] == ["a", "b"] and len(kept[0][1]) == 64
    assert [r.catalog for r in dupes] == ["a_copy"]


def _refs(n_ac: int, n_dc: int) -> list[SheetRef]:
    ac = [SheetRef(f"A{i:03d}", Path(f"A{i:03d}.pdf"), "AC") for i in range(n_ac)]
    dc = [SheetRef(f"D{i:03d}", Path(f"D{i:03d}.pdf"), "unknown") for i in range(n_dc)]
    return ac + dc


def test_trial_is_deterministic_and_has_the_dc_count() -> None:
    refs = _refs(300, 40)
    one = corpus.select_trial(refs, 100, 20261128, 12, set())
    assert one == corpus.select_trial(
        list(reversed(refs)), 100, 20261128, 12, set()
    )  # input order irrelevant
    assert len(one) == 100 and sum(r.on_dc_list for r in one) == 12
    assert [r.catalog for r in one] == sorted(r.catalog for r in one)
    assert one != corpus.select_trial(refs, 100, 1, 12, set())  # the seed matters


def test_trial_respects_exclusions() -> None:
    refs = _refs(150, 20)
    excluded = {r.catalog for r in refs[:100]} | {"D000", "d001"}  # case-insensitive (03 §4)
    trial = corpus.select_trial(refs, 60, 7, 12, excluded)
    assert not {r.catalog for r in trial} & {c.upper() for c in excluded}


@pytest.mark.parametrize(("n", "dc"), [(100, 41), (400, 12), (10, 11), (10, -1)])
def test_trial_too_big_or_bad_dc_count_is_refused(n: int, dc: int) -> None:
    with pytest.raises(ValueError):
        corpus.select_trial(_refs(300, 40), n, 1, dc, set())


def test_load_codes(tmp_path: Path) -> None:
    path = tmp_path / "codes.json"
    path.write_text(json.dumps(["AAA1", "BBB2"]), encoding="utf-8")
    assert corpus.load_codes(path) == {"AAA1", "BBB2"}
    path.write_text(json.dumps({"AAA1": 1}), encoding="utf-8")
    with pytest.raises(ValueError):
        corpus.load_codes(path)
