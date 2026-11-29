"""eval-dev report sections (Phase 1 spec U10; 06 §1.1 expected flags; §5 done-when)."""

from typing import Any

from backlog.evals import report
from backlog.tools import FIELDS


def _final(flags: list[dict[str, Any]], values: dict[str, str] | None = None) -> dict[str, Any]:
    fields = {f: {"value": "", "page": 0} for f in FIELDS}
    for f, v in (values or {}).items():
        fields[f] = {"value": v, "page": 1}
    return {"motor_type": {"value": "AC", "page": 1}, "fields": fields, "flags": flags}


def _flag(field: str, type_: str, cause: str, chosen: str = "a", other: str = "b") -> dict[str, Any]:
    return {
        "type": type_,
        "cause": cause,
        "field": field,
        "detail": f"{field} detail",
        "chosen_value": chosen,
        "chosen_page": 2,
        "other_value": other,
        "other_page": 6,
    }


def _sheet(
    code: str, final: dict[str, Any] | None, *, checked: bool = True, cost: float = 0.0008
) -> report.SheetRecord:
    calls = [
        {
            "turn": 0,
            "tool": "run_physics_check",
            "args": {},
            "result": "[]",
            "note": "check: all pass",
            "ms": 1,
        }
    ]
    return report.SheetRecord(
        code=code,
        status="done" if final else "error",
        final=final,
        error=None if final else "no final answer",
        tool_calls=calls if checked else [],
        cost_usd=cost,
        seconds=4.0,
        turns=2,
        usage={"input_tokens": 9000, "cached_tokens": 6000, "output_tokens": 400, "reasoning_tokens": 300},
        scores=[("catalog_number", "ok", "ok"), ("enclosure", "wrong", "ok")],
        page_checks=[True, True, False],
    )


def test_all_sections_with_found_missing_and_extra() -> None:
    sheets = [
        _sheet(
            "CCPX18346T",
            _final([_flag("enclosure", "contradiction", "perf_header_enclosure", "XPFC", "TEFC")]),
        ),
        _sheet(
            "EJMM4107T-G", _final([_flag("insulation_class", "contradiction", "other", "F", "H")])
        ),  # wrong cause
        _sheet(
            "AEM3783-4",
            _final(
                [
                    _flag("frame", "check_fail", "other"),
                    _flag("rated_speed_rpm", "expected_variation", "other"),
                ]
            ),
        ),
        _sheet(
            "ECS100T2H5EF4",
            _final(
                [
                    _flag("efficiency_full_load_pct", "image_read", "other"),
                    _flag("rated_speed_rpm", "judgement", "sync_speed"),
                ]
            ),
        ),
        _sheet("BROKEN", None, checked=False),
    ]
    md = report.build(sheets, commit="abc1234", ledger_total=0.19)
    for heading in (
        "## 1. Summary",
        "## 2. Per field",
        "## 3. Expected queued flags",
        "## 4. Info flags",
        "## 5. Cost",
        "## 6. Phase 1 done-when checks",
    ):
        assert heading in md
    assert "| CCPX18346T | enclosure | contradiction / perf_header_enclosure | FOUND |" in md
    assert "| EJMM4107T-G | insulation_class | contradiction / nameplate_vs_spec | MISSING |" in md
    assert "EXTRA" in md and "| AEM3783-4 | frame | check_fail | other |" in md
    assert "| EJMM4107T-G | insulation_class | contradiction | other |" in md  # wrong cause = an extra flag
    assert "| expected_variation | other | 1 |" in md and "| image_read | other | 1 |" in md
    assert "| judgement | sync_speed | 1 |" in md
    assert "agent-v4.1" in md and "abc1234" in md and "$0.1900" in md
    assert "BROKEN" in md  # errors are listed, not hidden


def test_summary_numbers() -> None:
    sheets = [_sheet("A", _final([]), cost=0.001), _sheet("B", _final([]), checked=False, cost=0.002)]
    s = report.summarise(sheets)
    assert s.fields_scored == 4 and s.correct == 2 and s.accuracy == 0.5 and s.mapped_accuracy == 1.0
    assert s.sheets_called_check == 1 and s.valid_finals == 2
    assert s.avg_cost == 0.0015 and s.max_cost == 0.002
    assert s.page_check_rate == 4 / 6
    assert round(s.cached_share, 3) == round(6000 / 9000, 3)


def test_done_when_checks() -> None:
    good = [_sheet(c, _final(report.expected_flags_for(c))) for c in report.EXPECTED_SHEETS]
    checks = dict(report.done_when(report.summarise(good), good))
    assert checks["26/26 sheets call run_physics_check"] is False  # only 7 sheets here
    assert checks["all 9 expected flags FOUND"] is True


def _scored(code: str, enclosure: str, label: str) -> report.SheetRecord:
    import dataclasses

    record = _sheet(code, _final([], values={"frame": "213T", "enclosure": enclosure}))
    return dataclasses.replace(record, scores=[("frame", "ok", "ok"), ("enclosure", label, label)])


def test_compare_sources_lists_every_field_difference() -> None:
    """Bhargavi, Nov 29: corpus-PDF vs dev-PDF run of the same motors, every differing field listed."""
    corpus, dev = [_scored("AAA1", "TEFC", "wrong")], [_scored("AAA1", "XPFC", "ok")]
    md = report.compare_sources(corpus, dev, commit="abc1234", compare="eval-dev-c7ac409", ledger_total=0.5)
    assert "| corpus | `eval-dev-corpus-abc1234` | 1 | 2 | 1 | 0 | 1 | 50.0% |" in md
    assert "| dev | `eval-dev-c7ac409` | 1 | 2 | 2 | 0 | 0 | 100.0% |" in md
    assert "Accuracy difference (corpus - dev): -50.0 points." in md
    assert "## Every field that differs (1)" in md
    assert "| AAA1 | enclosure | XPFC | ok | TEFC | wrong |" in md
