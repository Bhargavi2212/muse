"""The only HTTP client to the Meta Responses API (CLAUDE.md §2.3; 04-TRD §2.1, §4, §5; 05 §2-3).

Every call: reserve budget (BudgetStop if it could pass the $8.00 stop), POST with a 90 s timeout, retry
429/500/503 with Retry-After, write one ledger line and call `on_api_call(row)` for every billed or
assumed-billed attempt, and append the full request/response to the sheet's trace file (local only).
Hangs (timeouts, dropped connections) are assumed billed at $0.002; two hangs on one call raise EmberHang.
Any other failure is assumed billed at $0.001 (Phase 1 plan Q4). One httpx.AsyncClient per run: `session()`.
"""

import asyncio
import contextlib
import contextvars
import copy
import hashlib
import json
import logging
import os
import re
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
from dotenv import dotenv_values

from backlog import config
from backlog.errors import BudgetStop, ConfigError, EmberError, EmberHang
from backlog.logging_setup import register_secret
from backlog.models import ApiCallRow, Purpose

log = logging.getLogger(__name__)

RETRY_STATUSES = frozenset({429, 500, 503})
MAX_HANGS = 2
ERROR_BODY_CHARS = 300
PAGE_IN_FILENAME = re.compile(r"_page(\d+)\.pdf$")

OnApiCall = Callable[[ApiCallRow], None]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def cost(usage: dict[str, Any]) -> float:
    """Phase 0 cost formula: uncached input + cached input + output (reasoning tokens are part of output)."""
    cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0) or 0
    out = max(
        usage.get("output_tokens", 0), (usage.get("output_tokens_details") or {}).get("reasoning_tokens", 0)
    )
    return float(
        (usage.get("input_tokens", 0) - cached) * config.PRICE_IN
        + cached * config.PRICE_CACHED
        + out * config.PRICE_OUT
    )


def load_api_key(env_file: Path) -> str:
    """MODEL_API_KEY from `.env` first, then the environment (Phase 0 rule: an old Windows key may be set)."""
    from_file = dotenv_values(env_file).get("MODEL_API_KEY") if env_file.is_file() else None
    key = (from_file or os.environ.get("MODEL_API_KEY") or "").strip().strip('"').strip("'")
    if not key:
        raise ConfigError(f"No MODEL_API_KEY: put one line MODEL_API_KEY=<key> in {env_file}")
    return key


def key_hint(key: str) -> str:
    """The only part of the key ever shown: its last 4 characters."""
    return "..." + key[-4:]


class Ledger:
    """Project-wide spend, one JSON line per API call (05 §2); line 1 is the Phase 0 opening balance."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.reserved = 0.0
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            self._append(
                {
                    "ts": _now(),
                    "kind": "opening_balance",
                    "cost_usd": config.OPENING_BALANCE_USD,
                    "note": "Phase 0 spend (phase0/runs/ledger.jsonl), Nov 27, 2026",
                }
            )
        self._spent = sum(
            float(json.loads(line)["cost_usd"])
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )

    @property
    def spent(self) -> float:
        return self._spent

    def reserve(self) -> None:
        """Hold the per-call reserve, or raise BudgetStop if the call could pass the stop (TRD §5)."""
        if self._spent + self.reserved + config.RESERVE_PER_CALL_USD > config.BUDGET_STOP_USD:
            raise BudgetStop(
                f"spent ${self._spent:.4f} + in flight ${self.reserved:.4f}; "
                f"the stop is ${config.BUDGET_STOP_USD:.2f}"
            )
        self.reserved += config.RESERVE_PER_CALL_USD

    def release(self) -> None:
        self.reserved = max(0.0, self.reserved - config.RESERVE_PER_CALL_USD)

    def record(self, row: ApiCallRow) -> None:
        self._append({"kind": "api_call", **row})
        self._spent += row["cost_usd"]

    def _append(self, row: dict[str, Any]) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")


@dataclass
class Session:
    """One run's client, ledger and key. Calls made inside `async with session(...)` use it."""

    run_id: str
    client: httpx.AsyncClient
    ledger: Ledger
    key: str
    traces_dir: Path
    on_api_call: OnApiCall | None = None
    by_sheet: dict[str, float] = field(default_factory=dict)

    def cost_for(self, sheet_id: str) -> float:
        """Everything billed (or assumed billed) for this sheet in this session, hangs included."""
        return self.by_sheet.get(sheet_id, 0.0)


_current: contextvars.ContextVar[Session | None] = contextvars.ContextVar("ember_session", default=None)


@contextlib.asynccontextmanager
async def session(
    *,
    run_id: str,
    api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    on_api_call: OnApiCall | None = None,
) -> AsyncIterator[Session]:
    """Open the run's client (07 §3: one AsyncClient per run). `transport` is for tests only."""
    settings = config.get_settings()
    key = api_key or load_api_key(settings.repo_root / ".env")
    register_secret(key)
    async with httpx.AsyncClient(
        base_url=config.BASE_URL, timeout=config.TIMEOUT_S, transport=transport
    ) as client:
        current = Session(
            run_id=run_id,
            client=client,
            ledger=Ledger(settings.ledger_path),
            key=key,
            traces_dir=settings.traces_dir,
            on_api_call=on_api_call,
        )
        token = _current.set(current)
        try:
            yield current
        finally:
            _current.reset(token)


