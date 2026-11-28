"""The three agent tools (TRD §2.2) and their chip notes (TRD §3); Phase 1 spec U5."""

import ast
import base64
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from backlog import tools
from backlog.physics import physics_check

REPO = Path(__file__).resolve().parents[2]
PHASE0_AGENT = (REPO / "research" / "phase0" / "agent_phase0.py").read_text(encoding="utf-8")


def _tool(name: str) -> dict[str, object]:
    return next(t for t in tools.TOOLS if t["name"] == name)


def test_three_tools_with_valid_parameter_schemas() -> None:
    assert [t["name"] for t in tools.TOOLS] == ["run_physics_check", "search_document", "get_page_image"]
    for t in tools.TOOLS:
        assert t["type"] == "function"
        jsonschema.Draft202012Validator.check_schema(t["parameters"])


def test_physics_tool_takes_15_fields_plus_motor_type_all_required_strings() -> None:
    params = _tool("run_physics_check")["parameters"]
    assert isinstance(params, dict)
    assert params["additionalProperties"] is False
    assert params["required"] == [*tools.FIELDS, "motor_type"]
    assert len(tools.FIELDS) == 15
    assert all(p == {"type": "string"} for p in params["properties"].values())


def _phase0_tools() -> list[dict[str, Any]]:
    """Phase 0's TOOLS evaluated from the research copy (FIELDS = run_phase0 KEY_MAP values)."""
    run_src = (REPO / "research" / "phase0" / "run_phase0.py").read_text(encoding="utf-8")
    key_map = next(
        n.value
        for n in ast.parse(run_src).body
        if isinstance(n, ast.Assign) and any(isinstance(x, ast.Name) and x.id == "KEY_MAP" for x in n.targets)
    )
    fields = list(ast.literal_eval(key_map).values())
    tools_node = next(
        n
        for n in ast.parse(PHASE0_AGENT).body
        if isinstance(n, ast.Assign) and any(isinstance(x, ast.Name) and x.id == "TOOLS" for x in n.targets)
    )
    namespace: dict[str, Any] = {"FIELDS": fields}
    exec(compile(ast.Module(body=[tools_node], type_ignores=[]), "agent_phase0.py", "exec"), namespace)
    return list(namespace["TOOLS"])


def test_definitions_equal_phase0_except_motor_type() -> None:
    """TRD §2.2: search/page identical; physics = Phase 0 + motor_type (property, required, one sentence)."""
    old = {t["name"]: t for t in _phase0_tools()}
    new = {t["name"]: t for t in tools.TOOLS}
    assert new["search_document"] == old["search_document"]
    assert new["get_page_image"] == old["get_page_image"]
    phys_old, phys_new = old["run_physics_check"], new["run_physics_check"]
    assert phys_new["description"] == phys_old["description"] + " " + tools.MOTOR_TYPE_SENTENCE
    assert phys_old["parameters"]["required"] == tools.FIELDS
    assert phys_new["parameters"] == {
        **phys_old["parameters"],
        "required": [*phys_old["parameters"]["required"], "motor_type"],
        "properties": {**phys_old["parameters"]["properties"], "motor_type": {"type": "string"}},
    }


PACKET = "\n".join(
    ["=== PAGE 1 ===", "Speed | 1775 RPM", "=== PAGE 2 ==="]
    + [f"FLA line {n}" for n in range(20)]
    + ["=== PAGE 3 ===", "Frame | 213T"]
)


def test_search_returns_at_most_15_lines_with_page_prefix() -> None:
    out, note, image = tools.run_tool(
        "search_document", {"query": "fla"}, packet=PACKET, pdf=Path("x.pdf"), motor_type_fallback=None
    )
    lines = out.split("\n")
    assert lines[:15] == [f"p2: FLA line {n}" for n in range(15)]
    assert lines[15] == "... 5 more"
    assert note == "search 'fla' → 20 lines" and image is None


