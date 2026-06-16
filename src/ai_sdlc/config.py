"""Configuration loading for the AI-SDLC review agent.

Settings are read from environment variables, with an optional local .env file.
The default LLM provider is mock so the project runs offline without API keys.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PROVIDER = "mock"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_ANTHROPIC_MODEL = "claude-haiku-4-5-20251001"


def _load_dotenv(dotenv_path: Path | None = None) -> None:
    """Load a minimal .env file into os.environ without external dependencies.

    Only KEY=VALUE lines are parsed. Existing environment variables are not
    overwritten so explicit shell exports always win.
    """

    path = dotenv_path or Path.cwd() / ".env"
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


DEFAULT_ORCHESTRATOR = "auto"  # auto uses LangGraph when installed, else sequential.
DEFAULT_RETRIEVER = "tfidf"  # tfidf is offline and dependency-free. vector is optional.


@dataclass
class Settings:
    """Runtime settings for an AI-SDLC review run."""

    provider: str = DEFAULT_PROVIDER
    openai_api_key: str = ""
    openai_model: str = DEFAULT_OPENAI_MODEL
    anthropic_api_key: str = ""
    anthropic_model: str = DEFAULT_ANTHROPIC_MODEL
    orchestrator: str = DEFAULT_ORCHESTRATOR
    retriever: str = DEFAULT_RETRIEVER

    @classmethod
    def from_env(cls, dotenv_path: Path | None = None) -> "Settings":
        _load_dotenv(dotenv_path)
        provider = (os.getenv("AI_SDLC_LLM_PROVIDER") or DEFAULT_PROVIDER).strip()
        return cls(
            provider=provider or DEFAULT_PROVIDER,
            openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            openai_model=(os.getenv("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL).strip(),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
            anthropic_model=(os.getenv("ANTHROPIC_MODEL") or DEFAULT_ANTHROPIC_MODEL).strip(),
            orchestrator=(os.getenv("AI_SDLC_ORCHESTRATOR") or DEFAULT_ORCHESTRATOR).strip(),
            retriever=(os.getenv("AI_SDLC_RETRIEVER") or DEFAULT_RETRIEVER).strip(),
        )

    @property
    def model_name(self) -> str:
        if self.provider == "openai":
            return self.openai_model
        if self.provider == "anthropic":
            return self.anthropic_model
        return "mock-deterministic-v1"
