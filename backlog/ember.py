"""The only HTTP client to the Meta Responses API (CLAUDE.md §2.3; 04-TRD §2.1, §4, §5; 05 §2-3).

Budget: before EVERY attempt (retries included) the attempt's worst case is reserved: all MAX_OUTPUT_TOKENS of
output plus a deliberately high input estimate from the payload size. BudgetStop is raised before sending if
spent + everything in flight + that worst case would pass the $8.00 stop, so spend can't pass it even with
32 calls in parallel. After the attempt the reserve is released and the real (or assumed) cost recorded.
Every billed or assumed-billed attempt writes exactly one ledger line and calls `on_api_call(row)`:
- success: the cost from `usage` (Phase 0 formula);
- a hang (timeout, dropped connection, or the call cancelled in flight): $0.002 assumed; two hangs in a row
  on one call raise EmberHang;
- any other failure (non-200, unreadable 200 body, 429/500/503 still failing on the last attempt): $0.001
  assumed (Phase 1 plan Q4). 429/500/503 before the last attempt are retried with Retry-After, not billed.
Error bodies are redacted before they reach a trace file or an exception. A lock file next to the ledger
allows one spending process at a time. Reasoning tokens count toward max_output_tokens (Meta docs), so
the worst case covers them.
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
import time
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import httpx
from dotenv import dotenv_values

from backlog import config
from backlog.errors import BudgetStop, ConfigError, EmberError, EmberHang
from backlog.logging_setup import MIN_SECRET_LEN, redact, register_secret
from backlog.models import ApiCallRow, CallOutcome, CallStats, Purpose

log = logging.getLogger(__name__)

JsonObject = dict[str, object]
OnApiCall = Callable[[ApiCallRow], None]
OnCallStats = Callable[[CallStats], None]  # Phase 3 U3: the runner's notices

RETRY_STATUSES = frozenset({429, 500, 503})
AUTH_STATUSES = frozenset({401, 403})  # run-level: retrying other sheets can't help
MAX_HANGS_IN_A_ROW = 2
MAX_RETRY_WAIT_S = 60.0  # cap on Retry-After so a reservation isn't held for minutes
ERROR_BODY_CHARS = 300
TRACE_BODY_CHARS = 2000
CHARS_PER_TOKEN_FLOOR = 2  # real text is ~4 chars/token; 2 over-estimates input tokens on purpose
PAGE_IN_FILENAME = re.compile(r"_page(\d+)\.pdf$")
PACKET_MARKER = "=== PAGE 1 ==="


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _int(value: object) -> int:
    return value if isinstance(value, int) else 0


def _details(usage: Mapping[str, object], key: str) -> Mapping[str, object]:
    value = usage.get(key)
    return value if isinstance(value, dict) else {}


def cost(usage: Mapping[str, object]) -> float:
    """Phase 0 cost formula: uncached input + cached input + output (reasoning tokens are part of output)."""
    cached = _int(_details(usage, "input_tokens_details").get("cached_tokens"))
    out = max(
        _int(usage.get("output_tokens")),
        _int(_details(usage, "output_tokens_details").get("reasoning_tokens")),
    )
    uncached = _int(usage.get("input_tokens")) - cached
    return uncached * config.PRICE_IN + cached * config.PRICE_CACHED + out * config.PRICE_OUT


def worst_case_cost(payload: Mapping[str, object]) -> float:
    """Upper bound for one attempt: every output token, and input estimated high from the JSON size."""
    input_tokens = len(json.dumps(payload)) / CHARS_PER_TOKEN_FLOOR
    worst = input_tokens * config.PRICE_IN + config.MAX_OUTPUT_TOKENS * config.PRICE_OUT
    return max(worst, config.HANG_COST_USD, config.ERROR_COST_USD)


def load_api_key(env_file: Path) -> str:
    """MODEL_API_KEY from `.env` first, then the environment (Phase 0 rule: an old Windows key may be set)."""
    from_file = dotenv_values(env_file).get("MODEL_API_KEY") if env_file.is_file() else None
    key = (from_file or os.environ.get("MODEL_API_KEY") or "").strip().strip('"').strip("'")
    if not key:
        raise ConfigError(f"No MODEL_API_KEY: put one line MODEL_API_KEY=<key> in {env_file}")
    if len(key) < MIN_SECRET_LEN:
        raise ConfigError(f"MODEL_API_KEY looks wrong: only {len(key)} characters")
    return key


def key_hint(key: str) -> str:
    """The only part of the key ever shown: its last 4 characters."""
    return "..." + key[-4:]


class Ledger:
    """Project-wide spend, one JSON line per API call (05 §2); line 1 is the Phase 0 opening balance."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.reserved = 0.0
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists() or not path.read_text(encoding="utf-8").strip():
            self._append(
                {
                    "ts": _now(),
                    "kind": "opening_balance",
                    "cost_usd": config.OPENING_BALANCE_USD,
                    "note": "Phase 0 spend (phase0/runs/ledger.jsonl), Nov 27, 2026",
                }
            )
        self._spent = 0.0
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                self._spent += float(json.loads(line)["cost_usd"])
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
                raise ConfigError(
                    f"ledger {path} line {n} is damaged; fix it by hand before spending"
                ) from exc

    @property
    def spent(self) -> float:
        return self._spent

    def reserve(self, amount: float) -> None:
        """Hold `amount` for one attempt, or raise BudgetStop if it could pass the stop (TRD §5)."""
        if self._spent + self.reserved + amount > config.BUDGET_STOP_USD:
            raise BudgetStop(
                f"spent ${self._spent:.4f} + in flight ${self.reserved:.4f} + next ${amount:.4f} "
                f"would pass the ${config.BUDGET_STOP_USD:.2f} stop"
            )
        self.reserved += amount

    def release(self, amount: float) -> None:
        self.reserved = max(0.0, self.reserved - amount)

    def record(self, row: ApiCallRow) -> None:
        """Count the spend first (billed either way), then write the line; a failed write stops the run."""
        self._spent += row["cost_usd"]
        try:
            self._append({"kind": "api_call", **row})
        except OSError as exc:
            raise ConfigError(
                f"could not write the ledger {self.path} after a billed call "
                f"(${row['cost_usd']:.5f}): {exc}; "
                "spending stopped, add the line by hand before running again"
            ) from exc

    def _append(self, row: Mapping[str, object]) -> None:
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")


