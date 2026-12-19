import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_refuses_development_settings():
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        Settings(
            env="production",
            _env_file=None,
            jwt_secret="change-me-in-production",
            llm_provider="anthropic",
            cors_origins=["https://app.example.org"],
        )
    with pytest.raises(ValidationError, match="fake"):
        Settings(
            env="production",
            _env_file=None,
            jwt_secret="x" * 48,
            llm_provider="fake",
            cors_origins=["https://app.example.org"],
        )
    with pytest.raises(ValidationError, match="CORS"):
        Settings(
            env="production",
            _env_file=None,
            jwt_secret="x" * 48,
            llm_provider="anthropic",
            cors_origins=["http://localhost:3000"],
        )


def test_production_accepts_real_settings():
    s = Settings(
        env="production",
        _env_file=None,
        jwt_secret="x" * 48,
        llm_provider="anthropic",
        cors_origins=["https://app.example.org"],
    )
    assert s.env == "production"
