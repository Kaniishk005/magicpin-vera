"""Environment-backed service configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _members_from_env() -> list[str]:
    raw = os.getenv("VERA_TEAM_MEMBERS", "Development Team")
    return [item.strip() for item in raw.split(",") if item.strip()]


def _bool_from_env(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().casefold() in {"1", "true", "yes", "on"}


def _timeout_from_env() -> float:
    try:
        value = float(os.getenv("VERA_LLM_TIMEOUT_SECONDS", "3.5"))
    except ValueError:
        value = 3.5
    return max(0.5, min(4.0, value))


def _max_llm_calls_from_env() -> int:
    try:
        value = int(os.getenv("VERA_LLM_MAX_CALLS_PER_TICK", "2"))
    except ValueError:
        value = 2
    return max(0, min(2, value))


def _llm_api_key_from_env() -> str:
    provider = os.getenv("VERA_LLM_PROVIDER", "groq").strip().casefold()
    if provider == "groq":
        return os.getenv("GROQ_API_KEY") or os.getenv("VERA_LLM_API_KEY", "")
    return os.getenv("VERA_LLM_API_KEY", "")


@dataclass(frozen=True)
class Settings:
    database_path: Path = field(
        default_factory=lambda: Path(
            os.getenv(
                "VERA_DB_PATH",
                str(PROJECT_ROOT / ".vera" / "state.sqlite3"),
            )
        ).expanduser()
    )
    team_name: str = field(
        default_factory=lambda: os.getenv("VERA_TEAM_NAME", "VERA Challenge Team")
    )
    team_members: list[str] = field(default_factory=_members_from_env)
    model: str = field(
        default_factory=lambda: os.getenv("VERA_MODEL", "deterministic-foundation")
    )
    approach: str = field(
        default_factory=lambda: os.getenv(
            "VERA_APPROACH",
            "stateful FastAPI foundation with deterministic decision pipeline",
        )
    )
    contact_email: str = field(
        default_factory=lambda: os.getenv("VERA_CONTACT_EMAIL", "dev@example.com")
    )
    version: str = field(
        default_factory=lambda: os.getenv("VERA_VERSION", "0.1.0")
    )
    submitted_at: str = field(
        default_factory=lambda: os.getenv(
            "VERA_SUBMITTED_AT", "1970-01-01T00:00:00Z"
        )
    )
    llm_enabled: bool = field(default_factory=lambda: _bool_from_env("VERA_LLM_ENABLED"))
    llm_provider: str = field(
        default_factory=lambda: os.getenv("VERA_LLM_PROVIDER", "groq").strip().casefold()
    )
    llm_api_key: str = field(default_factory=_llm_api_key_from_env)
    llm_model: str = field(
        default_factory=lambda: os.getenv("VERA_LLM_MODEL", "openai/gpt-oss-20b")
    )
    llm_base_url: str = field(
        default_factory=lambda: os.getenv(
            "VERA_LLM_BASE_URL", "https://api.groq.com/openai/v1/chat/completions"
        )
    )
    llm_timeout_seconds: float = field(
        default_factory=_timeout_from_env
    )
    llm_max_calls_per_tick: int = field(default_factory=_max_llm_calls_from_env)
    max_context_bytes: int = 500 * 1024