@dataclass
class Session:
    """One run's client, ledger and key. Calls made inside `async with session(...)` use it."""

    run_id: str
    client: httpx.AsyncClient
    ledger: Ledger
    key: str
    data_dir: Path
    traces_dir: Path
    on_api_call: OnApiCall | None = None
    on_call_stats: OnCallStats | None = None
    by_sheet: dict[str, float] = field(default_factory=dict)

    def cost_for(self, sheet_id: str) -> float:
        """Everything billed (or assumed billed) for this sheet in this session, hangs included."""
        return self.by_sheet.get(sheet_id, 0.0)


_current: contextvars.ContextVar[Session | None] = contextvars.ContextVar("ember_session", default=None)


@contextlib.contextmanager
def _ledger_lock(ledger_path: Path) -> Iterator[None]:
    """One spending process per ledger: two would each reserve against the same spend and could pass $8.00."""
    lock = ledger_path.with_suffix(".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        try:
            holder = lock.read_text(encoding="utf-8").strip() or "unknown"
        except FileNotFoundError:  # released between our open and our read
            holder = "just released; try again"
        raise ConfigError(
            f"another backlog session is spending (lock {lock}, pid {holder}); "
            "if none is running, delete the lock"
        ) from exc
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)


@contextlib.asynccontextmanager
async def session(
    *,
    run_id: str,
    api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
    on_api_call: OnApiCall | None = None,
    on_call_stats: OnCallStats | None = None,
) -> AsyncIterator[Session]:
    """Open the run's client (07 §3: one AsyncClient per run) under the ledger lock; `transport`: tests."""
    settings = config.get_settings()
    key = api_key or load_api_key(settings.repo_root / ".env")
    register_secret(key)
    with _ledger_lock(settings.ledger_path):
        async with httpx.AsyncClient(
            base_url=config.BASE_URL, timeout=config.TIMEOUT_S, transport=transport
        ) as client:
            current = Session(
                run_id=run_id,
                client=client,
                ledger=Ledger(settings.ledger_path),
                key=key,
                data_dir=settings.data_dir,
                traces_dir=settings.traces_dir,
                on_api_call=on_api_call,
                on_call_stats=on_call_stats,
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
        wait = float(response.headers.get("Retry-After", ""))
    except ValueError:
        wait = float(5 * (attempt + 1))  # Phase 0 back-off
    return min(max(wait, 0.0), MAX_RETRY_WAIT_S)


async def call(
    payload: JsonObject,
    *,
    purpose: Purpose,
    run_id: str | None = None,
    sheet_id: str | None = None,
    turn: int | None = None,
    sheet_sha: str | None = None,
) -> JsonObject:
    """POST /responses (with retries). Returns the body; raises BudgetStop, EmberError or ConfigError."""
    s = current_session()
    run = run_id or s.run_id
    trace_path = s.traces_dir / run / f"{sheet_sha or '_no_sheet'}.jsonl"
    trace_ref = (
        trace_path.relative_to(s.data_dir).as_posix()
        if trace_path.is_relative_to(s.data_dir)
        else str(trace_path)
    )
    worst = worst_case_cost(payload)

    def record(cost_usd: float, http_status: int | str, usage: JsonObject, assumed: bool) -> None:
        row: ApiCallRow = {
            "ts": _now(),
            "cost_usd": cost_usd,
            "usage": usage,
            "purpose": purpose,
            "run_id": run,
            "sheet_id": sheet_id,
            "turn": turn,
            "http_status": http_status,
            "assumed_billed": assumed,
            "trace_ref": trace_ref,
        }
        s.ledger.record(row)
        if sheet_id is not None:
            s.by_sheet[sheet_id] = s.by_sheet.get(sheet_id, 0.0) + cost_usd
        if s.on_api_call is not None:
            s.on_api_call(row)

    def trace(response: Mapping[str, object]) -> None:
        trace_path.parent.mkdir(parents=True, exist_ok=True)
        with trace_path.open("a", encoding="utf-8") as fh:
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

    def stats(started: float, outcome: CallOutcome, wait: float = 0.0) -> None:
        """How the attempt went, for the runner's slow / back-off notices (03 §7). Never raises: a failing
        callback is logged, so it can't cost a billed call its ledger line or a retry (review U3)."""
        if s.on_call_stats is None:
            return
        try:
            s.on_call_stats(
                CallStats(
                    sheet_id=sheet_id, latency_s=time.monotonic() - started, outcome=outcome, wait_s=wait
                )
            )
        except Exception:
            log.exception("call stats callback failed", extra={"sheet_id": sheet_id, "event": "stats_error"})

    def unbilled_body_error(r: httpx.Response, why: str) -> EmberError:
        record(config.ERROR_COST_USD, r.status_code, {}, True)
        trace({"http_status": r.status_code, "body": redact(r.text)[:TRACE_BODY_CHARS]})
        return EmberError(why)

    hangs_in_a_row = 0
    for attempt in range(config.MAX_ATTEMPTS):
        last = attempt == config.MAX_ATTEMPTS - 1
        wait = 0.0
        s.ledger.reserve(worst)  # before every attempt, retries included (CLAUDE.md §2.3)
        started = time.monotonic()
        try:
            try:
                r = await s.client.post(
                    "/responses", json=payload, headers={"Authorization": f"Bearer {s.key}"}
                )
            except (httpx.TransportError, asyncio.CancelledError) as exc:  # in flight: assume billed
                record(config.HANG_COST_USD, type(exc).__name__, {}, True)
                trace({"error": type(exc).__name__})
                if isinstance(exc, asyncio.CancelledError):
                    raise
                stats(started, "hang")
                hangs_in_a_row += 1
                log.warning(
                    "Ember call hung (%s), attempt %d",
                    type(exc).__name__,
                    attempt + 1,
                    extra={"sheet_id": sheet_id, "event": "api_hang"},
                )
                if hangs_in_a_row >= MAX_HANGS_IN_A_ROW:
                    raise EmberHang(f"{MAX_HANGS_IN_A_ROW} hangs in a row ({type(exc).__name__})") from exc
                if last:
                    raise EmberError(f"gave up after {config.MAX_ATTEMPTS} attempts (last: a hang)") from exc
                continue
            except (
                httpx.HTTPError
            ) as exc:  # not a transport error (e.g. DecodingError): a reply came, unreadable
                record(config.ERROR_COST_USD, type(exc).__name__, {}, True)
                trace({"error": type(exc).__name__})
                raise EmberError(f"unreadable response ({type(exc).__name__})") from exc
            hangs_in_a_row = 0
            if r.status_code in RETRY_STATUSES and not last:
                wait = _retry_after(r, attempt)
                stats(started, "retry", wait)
                log.info(
                    "Ember HTTP %d, retrying in %.0f s",
                    r.status_code,
                    wait,
                    extra={"sheet_id": sheet_id, "event": "api_retry"},
                )
            elif r.status_code != 200:
                stats(started, "error")
                body_text = redact(r.text)[:ERROR_BODY_CHARS]
                log.warning(
                    "Ember HTTP %d: %s",
                    r.status_code,
                    body_text,
                    extra={"sheet_id": sheet_id, "event": "api_error"},
                )
                if r.status_code in AUTH_STATUSES:  # the key is wrong for every sheet: stop the run
                    unbilled_body_error(r, "")
                    raise ConfigError(
                        f"Meta rejected MODEL_API_KEY ({key_hint(s.key)}) with HTTP {r.status_code}: "
                        f"{body_text}; fix the key in .env, then run again"
                    )
                raise unbilled_body_error(r, f"HTTP {r.status_code}: {body_text}")
            else:
                try:
                    body = r.json()
                except ValueError as exc:  # JSONDecodeError, or bytes that aren't UTF-8
                    stats(started, "error")
                    raise unbilled_body_error(r, "HTTP 200 with a body that is not JSON") from exc
                if not isinstance(body, dict):
                    stats(started, "error")
                    raise unbilled_body_error(r, "HTTP 200 with a JSON body that is not an object")
                usage = body.get("usage")
                usage = usage if isinstance(usage, dict) else {}
                if usage:
                    record(cost(usage), 200, usage, False)
                else:  # billed but not reported: assume the error cost rather than $0
                    record(config.ERROR_COST_USD, 200, {}, True)
                trace(body)
                stats(started, "ok")  # after the ledger line and the trace
                return body
        finally:
            s.ledger.release(worst)
        await asyncio.sleep(wait)
    raise AssertionError("unreachable: the last attempt returns or raises")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _redact_parts(content: list[object]) -> None:
    for i, part in enumerate(content):
        if not isinstance(part, dict):
            continue
        kind = part.get("type")
        if kind == "input_text" and PACKET_MARKER in str(part.get("text", "")):
            text = str(part["text"])
            content[i] = {
                "type": "input_text",
                "redacted_packet": {"sha256": _sha(text), "pages": text.count("=== PAGE ")},
            }
        elif kind == "input_file" and "file_data" in part:
            m = PAGE_IN_FILENAME.search(str(part.get("filename", "")))
            content[i] = {
                "type": "input_file",
                "filename": part.get("filename"),
                "redacted_file": {
                    "sha256": _sha(str(part["file_data"])),
                    "page": int(m.group(1)) if m else None,
                },
            }
        elif kind == "input_image" and "image_url" in part:
            content[i] = {"type": "input_image", "redacted_image": {"sha256": _sha(str(part["image_url"]))}}


def public_trace(record: Mapping[str, object]) -> JsonObject:
    """The published trace (TRD §4): vendor text and pages become hashes; prompts, tool calls and tokens stay.

    Redacted: the packet text (→ {sha256, pages}), page PDFs (→ {sha256, page}, Q5), images, and the output
    of search_document calls (raw sheet lines → {sha256, lines}). Ember's own drafts and final answer stay.
    """
    out: JsonObject = copy.deepcopy(dict(record))
    request = out.get("request")
    items = request.get("input") if isinstance(request, dict) else None
    if not isinstance(items, list):
        return out
    search_calls = {
        str(i.get("call_id"))
        for i in items
        if isinstance(i, dict) and i.get("type") == "function_call" and i.get("name") == "search_document"
    }
    for item in items:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if isinstance(content, list):
            _redact_parts(content)
        if item.get("type") == "function_call_output" and str(item.get("call_id")) in search_calls:
            text = str(item.get("output", ""))
            item["output"] = {"redacted_search": {"sha256": _sha(text), "lines": len(text.splitlines())}}
    return out
