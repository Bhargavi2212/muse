"""Register on the real dev keys (Phase 2 U6; marked `data`): its key mapping equals the frozen scorer."""

import json

import pytest

from backlog import config, register, score

SETTINGS = config.load_settings()
pytestmark = [
    pytest.mark.data,
    pytest.mark.skipif(not SETTINGS.dev_dir.is_dir(), reason="BACKLOG_DEV_DIR not found"),
]


def test_product_key_matches_score_load_key_on_every_dev_key() -> None:
    keys = sorted(SETTINGS.dev_dir.glob("*.json"))
    assert len(keys) == 26
    for path in keys:
        assert register.product_key(json.loads(path.read_text(encoding="utf-8"))) == score.load_key(path)[0]


def test_load_dev_rows_are_keyed_by_catalog() -> None:
    rows = register.load_dev(SETTINGS.dev_dir)
    catalogs = {r["catalog"] for r in rows}
    assert len(catalogs) == 26 and "CCPX18346T" in catalogs
    assert {r["source"] for r in rows} == {register.DEV_SOURCE}
