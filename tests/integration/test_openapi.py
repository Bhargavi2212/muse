"""The OpenAPI dump the web types come from (07 §8; CI checks web/src/types/api.ts is current)."""

import json
from pathlib import Path

from backlog.api import openapi


def test_schema_has_the_routes_and_models_the_screens_use(tmp_path: Path) -> None:
    out = tmp_path / "openapi.json"
    assert openapi.main(["x", str(out)]) == 0
    raw = out.read_bytes()
    assert b"\r\n" not in raw  # LF on every machine, so CI's diff check is stable
    schema = json.loads(raw)
    assert {"/queue", "/runs/{run_id}/events", "/flags/{flag_id}/resolve"} <= set(schema["paths"])
    assert {"FeedRow", "QueueItem", "SheetDetail", "RunOut", "EstimateOut"} <= set(
        schema["components"]["schemas"]
    )
    assert openapi.schema() == schema  # deterministic
