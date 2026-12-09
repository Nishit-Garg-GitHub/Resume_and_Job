"""Runtime settings, read from environment variables (see .env.example)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_env_file() -> None:
    """Read KEY=VALUE lines from ../.env (git-ignored) without overriding real environment variables."""
    f = BASE_DIR.parent.parent / ".env"
    if not f.is_file():
        return
    for line in f.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env_file()


def _list(name: str, default: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR.parent / 'verified_picks.db'}")
    # "anthropic" uses Claude through the Anthropic API; "groq" uses Groq; "offline" uses the deterministic
    # rule-based reader so the whole system runs (and is tested) without an API key.
    llm_provider: str = os.getenv("LLM_PROVIDER", "offline")
    llm_model: str = os.getenv("LLM_MODEL", "claude-sonnet-5-5")
    anthropic_api_key: str | None = os.getenv("ANTHROPIC_API_KEY")
    # "groq" uses Groq's OpenAI-compatible API (GROQ_API_KEY, GROQ_MODEL).
    groq_api_key: str | None = os.getenv("GROQ_API_KEY")
    groq_model: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    # CORS: explicit origins only. Never "*" together with credentials (the bug found on
    # alumini-api.tryelip.ai).
    cors_origins: list[str] = field(default_factory=lambda: _list("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"))
    stale_after_days: int = int(os.getenv("STALE_AFTER_DAYS", "150"))
    aging_after_days: int = int(os.getenv("AGING_AFTER_DAYS", "60"))
    verify_timeout_s: float = float(os.getenv("VERIFY_TIMEOUT_S", "8"))
    availability_max_days: int = int(os.getenv("AVAILABILITY_MAX_DAYS", "7"))
    relevance_min_coverage: float = float(os.getenv("RELEVANCE_MIN_COVERAGE", "0.22"))
    relevance_min_skills: int = int(os.getenv("RELEVANCE_MIN_SKILLS", "2"))
    ingestion_admin_token: str = os.getenv("INGESTION_ADMIN_TOKEN", "")
    greenhouse_boards: list[str] = field(default_factory=lambda: _list("GREENHOUSE_BOARDS", ""))
    lever_boards: list[str] = field(default_factory=lambda: _list("LEVER_BOARDS", ""))
    ashby_boards: list[str] = field(default_factory=lambda: _list("ASHBY_BOARDS", ""))
    snapshot_path: Path = BASE_DIR / "data" / "indeed_snapshot.json"
    sample_resume_path: Path = BASE_DIR / "data" / "sample_resume.txt"


settings = Settings()
