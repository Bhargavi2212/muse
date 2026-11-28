"""Output schema agent-v3 (04-TRD §2.3): strict-mode compliant, accepts a good final, rejects bad ones."""

import copy
from typing import Any

import jsonschema
import pytest

from backlog.agent import SCHEMA, parse_final
from backlog.errors import SchemaError
from backlog.tools import FIELDS


def _objects(node: Any) -> list[dict[str, Any]]:
    found = []
    if isinstance(node, dict):
        if node.get("type") == "object":
            found.append(node)
        for value in node.values():
            found += _objects(value)
    elif isinstance(node, list):
        for value in node:
            found += _objects(value)
    return found


def test_strict_mode_rules() -> None:
    """Meta structured output, strict: every object closed and every property required."""
    jsonschema.Draft202012Validator.check_schema(SCHEMA)
    for obj in _objects(SCHEMA):
        assert obj["additionalProperties"] is False
        assert sorted(obj["required"]) == sorted(obj["properties"])


def test_shape_matches_trd() -> None:
    props = SCHEMA["properties"]
    assert set(props) == {"motor_type", "fields", "flags"}
    assert props["motor_type"]["properties"]["value"]["enum"] == ["AC", "DC", ""]
    assert list(props["fields"]["properties"]) == FIELDS
    flag = props["flags"]["items"]["properties"]
    assert flag["type"]["enum"] == [
        "contradiction",
        "check_fail",
        "judgement",
        "image_read",
        "expected_variation",
    ]
    assert flag["cause"]["enum"] == [
        "perf_header_enclosure",
        "printed_zero",
        "nameplate_vs_spec",
        "sync_speed",
        "other",
    ]
    assert set(flag) == {
        "type",
        "cause",
        "field",
        "detail",
        "chosen_value",
        "chosen_page",
        "other_value",
        "other_page",
    }


def good_final() -> dict[str, Any]:
    return {
        "motor_type": {"value": "AC", "page": 2},
        "fields": {f: {"value": "", "page": 0} for f in FIELDS} | {"enclosure": {"value": "XPFC", "page": 2}},
        "flags": [
            {
                "type": "contradiction",
                "cause": "perf_header_enclosure",
                "field": "enclosure",
                "detail": "page 6 header says TEFC",
                "chosen_value": "XPFC",
                "chosen_page": 2,
                "other_value": "TEFC",
                "other_page": 6,
            }
        ],
    }


def test_good_final_parses() -> None:
    import json

    assert parse_final(json.dumps(good_final())) == good_final()


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: d["flags"][0].update(type="opinion"),
        lambda d: d["flags"][0].update(cause="vibes"),
        lambda d: d["fields"]["frame"].pop("page"),
        lambda d: d["fields"].pop("frame"),
        lambda d: d["motor_type"].update(value="ac"),
        lambda d: d.update(extra=1),
    ],
)
def test_bad_finals_raise_schema_error(mutate: Any) -> None:
    import json

    bad = copy.deepcopy(good_final())
    mutate(bad)
    with pytest.raises(SchemaError):
        parse_final(json.dumps(bad))


def test_not_json_raises_schema_error() -> None:
    with pytest.raises(SchemaError, match="not JSON"):
        parse_final("{'fields': ")
