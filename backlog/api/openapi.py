"""Write the API's OpenAPI schema for the web app's generated types (07 §8: models.py → openapi → api.ts).

`uv run python -m backlog.api.openapi web/openapi.json`, then `npm run gen:api` in web/. CI regenerates
both and fails if web/src/types/api.ts is stale. No store, no network: only the route and model shapes.
"""

import json
import sys
from pathlib import Path

from backlog import config
from backlog.api.app import create_app


def schema() -> dict[str, object]:
    """The OpenAPI document (paths and the pydantic models); `main` writes it with sorted keys."""
    settings = config.load_settings(env_file=Path("does-not-exist.env"), environ={})
    return create_app(settings).openapi()


def main(argv: list[str]) -> int:
    out = Path(argv[1]) if len(argv) > 1 else Path("web/openapi.json")
    out.write_text(json.dumps(schema(), indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
