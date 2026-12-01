"""F12 (TRD §2.7 explain-v1, Phase 4 U9): Ember explains each register mismatch, one call per flag, through
ember.py (real session + ledger, mocked HTTP)."""

import contextlib
import json
import sqlite3
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from backlog import agent, commands, config, ember, explain_prompt
from backlog.errors import ConfigError, SchemaError
from backlog.queue_view import queue
from backlog.store import Store
from backlog.store_schema import EXPLAIN_COLUMNS
from tests.conftest import write_text_pdf
from tests.unit.test_agent import final_response
from tests.unit.test_store import _final_with, _flag, _result

RUN = "r1"
PAGES = ["CUSTOMER INFORMATION PACKET C000\nService Factor 1.15", "Performance\nEfficiency 89.5 %"]


class Api:
    def __init__(self) -> None:
        self.bodies: list[dict[str, Any]] = []
        self.answer = {"likely_reason": "sheet_revision", "explanation": "Page 2 prints 89.5.", "page": 2}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        return httpx.Response(200, json=final_response(json.dumps(self.answer)))


@pytest.fixture
def api(settings: config.Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[Api]:
    handler = Api()
    real = ember.session

    @contextlib.asynccontextmanager
    async def session(**kwargs: Any) -> AsyncIterator[ember.Session]:
        async with real(**kwargs, api_key="test-key-0000", transport=httpx.MockTransport(handler)) as s:
            yield s

    monkeypatch.setattr(ember, "session", session)
    yield handler


def _setup(settings: config.Settings, tmp_path: Path) -> int:
    """One sheet: a register_mismatch on efficiency (against an old run) and an Ember contradiction."""
    pdf = write_text_pdf(tmp_path / "C000.pdf", PAGES)
    store = Store.open(settings.store_path, ledger=settings.ledger_path)
    store.create_run(RUN, corpus="folder", prompt_version="agent-v4.1", effort="minimal", commit="abc1234")
    sid = store.upsert_sheet(RUN, sha256="c" * 64, path=pdf, catalog_file="C000")
    store.write_result(sid, _result(_final_with([_flag("contradiction")])))
    store.conn.execute(
        "INSERT INTO flags (sheet_id, field, type, cause, detail, chosen_value, chosen_page, other_value,"
        " other_page, source, status) VALUES (?, 'efficiency_full_load_pct', 'register_mismatch', 'other', ?,"
        " '89.5', 2, '88.2', 0, 'code', 'open')",
        (sid, "register (run:old) says '88.2'; the sheet prints '89.5'"),
    )
    store.conn.commit()
    flag_id = store.conn.execute("SELECT id FROM flags WHERE type = 'register_mismatch'").fetchone()[0]
    store.close()
    return int(flag_id)


def _explain(settings: config.Settings) -> tuple[int, list[str]]:
    out: list[str] = []
    code = commands.explain_mismatches(settings, RUN, yes=True, echo=out.append, confirm=lambda _: False)
    return code, out


def test_one_call_per_register_mismatch_stored_and_shown(
    settings: config.Settings, api: Api, tmp_path: Path
) -> None:
    flag_id = _setup(settings, tmp_path)
    code, out = _explain(settings)
    assert code == 0 and len(api.bodies) == 1  # the contradiction gets no call
    body = api.bodies[0]
    assert body["reasoning"] == {"effort": "minimal"} and "tools" not in body
    assert body["text"]["format"]["strict"] is True
    assert body["text"]["format"]["schema"]["properties"]["likely_reason"]["enum"] == list(
        explain_prompt.EXPLAIN_REASONS
    )
    text = body["input"][0]["content"][0]["text"]
    assert (
        "Sheet value: 89.5 (page 2)" in text and "Register value: 88.2 (source: approved in run old)" in text
    )
    assert "=== PAGE 2 ===" in text  # the packet as Ember saw it
    ledger = [json.loads(ln) for ln in settings.ledger_path.read_text(encoding="utf-8").splitlines()]
    assert ledger[-1]["purpose"] == "register_explain" and ledger[-1]["sheet_id"] == f"flag-{flag_id}"
    store = Store.open(settings.store_path)
    row = store.conn.execute(
        "SELECT explain_reason, explain_text, explain_page, explain_verified, explain_version FROM flags"
        " WHERE id = ?",
        (flag_id,),
    ).fetchone()
    assert tuple(row) == ("sheet_revision", "Page 2 prints 89.5.", 2, 1, explain_prompt.explain_version_tag())
    items = [i for g in queue(store.conn, RUN).groups for c in g.causes for i in c.items]
    explained = [i.explanation for i in items if i.type == "register_mismatch"]
    assert explained[0] is not None and explained[0].verified and explained[0].page == 2
    assert all(i.explanation is None for i in items if i.type != "register_mismatch")
    store.close()
    code, out = _explain(settings)  # resume: nothing left, no call
    assert code == 0 and "nothing to explain" in out and len(api.bodies) == 1


def test_a_changed_prompt_cant_resume(settings: config.Settings, api: Api, tmp_path: Path) -> None:
    _setup(settings, tmp_path)
    store = Store.open(settings.store_path)
    store.conn.execute("UPDATE flags SET explain_version = 'explain-v0:abc' WHERE type = 'register_mismatch'")
    store.conn.commit()
    store.close()
    with pytest.raises(ConfigError, match="a changed prompt can't resume"):
        _explain(settings)
    assert api.bodies == []


def test_the_command_stops_before_a_call_that_could_pass_its_limit(
    settings: config.Settings, api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(settings, tmp_path)
    monkeypatch.setattr(commands, "EXPLAIN_STOP_USD", 0.0001)
    code, out = _explain(settings)
    assert api.bodies == [] and any("stopped before flag" in line for line in out)
    assert code == 3  # stopped at a limit (BudgetStop's exit code); the next command resumes


def test_page_check_and_enum() -> None:
    pages = ["Service Factor 1.15", "Efficiency 89.5 %"]
    answer = {"likely_reason": "unit_or_format", "explanation": "x", "page": 2}
    ok = agent.parse_explanation(json.dumps(answer), sheet_value="89.5", page_texts=pages)
    assert ok["verified"] and ok["reason"] == "unit_or_format"
    wrong_page = agent.parse_explanation(
        json.dumps({**answer, "page": 1}), sheet_value="89.5", page_texts=pages
    )
    assert not wrong_page["verified"]  # stored, marked unverified
    no_page = agent.parse_explanation(json.dumps({**answer, "page": 9}), sheet_value="89.5", page_texts=pages)
    assert not no_page["verified"]
    blank = agent.parse_explanation(json.dumps(answer), sheet_value="", page_texts=pages)
    assert not blank["verified"]  # a blank sheet value can't be shown on a page
    with pytest.raises(SchemaError, match="explain-v1"):
        agent.parse_explanation(
            json.dumps({**answer, "likely_reason": "because"}), sheet_value="89.5", page_texts=pages
        )
    with pytest.raises(SchemaError, match="not JSON"):
        agent.parse_explanation("no", sheet_value="89.5", page_texts=pages)


def test_an_old_flags_table_gets_the_explain_columns_with_a_backup(
    settings: config.Settings, tmp_path: Path
) -> None:
    _setup(settings, tmp_path)
    old = sqlite3.connect(settings.store_path)  # flags as Phase 4 U4 left them: no explain columns
    for name in EXPLAIN_COLUMNS:
        old.execute(f"ALTER TABLE flags DROP COLUMN {name}")
    old.commit()
    old.row_factory = sqlite3.Row  # as the API's read-only connection
    items = [i for g in queue(old, RUN).groups for c in g.causes for i in c.items]  # read-only, unmigrated
    assert items and all(i.explanation is None for i in items)
    old.close()
    store = Store.open(settings.store_path)
    have = {r[1] for r in store.conn.execute("PRAGMA table_info(flags)")}
    assert set(EXPLAIN_COLUMNS) <= have
    assert store.conn.execute("SELECT COUNT(*) FROM flags").fetchone()[0] == 2  # every row kept
    assert list((settings.store_path.parent / "archive").glob("backlog-before-flag-explain-*.sqlite"))
    store.close()


def test_trd_holds_the_exact_explain_v1_text_and_hash() -> None:
    trd = (Path(__file__).parents[2] / "docs" / "04-TRD.md").read_text(encoding="utf-8")
    assert "```\n" + explain_prompt.EXPLAIN_INSTRUCTIONS + "\n```" in trd
    assert explain_prompt.explain_sha() in trd and explain_prompt.explain_version_tag() in trd


def _more_flags(settings: config.Settings) -> None:
    """A second open register_mismatch (frame) and an info one (register_partial: agrees, no call)."""
    store = Store.open(settings.store_path)
    sid = store.conn.execute("SELECT id FROM sheets").fetchone()[0]
    for field, cause, status in (("frame", "other", "open"), ("voltage_v", "register_partial", "info")):
        store.conn.execute(
            "INSERT INTO flags (sheet_id, field, type, cause, detail, chosen_value, chosen_page, other_value,"
            " other_page, source, status) VALUES (?, ?, 'register_mismatch', ?, 'register (dev) says x',"
            " '1.15', 1, '1.0', 0, 'code', ?)",
            (sid, field, cause, status),
        )
    store.conn.commit()
    store.close()


def test_the_limit_counts_what_this_command_spent(
    settings: config.Settings, api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each call's worst case $0.004, each answer bills $0.003, limit $0.005: the first call fits, the second
    doesn't (0.004 > 0.005 - 0.003). Code that ignored the spend would make both calls."""
    _setup(settings, tmp_path)
    _more_flags(settings)
    monkeypatch.setattr(ember, "worst_case_cost", lambda _payload: 0.004)
    monkeypatch.setattr(commands, "EXPLAIN_STOP_USD", 0.005)
    pricey = {**final_response(json.dumps(api.answer)), "usage": {"input_tokens": 0, "output_tokens": 6000}}
    monkeypatch.setattr(
        Api, "__call__", lambda self, r: (self.bodies.append(1), httpx.Response(200, json=pricey))[1]
    )
    code, out = _explain(settings)
    assert len(api.bodies) == 1 and code == 3
    assert any("1 explained, 0 failed, 1 not tried" in line for line in out)


def test_a_bad_answer_skips_that_flag_only_and_info_flags_get_no_call(
    settings: config.Settings, api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(settings, tmp_path)
    _more_flags(settings)
    answers = iter(['{"likely_reason": "because", "explanation": "x", "page": 1}', json.dumps(api.answer)])
    monkeypatch.setattr(
        Api,
        "__call__",
        lambda self, r: (self.bodies.append(1), httpx.Response(200, json=final_response(next(answers))))[1],
    )
    code, out = _explain(settings)
    assert len(api.bodies) == 2  # two open mismatches; the register_partial info flag gets no call
    assert code == 4 and any("1 explained, 1 failed, 0 not tried" in line for line in out)
    store = Store.open(settings.store_path)
    explained = store.conn.execute("SELECT COUNT(*) FROM flags WHERE explain_version IS NOT NULL").fetchone()[
        0
    ]
    store.close()
    assert explained == 1  # the failed one stays open to the next command


def test_the_project_stop_inside_ember_call_stops_the_command(
    settings: config.Settings, api: Api, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(settings, tmp_path)
    near = ember.Ledger(settings.ledger_path).spent + 0.003  # enough for the estimate, not one call's worst
    monkeypatch.setattr(config, "BUDGET_STOP_USD", near)
    code, out = _explain(settings)
    assert api.bodies == [] and code == 3 and any("stopped before flag" in line for line in out)
