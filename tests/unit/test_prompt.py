"""agent-v4 = Phase 0 AGENT_INSTRUCTIONS + exactly the six TRD §2.4 edits (Phase 1 spec U8 prompt diff test).

agent-v3 had edits 1-5; edit 6 (the printed_zero rule) is agent-v4 (Bhargavi, Nov 28; GATES).

Three independent sources must agree: the research copy (Phase 0 text), docs/04-TRD.md §2.4 (the edits as
written by the planning session) and backlog/prompt.py.
"""

import ast
import re
from pathlib import Path
from typing import Any

from backlog import prompt

REPO = Path(__file__).resolve().parents[2]
RESEARCH = REPO / "research" / "phase0"


def _phase0_agent_instructions() -> str:
    namespace: dict[str, Any] = {}
    for file, names in (
        ("run_phase0.py", {"INSTRUCTIONS", "INSTRUCTIONS_V2", "INSTRUCTIONS_V3"}),
        ("agent_phase0.py", {"AGENT_INSTRUCTIONS"}),
    ):
        tree = ast.parse((RESEARCH / file).read_text(encoding="utf-8"))
        nodes = [
            n
            for n in tree.body
            if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets)
        ]
        exec(compile(ast.Module(body=nodes, type_ignores=[]), file, "exec"), namespace)
    return str(namespace["AGENT_INSTRUCTIONS"])


def _trd_edits() -> dict[str, Any]:
    trd = (REPO / "docs" / "04-TRD.md").read_text(encoding="utf-8")
    section = trd[trd.index("### 2.4 Instructions") : trd.index("### 2.5")]
    spans = {
        n: re.findall(r"`([^`]+)`", line)
        for line in section[: section.index("```")].splitlines()  # the numbered edit list, not the code block
        if (m := re.match(r"(\d)\. ", line)) and (n := int(m.group(1))) <= 5
    }
    fence = re.search(r"```\n(.*?)\n```", section, re.S)
    assert fence is not None
    edit6 = re.search(r"^6\. .*$", section, re.M)  # after the step-4 block
    assert edit6 is not None
    six = re.findall(r"`([^`]+)`", edit6.group(0))
    return {
        "1": spans[1][0],
        "2": spans[2][:2],
        "3": spans[3][0],
        "4": spans[4][:2],
        "5": fence.group(1),
        "6": [six[0], six[1]],
    }


def test_constant_is_the_phase0_text() -> None:
    assert _phase0_agent_instructions() == prompt.PHASE0_AGENT_INSTRUCTIONS


def test_edits_are_the_trd_text() -> None:
    trd = _trd_edits()
    assert trd["1"] == prompt.EDIT_1_DELETE
    assert trd["2"] == [prompt.EDIT_2_OLD, prompt.EDIT_2_NEW]
    assert trd["3"] == prompt.EDIT_3_APPEND
    assert trd["4"] == [prompt.EDIT_4_OLD, prompt.EDIT_4_NEW]
    assert trd["5"] == prompt.EDIT_5_STEP4
    assert trd["6"] == [prompt.EDIT_6_ANCHOR, prompt.EDIT_6_APPEND]


def test_build_is_phase0_plus_exactly_the_six_edits() -> None:
    """Rebuild agent-v4 from the research text and the TRD strings only; must equal build_instructions()."""
    trd = _trd_edits()
    text = _phase0_agent_instructions()
    text = text.replace(" " + trd["1"], "")  # edit 1 (Q11: with its space)
    text = text.replace(trd["2"][0], trd["2"][1])  # edit 2
    insulation = "usually printed as 'Insulation Class' or 'INS CL'."
    text = text.replace(insulation, insulation + " " + trd["3"])  # edit 3
    text = text.replace(trd["4"][0], trd["4"][1])  # edit 4
    text = text[: text.index("4. Return the final JSON.")] + trd["5"]  # edit 5: step 4 is the tail
    assert text.count(trd["6"][0]) == 1
    text = text.replace(trd["6"][0], trd["6"][0] + " " + trd["6"][1])  # edit 6 (agent-v4)
    assert prompt.build_instructions() == text


def test_agent_v4_shape() -> None:
    text = prompt.build_instructions()
    assert "source_page" not in text
    assert "  " not in text.replace("\n\n", "\n")  # no double space left by edit 1
    assert text.count("motor_type") == 2  # edit 3 (field rule) and edit 4 (physics call)
    assert "flags = short notes" not in text
    assert text.endswith("Do not call tools you do not need.")
    assert text.count("printed_zero") == 2  # the cause rule and the edit-6 limit on it
    assert "otherwise other. Use printed_zero only when the rated or nameplate value itself" in text
    assert text.startswith(prompt.PHASE0_AGENT_INSTRUCTIONS[:60])
