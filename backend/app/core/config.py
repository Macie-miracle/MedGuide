from functools import lru_cache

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

    s3_endpoint: str = "http://localhost:9000"
    s3_bucket: str = "mediguide"

    cors_origins: list[str] = ["http://localhost:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
