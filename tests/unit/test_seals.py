"""eval/eval_codes.json is the file sealed in eval/SEALS.md (Phase 2 plan U0, review §A Q1).

The codes file names the 200 sealed motors (no key values). Its SHA-256 must match the seal, byte for byte
(.gitattributes keeps eval/ files binary so line endings never change the hash).
"""

import hashlib
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SEALS = REPO / "eval" / "SEALS.md"
CODES = REPO / "eval" / "eval_codes.json"


def _sealed_hash(name: str) -> str:
    lines = SEALS.read_text(encoding="utf-8").splitlines()
    row = next(line for line in lines if line.startswith(f"| `{name}`"))
    found = re.findall(r"`([0-9a-f]{64})`", row)
    assert len(found) == 1, row
    return found[0]


def test_codes_file_matches_the_seal() -> None:
    assert hashlib.sha256(CODES.read_bytes()).hexdigest() == _sealed_hash("eval/eval_codes.json")


def test_codes_file_is_200_distinct_catalog_codes() -> None:
    codes = json.loads(CODES.read_text(encoding="utf-8"))
    assert isinstance(codes, list) and len(codes) == 200 == len(set(codes))
    assert all(isinstance(c, str) and c.strip() == c and c for c in codes)


def test_sealed_key_file_is_not_in_the_repo_before_the_lock() -> None:
    """CLAUDE.md §2.4/§2.5: the key file is committed only after eval/sealed.lock exists."""
    if not (REPO / "eval" / "sealed.lock").exists():
        assert not (REPO / "eval" / "eval_keys_200.json").exists()
