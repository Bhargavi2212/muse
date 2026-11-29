"""Intake on the real Phase 0 files (marked `data`; local only).

packet_text must equal Phase 0's byte for byte (Phase 1 spec U6): this is the text Ember was measured on.
Phase 0's function is taken from research/phase0/run_phase0.py and run as-is (no `requests` import needed).
"""

import ast
import re
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader

from backlog import config, intake

REPO = Path(__file__).resolve().parents[2]
SETTINGS = config.load_settings()
pytestmark = pytest.mark.data


def _phase0_packet_text(dev_dir: Path) -> Any:
    source = (REPO / "research" / "phase0" / "run_phase0.py").read_text(encoding="utf-8")
    fn = next(n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name == "packet_text")
    namespace: dict[str, Any] = {"PdfReader": PdfReader, "re": re, "DATA": dev_dir}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "run_phase0.py", "exec"), namespace)
    return namespace["packet_text"]


DEV_CODES = sorted(p.stem for p in SETTINGS.dev_dir.glob("*.pdf")) if SETTINGS.dev_dir.is_dir() else []


@pytest.mark.skipif(not SETTINGS.dev_dir.is_dir(), reason="BACKLOG_DEV_DIR not found")
@pytest.mark.parametrize("code", DEV_CODES)  # all 26: agent-v4.1 keeps every dev packet exactly Phase 0's
def test_packet_text_is_byte_identical_to_phase0(code: str) -> None:
    phase0 = _phase0_packet_text(SETTINGS.dev_dir)
    assert intake.packet_text(SETTINGS.dev_dir / f"{code}.pdf") == phase0(code)


@pytest.mark.skipif(
    not (SETTINGS.corpus_manifest.is_file() and SETTINGS.dc_manifest.is_file()), reason="manifests not found"
)
def test_real_manifests() -> None:
    m = intake.load_manifests(SETTINGS.corpus_manifest, SETTINGS.dc_manifest)
    assert (m.n_ac, m.n_dc) == (3277, 156)
    assert intake.manifest_motor_type("1215W", m) == "AC"  # an AC motor
    assert intake.manifest_motor_type("AP7401", m) == "unknown"  # a DC motor
    assert intake.manifest_motor_type("ECTM3774T-G-AO", m) is None  # dev-only sheet, in neither list
