"""Shared test fixtures (07 §6).

- Every test runs with real network transports disabled: an httpx request that isn't on a MockTransport fails.
- `fake_ember` replays canned Responses-API bodies keyed by (sheet_id, turn) with `ember.call`'s keywords.
- `make_pdf` writes small text PDFs so unit tests never need vendor files.
- `settings` points every path at tmp_path and installs it as the process-wide Settings.
"""

import copy
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from backlog import config

ResponseKey = tuple[str | None, int | None]


@pytest.fixture
def settings(tmp_path: Path) -> Iterator[config.Settings]:
    """Settings with PHASE0_DIR and DATA_DIR under tmp_path (no .env, no real environment)."""
    s = config.load_settings(
        env_file=tmp_path / "no.env",
        environ={"PHASE0_DIR": str(tmp_path / "phase0"), "DATA_DIR": str(tmp_path / "data")},
    )
    config.use_settings(s)
    yield s
    config.use_settings(None)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """07 §6: a test fails if httpx tries the real network. httpx.MockTransport is unaffected."""

    def blocked(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("real network call attempted in a test; use httpx.MockTransport or fake_ember")

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)
    yield


class FakeEmber:
    """Stands in for `backlog.ember.call`: same keywords, canned responses, every call recorded."""

    def __init__(self, responses: dict[ResponseKey, dict[str, Any]]) -> None:
        self.responses = responses
        self.calls: list[dict[str, Any]] = []

    async def call(
        self,
        payload: dict[str, Any],
        *,
        purpose: str,
        run_id: str | None = None,
        sheet_id: str | None = None,
        turn: int | None = None,
        sheet_sha: str | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "payload": copy.deepcopy(payload),
                "purpose": purpose,
                "run_id": run_id,
                "sheet_id": sheet_id,
                "turn": turn,
                "sheet_sha": sheet_sha,
            }
        )
        key = (sheet_id, turn)
        if key not in self.responses:
            raise AssertionError(f"fake_ember has no response for sheet={sheet_id!r} turn={turn!r}")
        return copy.deepcopy(self.responses[key])


@pytest.fixture
def fake_ember() -> Callable[[dict[ResponseKey, dict[str, Any]]], FakeEmber]:
    """Factory: `fake = fake_ember({("S1", 0): body})`; patch `backlog.ember.call` with `fake.call`."""
    return FakeEmber


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def write_text_pdf(path: Path, pages: list[str]) -> Path:
    """Write a PDF with one page per string (lines split on newlines); "" = a page with no text."""
    writer = PdfWriter()
    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
        )
        lines = [ln for ln in text.split("\n")] if text else []
        body = (
            "BT /F1 11 Tf 72 740 Td 14 TL " + " ".join(f"({_pdf_escape(ln)}) Tj T*" for ln in lines) + " ET"
        )
        stream = DecodedStreamObject()
        stream.set_data(body.encode("latin-1"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as fh:
        writer.write(fh)
    return path


@pytest.fixture
def make_pdf(tmp_path: Path) -> Callable[..., Path]:
    """Factory: `make_pdf("a.pdf", ["page 1 text", "page 2 text"])` → path under tmp_path."""

    def _make(name: str, pages: list[str]) -> Path:
        return write_text_pdf(tmp_path / name, pages)

    return _make
