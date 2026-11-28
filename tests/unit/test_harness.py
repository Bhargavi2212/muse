"""The test harness itself (07 §6): no real network, fake_ember replays and records, make_pdf round-trips."""

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from pypdf import PdfReader


def test_real_network_is_blocked() -> None:
    with pytest.raises(AssertionError, match="real network call"), httpx.Client() as client:
        client.get("https://api.meta.ai/v1/responses")


def test_mock_transport_still_works() -> None:
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"ok": True}))
    with httpx.Client(transport=transport) as client:
        assert client.get("https://example.test/").json() == {"ok": True}


def test_fake_ember_replays_and_records(fake_ember: Callable[..., Any]) -> None:
    fake = fake_ember({("S1", 0): {"output": [], "usage": {}}})
    body = asyncio.run(fake.call({"model": "m"}, purpose="agent", run_id="r", sheet_id="S1", turn=0))
    assert body == {"output": [], "usage": {}}
    assert fake.calls[0]["sheet_id"] == "S1" and fake.calls[0]["payload"] == {"model": "m"}
    with pytest.raises(AssertionError, match="no response"):
        asyncio.run(fake.call({}, purpose="agent", sheet_id="S1", turn=1))


def test_make_pdf_round_trips(make_pdf: Callable[..., Path]) -> None:
    path = make_pdf("t.pdf", ["Speed | 1775 RPM\nFrame | 213T", ""])
    reader = PdfReader(str(path))
    assert len(reader.pages) == 2
    text = reader.pages[0].extract_text()
    assert "1775 RPM" in text and "213T" in text
    assert not (reader.pages[1].extract_text() or "").strip()
