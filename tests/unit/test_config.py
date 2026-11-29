"""04-TRD §1.3 paths and the Phase 1 constants (Phase 1 spec U3)."""

import builtins
import dataclasses
import importlib
import io
from pathlib import Path
from typing import Any

import pytest

from backlog import config
from backlog.errors import ConfigError

REPO = Path(__file__).resolve().parents[2]


def _load(env_text: str | None, environ: dict[str, str], tmp_path: Path) -> config.Settings:
    env_file = tmp_path / ".env"
    if env_text is not None:
        env_file.write_text(env_text, encoding="utf-8")
    return config.load_settings(env_file=env_file, environ=environ, repo_root=REPO)


def test_defaults_resolve_from_the_repo(tmp_path: Path) -> None:
    s = _load(None, {}, tmp_path)
    phase0 = (REPO / ".." / "phase0").resolve()
    assert s.phase0_dir == phase0
    assert s.dev_dir == phase0 / "data"
    assert s.corpus_dir == phase0 / "cc" / "pdf"
    assert s.corpus_manifest == phase0 / "cc" / "manifest_ac_motors.txt"
    assert s.dc_manifest == phase0 / "cc" / "manifest_unsupported.txt"
    assert s.sealed_keys == phase0 / "eval" / "eval_keys_200.json"
    assert s.data_dir == REPO / "data"
    assert s.ledger_path == REPO / "data" / "ledger.jsonl"
    assert s.traces_dir == REPO / "data" / "traces"
    assert s.runs_dir == REPO / "data" / "runs"
    assert s.logs_dir == REPO / "data" / "logs"


def test_env_file_overrides_and_relative_paths_are_from_the_repo(tmp_path: Path) -> None:
    s = _load("PHASE0_DIR=../elsewhere\nDATA_DIR=./out\n", {}, tmp_path)
    assert s.phase0_dir == (REPO / ".." / "elsewhere").resolve()
    assert s.dev_dir == s.phase0_dir / "data"  # derived defaults follow PHASE0_DIR
    assert s.data_dir == REPO / "out"


def test_empty_value_means_default(tmp_path: Path) -> None:
    s = _load("PHASE0_DIR=\nDATA_DIR=\n", {}, tmp_path)
    assert s.phase0_dir == (REPO / ".." / "phase0").resolve()
    assert s.data_dir == REPO / "data"


def test_environment_overrides_env_file(tmp_path: Path) -> None:
    s = _load(f"DATA_DIR={tmp_path / 'from-file'}\n", {"DATA_DIR": str(tmp_path / "from-env")}, tmp_path)
    assert s.data_dir == tmp_path / "from-env"


def test_explicit_path_beats_derived_default(tmp_path: Path) -> None:
    s = _load(f"BACKLOG_DEV_DIR={tmp_path / 'dev'}\n", {}, tmp_path)
    assert s.dev_dir == tmp_path / "dev"
    assert s.corpus_dir == s.phase0_dir / "cc" / "pdf"


def test_missing_required_path_raises_only_when_used(tmp_path: Path) -> None:
    s = _load(f"PHASE0_DIR={tmp_path / 'nope'}\n", {}, tmp_path)  # building Settings never raises
    with pytest.raises(ConfigError, match="BACKLOG_DEV_DIR"):
        s.require("dev_dir")
    (tmp_path / "nope" / "data").mkdir(parents=True)
    assert s.require("dev_dir") == tmp_path / "nope" / "data"


def test_settings_are_frozen(tmp_path: Path) -> None:
    s = _load(None, {}, tmp_path)
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.data_dir = tmp_path  # type: ignore[misc]


def test_constants() -> None:
    assert config.PROMPT_VERSION == "agent-v4.1"
    assert config.CACHE_KEY == "backlog-agent-v4.1"
    assert config.MODEL == "muse-ember-1.0"
    assert config.EFFORT == "minimal"
    assert config.BUDGET_STOP_USD == 8.00
    assert config.OPENING_BALANCE_USD == 0.1576
    assert config.HANG_COST_USD == 0.002
    assert config.ERROR_COST_USD == 0.001
    assert config.CONCURRENCY == 32 and config.EVAL_DEV_CONCURRENCY == 8
    assert config.TIMEOUT_S == 90 and config.MAX_TOOL_TURNS == 6
    assert config.EST_USD_PER_SHEET == 0.00100 and config.ESTIMATE_MARGIN == 1.10
    assert (config.PRICE_IN, config.PRICE_CACHED, config.PRICE_OUT) == (0.10e-6, 0.004e-6, 0.50e-6)


def test_sealed_keys_are_never_opened(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """CLAUDE.md §2.5: importing config and building Settings (defaults too) never opens SEALED_KEYS."""
    phase0 = tmp_path / "phase0"
    default_sealed = phase0 / "eval" / "eval_keys_200.json"  # the TRD §1.3 default location
    default_sealed.parent.mkdir(parents=True)
    default_sealed.write_text("{}", encoding="utf-8")
    explicit = tmp_path / "sealed.json"
    explicit.write_text("{}", encoding="utf-8")
    opened: list[str] = []
    real_open = builtins.open

    def spy(file: Any, *args: Any, **kwargs: Any) -> Any:
        opened.append(str(Path(file).resolve()) if isinstance(file, (str, Path)) else str(file))
        return real_open(file, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(io, "open", spy)
    monkeypatch.setenv("PHASE0_DIR", str(phase0))
    monkeypatch.delenv("SEALED_KEYS", raising=False)
    importlib.reload(config)  # import-time side effects
    config.use_settings(None)
    default_settings = config.get_settings()  # real loader, environment + repo .env
    assert default_settings.sealed_keys == default_sealed
    explicit_settings = _load(f"SEALED_KEYS={explicit}\n", {}, tmp_path)
    assert explicit_settings.sealed_keys == explicit
    config.use_settings(None)
    assert str(default_sealed.resolve()) not in opened
    assert str(explicit.resolve()) not in opened


def test_settings_fixture_points_everything_at_tmp(settings: config.Settings, tmp_path: Path) -> None:
    assert config.get_settings() is settings
    for path in (settings.phase0_dir, settings.data_dir, settings.sealed_keys):
        assert tmp_path in path.parents
