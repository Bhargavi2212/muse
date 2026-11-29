"""Settings: paths from `.env` (04-TRD §1.3), prices, budget and limits (TRD §2.1, §5).

Paths: `.env` at the repo root, then the process environment (which wins). An empty value in either place
counts as unset: an empty environment variable falls through to `.env`, an empty `.env` value to the default.
Relative paths resolve from the repo root. Nothing is opened at import or when Settings are built: a missing
path raises ConfigError only when a command `require()`s it. The API key is not here; `ember.py` reads it.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values

from backlog.errors import ConfigError

REPO_ROOT = Path(__file__).resolve().parent.parent

# Meta Model API, request per TRD §2.1
BASE_URL = "https://api.meta.ai/v1"
MODEL = "muse-ember-1.0"
PROMPT_VERSION = "agent-v4.1"  # agent-v4 prompt + hollow-sheet packet text (GATES Nov 29)
CACHE_KEY = "backlog-agent-v4.1"
EFFORT = "minimal"
MAX_OUTPUT_TOKENS = 8000
MAX_TOOL_TURNS = 6
PACKET_TEXT_PREFIX = "Datasheet text extracted from the PDF (all pages, layout preserved):\n\n"  # TRD §2.1

# Prices per token; reasoning tokens are billed as output (TRD §5)
PRICE_IN = 0.10e-6
PRICE_CACHED = 0.004e-6
PRICE_OUT = 0.50e-6

# Budget (TRD §5, CLAUDE.md §2.3)
BUDGET_STOP_USD = 8.00
OPENING_BALANCE_USD = 0.1576  # Phase 0 ledger total, Nov 27
HANG_COST_USD = 0.002  # every hang/timeout is assumed billed at this
ERROR_COST_USD = 0.001  # any other failed call, assumed billed (Phase 1 plan Q4)
EST_USD_PER_SHEET = 0.0014  # agent-v4.1 corpus re-trial $0.00139/sheet, rounded up (Bhargavi, Nov 29)
ESTIMATE_MARGIN = 1.10  # image pages and retries (03-APP-FLOW §1)

# Reliability (TRD §5)
TIMEOUT_S = 90
MAX_ATTEMPTS = 4
CONCURRENCY = 32
EVAL_DEV_CONCURRENCY = 8  # Phase 1 spec U10

PathName = Literal[
    "phase0_dir", "dev_dir", "corpus_dir", "corpus_manifest", "dc_manifest", "sealed_keys", "data_dir"
]
_ENV_NAMES: dict[PathName, str] = {
    "phase0_dir": "PHASE0_DIR",
    "dev_dir": "BACKLOG_DEV_DIR",
    "corpus_dir": "CORPUS_DIR",
    "corpus_manifest": "CORPUS_MANIFEST",
    "dc_manifest": "DC_MANIFEST",
    "sealed_keys": "SEALED_KEYS",
    "data_dir": "DATA_DIR",
}


@dataclass(frozen=True)
class Settings:
    """Every external path the product uses (TRD §1.3). Derived DATA_DIR paths per 05-BACKEND-SCHEMA §2."""

    repo_root: Path
    phase0_dir: Path
    dev_dir: Path
    corpus_dir: Path
    corpus_manifest: Path
    dc_manifest: Path
    sealed_keys: Path
    data_dir: Path

    @property
    def ledger_path(self) -> Path:
        return self.data_dir / "ledger.jsonl"

    @property
    def traces_dir(self) -> Path:
        return self.data_dir / "traces"

    @property
    def runs_dir(self) -> Path:
        return self.data_dir / "runs"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def store_path(self) -> Path:
        return self.data_dir / "backlog.sqlite"

    @property
    def sealed_lock(self) -> Path:
        """eval/sealed.lock (CLAUDE.md §2.5): written once by eval-sealed; unlocks sealed register rows."""
        return self.repo_root / "eval" / "sealed.lock"

    def require(self, name: PathName) -> Path:
        """Return the path, or raise ConfigError naming its .env variable if it doesn't exist."""
        path: Path = getattr(self, name)
        if not path.exists():
            raise ConfigError(f"{_ENV_NAMES[name]} points to {path}, which does not exist (set it in .env)")
        return path


def load_settings(
    *,
    env_file: Path | None = None,
    environ: Mapping[str, str] | None = None,
    repo_root: Path = REPO_ROOT,
) -> Settings:
    """Build Settings from `.env` (default: repo root) and the environment, without side effects."""
    env_path = env_file if env_file is not None else repo_root / ".env"
    file_values = {k: v for k, v in dotenv_values(env_path).items() if v} if env_path.is_file() else {}
    env = os.environ if environ is None else environ

    def raw(name: str) -> str | None:
        return env.get(name) or file_values.get(name) or None

    def resolve(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else (repo_root / path).resolve()

    phase0 = resolve(raw("PHASE0_DIR") or "../phase0")

    def pick(name: str, default: Path) -> Path:
        value = raw(name)
        return resolve(value) if value else default

    return Settings(
        repo_root=repo_root,
        phase0_dir=phase0,
        dev_dir=pick("BACKLOG_DEV_DIR", phase0 / "data"),
        corpus_dir=pick("CORPUS_DIR", phase0 / "cc" / "pdf"),
        corpus_manifest=pick("CORPUS_MANIFEST", phase0 / "cc" / "manifest_ac_motors.txt"),
        dc_manifest=pick("DC_MANIFEST", phase0 / "cc" / "manifest_unsupported.txt"),
        sealed_keys=pick("SEALED_KEYS", phase0 / "eval" / "eval_keys_200.json"),
        data_dir=pick("DATA_DIR", repo_root / "data"),
    )


_current: Settings | None = None


def get_settings() -> Settings:
    """The process-wide Settings, loaded on first use. Always call this; don't cache it in other modules."""
    global _current
    if _current is None:
        _current = load_settings()
    return _current


def use_settings(settings: Settings | None) -> None:
    """Replace the process-wide Settings (tests, or a CLI option); None reloads on next use."""
    global _current
    _current = settings
