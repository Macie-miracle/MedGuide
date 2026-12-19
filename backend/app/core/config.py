from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MEDIGUIDE_", extra="ignore")

    env: str = "development"
    database_url: str = "postgresql+psycopg://mediguide:mediguide@localhost:5432/mediguide"
    redis_url: str = "redis://localhost:6379/0"

    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    # Regional settings (confirmed: Cambodia, Khmer, DDF/MoH)
    country_code: str = "KH"
    default_locale: str = "en"
    supported_locales: list[str] = ["en", "km"]
    timezone: str = "Asia/Phnom_Penh"
    emergency_number: str = "119"
    daily_run_time: str = "06:00"
    recall_poll_minutes: int = 10

    # Agent pipeline. "anthropic" calls Claude; "fake" is a deterministic offline stand-in
    # used by tests and the recorded sample run. It never ships to production.
    llm_provider: str = "anthropic"
    llm_model: str = "claude-opus-5-5"
    llm_max_tool_rounds: int = 4
    fetch_user_agent: str = "MediGuideBot/0.1 (+https://github.com/Macie-miracle/MedGuide)"
    fetch_timeout_seconds: float = 20.0
    corroboration_days: int = 14

    # Notifications (step 4). "log" providers only write to the log: for development and tests.
    app_base_url: str = "http://localhost:3000"
    push_provider: str = "log"  # "expo" in production
    expo_push_url: str = "https://exp.host/--/api/v2/push/send"
    expo_access_token: str | None = None
    email_provider: str = "log"  # "smtp" in production
    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = True
    email_from: str = "MediGuide <alerts@mediguide.example>"
    notify_max_attempts: int = 5
    deliver_every_minutes: int = 1
    alert_target_minutes: int = 15

    # Assistant (step 5). Embeddings: "voyage" (Voyage AI, recommended) or "hash" (offline,
    # keyword-like; fine for development and tests, weaker on paraphrases).
    embedding_provider: str = "hash"
    voyage_api_key: str | None = None
    voyage_model: str = "voyage-3.5"
    voyage_url: str = "https://api.voyageai.com/v1/embeddings"
    assistant_top_k: int = 8
    assistant_history_turns: int = 6
    assistant_rate_per_minute: int = 20
    news_index_days: int = 180

    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "mediguide"

    cors_origins: list[str] = ["http://localhost:3000"]

    @model_validator(mode="after")
    def _safe_in_production(self) -> "Settings":
        """Refuse to start a production server with development settings."""
        if self.env != "production":
            return self
        problems = []
        if self.jwt_secret == "change-me-in-production" or len(self.jwt_secret) < 32:
            problems.append("MEDIGUIDE_JWT_SECRET must be a random value of 32+ characters")
        if self.llm_provider == "fake":
            problems.append("MEDIGUIDE_LLM_PROVIDER=fake is for tests only")
        if any("localhost" in o for o in self.cors_origins):
            problems.append("MEDIGUIDE_CORS_ORIGINS must list your real web origins")
        if problems:
            raise ValueError("Unsafe production settings: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