def current_session() -> Session:
    s = _current.get()
    if s is None:
        raise ConfigError("ember.call used outside `async with ember.session(...)`")
    return s


def _retry_after(response: httpx.Response, attempt: int) -> float:
    try:
        return float(response.headers.get("Retry-After", ""))
    except ValueError:
        return float(5 * (attempt + 1))  # Phase 0 back-off


async def call(
    payload: dict[str, Any],
    *,
    purpose: Purpose,
    run_id: str | None = None,
    sheet_id: str | None = None,
    turn: int | None = None,
    sheet_sha: str | None = None,
) -> dict[str, Any]:
    """POST /responses once (with retries). Returns the response body or raises BudgetStop / EmberError."""
    s = current_session()
    s.ledger.reserve()
    run = run_id or s.run_id

    def record(cost_usd: float, http_status: int | str, usage: dict[str, Any], billed_assumed: bool) -> None:
        row: ApiCallRow = {
            "ts": _now(),
            "cost_usd": cost_usd,
            "usage": usage,
            "purpose": purpose,
            "run_id": run,
            "sheet_id": sheet_id,
            "turn": turn,
            "http_status": http_status,
            "assumed_billed": billed_assumed,
        }
        s.ledger.record(row)
        if sheet_id is not None:
            s.by_sheet[sheet_id] = s.by_sheet.get(sheet_id, 0.0) + cost_usd
        if s.on_api_call is not None:
            s.on_api_call(row)

    def trace(response: dict[str, Any]) -> None:
        path = s.traces_dir / run / f"{sheet_sha or '_no_sheet'}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "ts": _now(),
                        "turn": turn,
                        "purpose": purpose,
                        "sheet_id": sheet_id,
                        "request": payload,
                        "response": response,
                    }
                )
                + "\n"
            )

    try:
        hangs, last_status = 0, None
        for attempt in range(config.MAX_ATTEMPTS):
            try:
                r = await s.client.post(
                    "/responses", json=payload, headers={"Authorization": f"Bearer {s.key}"}
                )
            except httpx.TransportError as exc:  # timeouts and dropped connections: assume billed
                hangs += 1
                record(config.HANG_COST_USD, type(exc).__name__, {}, True)
                trace({"error": type(exc).__name__})
                log.warning(
                    "Ember call hung (%s), attempt %d",
                    type(exc).__name__,
                    attempt + 1,
                    extra={"sheet_id": sheet_id, "event": "api_hang"},
                )
                if hangs >= MAX_HANGS:
                    raise EmberHang(f"{MAX_HANGS} hangs in a row ({type(exc).__name__})") from exc
                continue
            if r.status_code in RETRY_STATUSES:
                last_status = r.status_code
                wait = _retry_after(r, attempt)
                log.info(
                    "Ember HTTP %d, retrying in %.0f s",
                    r.status_code,
                    wait,
                    extra={"sheet_id": sheet_id, "event": "api_retry"},
                )
                await asyncio.sleep(wait)
                continue
            if r.status_code != 200:
                record(config.ERROR_COST_USD, r.status_code, {}, True)
                trace({"http_status": r.status_code, "body": r.text[:2000]})
                raise EmberError(f"HTTP {r.status_code}: {r.text[:ERROR_BODY_CHARS]}")
            body: dict[str, Any] = r.json()
            usage = body.get("usage") or {}
            record(cost(usage), 200, usage, False)
            trace(body)
            return body
        record(config.ERROR_COST_USD, last_status or "no response", {}, True)
        raise EmberError(f"gave up after {config.MAX_ATTEMPTS} attempts (last HTTP {last_status})")
    finally:
        s.ledger.release()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def public_trace(record: dict[str, Any]) -> dict[str, Any]:
    """The published trace (TRD §4): vendor packet text → {sha256, pages}; page PDFs → {sha256, page} (Q5)."""
    out = copy.deepcopy(record)
    for item in (out.get("request") or {}).get("input", []):
        content = item.get("content") if isinstance(item, dict) else None
        if not isinstance(content, list):
            continue
        for i, part in enumerate(content):
            if part.get("type") == "input_text" and str(part.get("text", "")).startswith(
                config.PACKET_TEXT_PREFIX
            ):
                text = str(part["text"])
                content[i] = {
                    "type": "input_text",
                    "redacted_packet": {"sha256": _sha(text), "pages": text.count("=== PAGE ")},
                }
            elif part.get("type") == "input_file" and "file_data" in part:
                m = PAGE_IN_FILENAME.search(str(part.get("filename", "")))
                content[i] = {
                    "type": "input_file",
                    "filename": part.get("filename"),
                    "redacted_file": {
                        "sha256": _sha(str(part["file_data"])),
                        "page": int(m.group(1)) if m else None,
                    },
                }
    return out
