from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "dev"
    app_base_url: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"
    secret_key: str = ""
    token_enc_key: str = ""
    database_url: str = ""
    database_owner_url: str = ""
    database_platform_url: str = ""
    redis_url: str = "redis://localhost:6379/0"
    connectors_mode: Literal["fake", "live"] = "fake"
    anthropic_api_key: str = ""
    llm_model_default: str = "claude-haiku-5-5"
    llm_model_writer: str = "claude-sonnet-5-5"
    sentry_dsn: str = ""
    seed_owner_phone: str = "+224620000001"
    seed_member_phone: str = "+224620000002"


@lru_cache
def get_settings() -> Settings:
    return Settings()
