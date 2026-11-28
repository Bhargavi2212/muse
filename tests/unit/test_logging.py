"""07 §5: console + JSON-lines log, and nothing secret ever reaches either."""

import json
import logging
from pathlib import Path

import pytest

from backlog.logging_setup import setup_logging


def test_json_lines_file_has_context_fields(tmp_path: Path) -> None:
    log_file = setup_logging(log_dir=tmp_path, run_id="run-1")
    logging.getLogger("backlog.test").info("sheet done", extra={"sheet_id": "S1", "event": "sheet_done"})
    for h in logging.getLogger("backlog").handlers:
        h.flush()
    assert log_file == tmp_path / "run-1.jsonl"
    row = json.loads(log_file.read_text(encoding="utf-8").splitlines()[-1])
    assert row["level"] == "INFO"
    assert row["run_id"] == "run-1"
    assert row["sheet_id"] == "S1"
    assert row["event"] == "sheet_done"
    assert row["msg"] == "sheet done"
    assert "ts" in row


@pytest.mark.parametrize(
    "secret",
    [
        "Authorization: Bearer abcdefghijklmnop1234",
        "headers={'Authorization': 'Bearer sk-live-0123456789abcdef'}",
        "MODEL_API_KEY=supersecretvalue12345",
    ],
)
def test_secrets_are_redacted(tmp_path: Path, capsys: pytest.CaptureFixture[str], secret: str) -> None:
    log_file = setup_logging(log_dir=tmp_path, run_id="run-2")
    logging.getLogger("backlog.test").warning("request failed: %s", secret)
    for h in logging.getLogger("backlog").handlers:
        h.flush()
    text = log_file.read_text(encoding="utf-8") + capsys.readouterr().err
    assert "[REDACTED]" in text
    for token in ("abcdefghijklmnop1234", "sk-live-0123456789abcdef", "supersecretvalue12345"):
        assert token not in text


def test_console_only_when_no_dir(capsys: pytest.CaptureFixture[str]) -> None:
    assert setup_logging(log_dir=None, run_id=None) is None
    logging.getLogger("backlog.test").info("hello")
    assert "hello" in capsys.readouterr().err


def test_registered_secret_is_redacted_everywhere(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A key without 'Bearer'/'MODEL_API_KEY' around it, in the message, an extra field or a traceback."""
    from backlog.logging_setup import register_secret

    register_secret("plainkey-7f3a9c2e1b")
    log_file = setup_logging(log_dir=tmp_path, run_id="run-3")
    logger = logging.getLogger("backlog.test")
    logger.error("call failed for plainkey-7f3a9c2e1b", extra={"sheet_id": "S-plainkey-7f3a9c2e1b"})
    try:
        raise RuntimeError("server echoed plainkey-7f3a9c2e1b")
    except RuntimeError:
        logger.exception("boom")
    for h in logging.getLogger("backlog").handlers:
        h.flush()
    text = log_file.read_text(encoding="utf-8") + capsys.readouterr().err
    assert "plainkey-7f3a9c2e1b" not in text
    assert text.count("[REDACTED]") >= 3


def test_short_values_are_not_registered() -> None:
    from backlog.logging_setup import register_secret

    with pytest.raises(ValueError, match="too short"):
        register_secret("abc")
