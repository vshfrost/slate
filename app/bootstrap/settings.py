"""Налаштування застосунку. Читаються з оточення ЛИШЕ тут, у bootstrap.

Решта коду отримує вже готові значення через конструктори. Жодного глобального
екземпляра: кожен `create_app()` будує власні Settings.
"""

from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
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
    # Часова зона cron-розкладу (назва IANA).
    timezone: str = "Europe/Kyiv"

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError, ValueError:
            raise ValueError(f"Невідома часова зона: {value}") from None
        return value

    # Воркер: як часто звіряти чергу, якщо сповіщень нема.
    worker_poll_seconds: float = Field(default=5, gt=0)
    job_max_attempts: int = Field(default=5, ge=1)
    job_retry_base_seconds: float = Field(default=30, gt=0)
    job_retry_max_seconds: float = Field(default=3600, gt=0)
    # Задача, захоплена давніше, вважається покинутою воркером, що впав.
    job_abandoned_after_seconds: float = Field(default=900, gt=0)
    # Слот розкладу, що минув давніше, не наздоганяємо.
    schedule_grace_seconds: float = Field(default=600, gt=0)
