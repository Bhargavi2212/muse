"""Logging: one readable console line per event and JSON lines per run (07 §5).

Never logged: API keys, Authorization headers, packet text, answer-key values. The redaction filter is a
safety net for the first two; the last two are simply never passed to a logger.
"""

import json
import logging
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

LOGGER_NAME = "backlog"
CONTEXT_FIELDS = ("run_id", "sheet_id", "event")
REDACTED = "[REDACTED]"
_SECRET_PATTERNS = [
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]{8,}"),
    re.compile(r"(MODEL_API_KEY\s*[=:]\s*)\S+"),
]


class RedactFilter(logging.Filter):
    """Replace bearer tokens and API-key assignments in the rendered message."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        for pattern in _SECRET_PATTERNS:
            msg = pattern.sub(lambda m: m.group(1) + REDACTED, msg)
        record.msg, record.args = msg, None
        return True


class RunContextFilter(logging.Filter):
    """Stamp every record with the run id so the JSON file is self-describing."""

    def __init__(self, run_id: str | None) -> None:
        super().__init__()
        self.run_id = run_id

    def filter(self, record: logging.LogRecord) -> bool:
        if getattr(record, "run_id", None) is None:
            record.run_id = self.run_id
        return True


class JsonLinesFormatter(logging.Formatter):
    """`ts, level, logger, msg` plus run_id / sheet_id / event when present."""

    def format(self, record: logging.LogRecord) -> str:
        row: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for name in CONTEXT_FIELDS:
            value = getattr(record, name, None)
            if value is not None:
                row[name] = value
        return json.dumps(row, ensure_ascii=False)


def setup_logging(*, log_dir: Path | None, run_id: str | None, level: int = logging.INFO) -> Path | None:
    """Configure the `backlog` logger: console on stderr, plus `<log_dir>/<run_id>.jsonl` if both are given.

    Returns the JSON-lines file path, or None when only the console is used. Safe to call again
    (handlers are replaced, not stacked).
    """
    logger = logging.getLogger(LOGGER_NAME)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    logger.setLevel(level)
    logger.propagate = False

    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%H:%M:%S"))
    handlers: list[logging.Handler] = [console]

    log_file: Path | None = None
    if log_dir is not None and run_id is not None:
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"{run_id}.jsonl"
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(JsonLinesFormatter())
        handlers.append(file_handler)

    for handler in handlers:
        handler.addFilter(RunContextFilter(run_id))
        handler.addFilter(RedactFilter())
        logger.addHandler(handler)
    return log_file
