"""Налаштування застосунку. Читаються з оточення ЛИШЕ тут, у bootstrap.

Решта коду отримує вже готові значення через конструктори. Жодного глобального
екземпляра: кожен `create_app()` будує власні Settings.
"""

from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SLATE_",
        frozen=True,
        extra="forbid",
    )

    environment: Literal["dev", "test", "staging", "prod"] = "dev"
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    # Публічний префікс за reverse proxy: https://<host>/slate/…
    base_path: str = Field(
        default="/slate",
        pattern=r"^/[a-z0-9-]+$",
    )
    # postgresql+psycopg://user:password@host:5432/db — секрет: у repr і логах прихований.
    database_url: SecretStr
