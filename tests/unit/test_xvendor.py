"""Cross-vendor set (Phase 4 U2): the written layout rule, the keyed draw, the demo card, vendor URLs."""

import json

from backlog import corpus, sheet_info
from backlog.corpus import XvSheet

AD_MOTOR = (
    "XYZ Cut Sheet www.automationdirect.com Technical Specifications Brand Leeson Item Motor Motor Type AC"
)
AD_SERVO = "Cut Sheet automationdirect Brand LS Electric Item Servo motor Series APM"
AD_STARTER = "Cut Sheet automationdirect Brand IronHorse Item Motor starter Series X"
AD_SWITCH = "Cut Sheet automationdirect Brand AutomationDirect Item Limit switch Switch Type"
WEG = "DATA SHEET Single Phase Induction Motor - Squirrel Cage WEG S/A Catalog # : 00118ES1B56C-S Frame"
TECO = "NAMEPLATE INFORMATION HP KW 300 224 60 TYPICAL PERFORMANCE"
IRONHORSE_DS = "60 Hz Premium Efficiency Motor: DATA SHEET Document ID"


def test_layout_rule() -> None:
    assert corpus.classify_xvendor("Marathon_AD_", "116644.00_cutsheet", AD_MOTOR) == XvSheet(
        "116644.00", "ad_template", "Leeson"
    )
    assert corpus.classify_xvendor("Marathon_AD_", "apmc_cutsheet", AD_SERVO).brand == "LS Electric"  # type: ignore[union-attr]
    assert corpus.classify_xvendor("Marathon_AD_", "x_cutsheet", AD_STARTER) is None  # not a motor
    assert corpus.classify_xvendor("Marathon_AD_", "x_cutsheet", AD_SWITCH) is None
    assert corpus.classify_xvendor("WEG_AD_", "00118es1b56cs", WEG) == XvSheet("00118ES1B56C-S", "weg", "WEG")
    assert corpus.classify_xvendor("TECO", "PERF_PG3002", TECO) == XvSheet("PERF_PG3002", "teco", "TECO")
    assert corpus.classify_xvendor("Elsewhere", "x", TECO) is None  # TECO layout only from TECO's folder
    perf_only = (
        "ISSUED CLASS F, 40C AMBIENT, CONTINUOUS DUTY, S.F. 1.15 230/460V 60HZ TYPICAL PERFORMANCE ( 230 V )"
    )
    assert corpus.classify_xvendor("TECO", "SUB_GH0_26", perf_only) == XvSheet("SUB_GH0_26", "teco", "TECO")
    assert (
        corpus.classify_xvendor("TECO", "manual", "OPERATION & MAINTENANCE MANUAL check nameplate data")
        is None
    )
    assert corpus.classify_xvendor("IronHorse", "mtsn", IRONHORSE_DS).layout == "ironhorse_ds"  # type: ignore[union-attr]
    # one motor, two documents: the keys differ
    assert XvSheet("A", "weg", "WEG").key != XvSheet("A", "ad_template", "WEG Electric").key


def _sheets() -> list[XvSheet]:
    out = [XvSheet(f"W{i}", "weg", "WEG") for i in range(27)]
    out += [XvSheet(f"T{i}", "teco", "TECO") for i in range(50)]
    for brand, n in (
        ("IronHorse", 14),
        ("LS Electric", 15),
        ("Leeson", 24),
        ("Marathon", 12),
        ("Toshiba", 3),
    ):
        out += [XvSheet(f"{brand[:2]}{i}", "ad_template", brand) for i in range(n)]
    out += [XvSheet("WE1", "ad_template", "WEG Electric"), XvSheet("WE2", "ad_template", "WEG Electric")]
    out += [XvSheet(f"H{i}", "ironhorse_ds", "IronHorse") for i in range(19)]
    return out


def test_keyed_draw_is_deterministic_and_follows_the_counts() -> None:
    sheets = _sheets()
    keyed = corpus.draw_keyed(sheets)
    assert keyed == corpus.draw_keyed(list(reversed(sheets)))  # order of discovery doesn't matter
    by_layout = {
        layout: sum(1 for k in keyed if k.startswith(layout + ":"))
        for layout in ("weg", "teco", "ad_template")
    }
    assert by_layout == {"weg": 27, "teco": 8, "ad_template": 15}
    assert not any(k.startswith("ironhorse_ds:") for k in keyed)  # run unkeyed
    assert "ad_template:WE1" not in keyed  # WEG Electric cut sheets are not a keyed brand
    assert corpus.draw_keyed(sheets, seed=1) != keyed


def test_demo_card_and_problems() -> None:
    weg = ["weg:B", "weg:A", "weg:C"]
    assert corpus.pick_demo_card(weg) == corpus.pick_demo_card(sorted(weg))
    assert corpus.xvendor_problems(_sheets()) == []
    few_teco = [s for s in _sheets() if s.layout != "teco" or s.code in {"T1", "T2"}]
    assert any(p.startswith("teco: 2 found") for p in corpus.xvendor_problems(few_teco))
    no_toshiba = [s for s in _sheets() if s.brand != "Toshiba"]
    assert "AD brand Toshiba: 0 sheets, 3 needed for keying" in corpus.xvendor_problems(no_toshiba)


def test_vendor_urls_take_the_newest_capture_per_file() -> None:
    rows = [
        {"url": "https://cdn.example.com/specs/A_cutsheet.pdf", "status": "200", "timestamp": "2024"},
        {"url": "https://cdn.example.com/v2/A_cutsheet.pdf", "status": "200", "timestamp": "2025"},
        {"url": "https://cdn.example.com/specs/B.pdf", "status": "404", "timestamp": "2025"},
        {"url": "https://cdn.example.com/specs/page.html", "status": "200", "timestamp": "2025"},
    ]
    urls = sheet_info.extra_urls(json.dumps(r) for r in rows)
    assert urls == {"a_cutsheet.pdf": "https://cdn.example.com/v2/A_cutsheet.pdf"}


def test_teco_draw_skips_packets_the_intake_cannot_read_and_perf_duplicates_drop() -> None:
    sheets = _sheets()
    unreadable = frozenset(f"teco:T{i}" for i in range(9))
    keyed = corpus.draw_keyed(sheets, unreadable=unreadable)
    assert not keyed & unreadable and sum(1 for k in keyed if k.startswith("teco:")) == 8
    # the other groups don't move when the TECO set changes (one generator per group)
    others = {k for k in keyed if not k.startswith("teco:")}
    assert others == {k for k in corpus.draw_keyed(sheets) if not k.startswith("teco:")}
    teco = [XvSheet("SUB_PG3002", "teco", "TECO"), XvSheet("PERF_PG3002", "teco", "TECO"),
            XvSheet("PERF_ONLY", "teco", "TECO")]  # fmt: skip
    assert corpus.teco_perf_duplicates(teco) == {"teco:PERF_PG3002"}


def test_trial_ids_carry_the_corpus_unless_baldor() -> None:
    from pathlib import Path

    from backlog import commands
    from backlog.models import Selection

    sel = Selection(corpus="xvendor", refs=[], missing=[], check_motor=False, trial="")
    assert commands.run_id_for(sel, "abc1234", 20, None) == "trial-xvendor-abc1234-20"
    assert commands.run_id_for(sel, "abc1234", None, None) == "xvendor-abc1234"
    baldor = Selection(corpus="baldor", refs=[], missing=[], check_motor=False, trial="")
    assert commands.run_id_for(baldor, "abc1234", 20, None) == "trial-abc1234-20"
    assert commands.run_id_for(baldor, "abc1234", None, Path("x")) == "folder-abc1234-x"