def test_search_with_no_hits() -> None:
    out, note, _ = tools.run_tool(
        "search_document", {"query": "zzz"}, packet=PACKET, pdf=Path("x.pdf"), motor_type_fallback=None
    )
    assert out == "no lines contain that text"
    assert note == "search 'zzz' → 0 lines"


def test_get_page_image(make_pdf: Callable[..., Path]) -> None:
    pdf = make_pdf("p.pdf", ["one", "two"])
    out, note, image = tools.run_tool(
        "get_page_image", {"page": 2}, packet="", pdf=pdf, motor_type_fallback=None
    )
    assert out == "Page 2 of 2 is attached in the next message."
    assert note == "page 2"
    assert image is not None and image[0] == 2 and base64.b64decode(image[1]).startswith(b"%PDF")


def test_get_page_image_out_of_range(make_pdf: Callable[..., Path]) -> None:
    pdf = make_pdf("p.pdf", ["one"])
    out, note, image = tools.run_tool(
        "get_page_image", {"page": 5}, packet="", pdf=pdf, motor_type_fallback=None
    )
    assert out == "No such page. The packet has 1 pages."
    assert note == "page 5" and image is None


DRAFT = {
    "catalog_number": "AEM3783-4",
    "rated_power_hp": "3",
    "voltage_v": "460",
    "frequency_hz": "60",
    "full_load_current_a": "4.0",
    "rated_speed_rpm": "1800",
    "number_of_poles": "4",
    "frame": "213",
    "enclosure": "TEFC",
    "efficiency_full_load_pct": "89.5",
    "insulation_class": "F",
    "service_factor": "1.15",
    "power_factor_pct": "81",
    "phase": "3",
    "nema_design_code": "B",
}


def _check(motor_type: str, fallback: str | None) -> tuple[str, str]:
    out, note, _ = tools.run_tool(
        "run_physics_check",
        {**DRAFT, "motor_type": motor_type},
        packet="",
        pdf=Path("x.pdf"),
        motor_type_fallback=fallback,
    )  # type: ignore[arg-type]
    return out, note


def test_physics_tool_runs_the_check_and_writes_the_chip_note() -> None:
    out, note = _check("AC", None)
    assert json.loads(out) == physics_check(DRAFT, "AC")
    assert note == "check: 1 not passed [rated_speed_vs_synchronous:REVIEW]"
    ok = dict(DRAFT, rated_speed_rpm="1760", full_load_current_a="3.97")
    _, all_pass = tools.run_tool(
        "run_physics_check",
        {**ok, "motor_type": "AC"},
        packet="",
        pdf=Path("x.pdf"),
        motor_type_fallback=None,
    )[:2]
    assert all_pass == "check: all pass"


@pytest.mark.parametrize(
    ("given", "fallback", "used"),
    [
        ("AC", None, "AC"),
        ("DC", "AC", "DC"),
        ("", "AC", "AC"),
        ("", "unknown", "unknown"),
        ("", None, "unknown"),
        ("ac", None, "AC"),
        ("three-phase", None, "unknown"),
    ],
)
def test_motor_type_resolution(given: str, fallback: str | None, used: str) -> None:
    """Ember's motor_type wins; "" falls back to the manifest (TRD §2.3); no manifest entry → unknown (Q2)."""
    assert tools.resolve_motor_type(given, fallback) == used  # type: ignore[arg-type]


def test_unknown_tool() -> None:
    assert tools.run_tool("delete_everything", {}, packet="", pdf=Path("x.pdf"), motor_type_fallback=None)[
        :2
    ] == ("unknown tool", "unknown tool")


def test_non_integer_page_is_answered_not_raised(make_pdf: Callable[..., Path]) -> None:
    pdf = make_pdf("p.pdf", ["one"])
    out, note, image = tools.run_tool(
        "get_page_image", {"page": "four"}, packet="", pdf=pdf, motor_type_fallback=None
    )
    assert out == "No such page. The packet has 1 pages."
    assert note == "page four" and image is None
