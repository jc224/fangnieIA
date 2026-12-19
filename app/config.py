from functools import lru_cache
from typing import Literal

from pydantic import Field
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
    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_login_config_id: str = ""
    meta_graph_version: str = "v27.0"
    meta_webhook_verify_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_token: str = ""
    # Single-tenant in V1: the tenant that owns the WhatsApp number.
    whatsapp_tenant_slug: str = ""
    whatsapp_graph_version: str = "v25.0"
    # Empty = free text, delivered only within 24 h of a message from the person.
    whatsapp_login_template: str = "fangnie_code_connexion"
    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""
    # Until TikTok has audited the application, only private publications are accepted.
    tiktok_audited: bool = False
    video_max_mb: int = Field(default=100, ge=1, le=1024)
    # Merchant account at Djomy: client identifier, client secret and API address.
    djomy_api_key: str = ""
    djomy_secret: str = ""
    djomy_base_url: str = ""
    # When on, the agents stop while an invoice is more than 7 days unpaid.
    subscription_suspension: bool = False
    sentry_dsn: str = ""
    conversation_retention_months: int = Field(default=24, ge=1)
    data_dir: str = "data"
    seed_owner_phone: str = "+224620000001"
    seed_member_phone: str = "+224620000002"


@lru_cache
def get_settings() -> Settings:
    return Settings()
