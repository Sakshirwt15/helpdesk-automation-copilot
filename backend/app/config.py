"""Runtime configuration, read from environment variables."""
import os
from pathlib import Path


class Settings:
    def __init__(self) -> None:
        self.database_url: str = os.getenv("DATABASE_URL", "sqlite:///./helpdesk.db")
        # Shared secret that watsonx Assistant / Orchestrate send in the X-API-Key header.
        self.api_key: str = os.getenv("API_KEY", "dev-key")
        # Optional: if set, Agent Assist drafts replies with an LLM instead of extractive text.
        self.anthropic_api_key: str | None = os.getenv("ANTHROPIC_API_KEY") or None
        self.llm_model: str = os.getenv("LLM_MODEL", "claude-sonnet-4-5")
        self.kb_dir: str = os.getenv(
            "KB_DIR", str(Path(__file__).resolve().parent.parent / "data" / "policies")
        )
        # Minimum retrieval score for the bot to answer from the knowledge base.
        self.kb_min_score: float = float(os.getenv("KB_MIN_SCORE", "0.15"))


settings = Settings()
