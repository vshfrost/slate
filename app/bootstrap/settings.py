"""Налаштування застосунку. Читаються з оточення ЛИШЕ тут, у bootstrap.

Решта коду отримує вже готові значення через конструктори. Жодного глобального
екземпляра: кожен `create_app()` будує власні Settings.
"""

from datetime import time
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AnyHttpUrl, Field, SecretStr, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.shared.errors import InvalidValue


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

    @field_validator("timezone", mode="before")
    @classmethod
    def _empty_timezone_is_default(cls, raw: object) -> object:
        return "Europe/Kyiv" if raw == "" else raw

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
    # Коли перевіряти неповні серіали, за `timezone`: `09:00,18:00`.
    series_check_times: Annotated[tuple[time, ...], NoDecode] = (time(9), time(18))
    # Слот розкладу, що минув давніше, не наздоганяємо.
    schedule_grace_seconds: float = Field(default=600, gt=0)

    # Версія збірки для `/version`; образ отримує її аргументом збірки SLATE_VERSION.
    version: str = Field(default="dev", min_length=1, max_length=64)

    # Стеля всіх скачувань slate разом і ваги одного для поради «не влізе» (docs/download.md).
    download_limit_gb: int = Field(default=70, gt=0)
    # Профіль ТВ (docs/search.md): чи показує Dolby Vision і найбільший бітрейт, який тягне.
    tv_dolby_vision: bool = True
    tv_max_mbps: int = Field(default=150, gt=0)

    # Чат через notificator.
    # Токен, яким notificator викликає /chat/inbound і /chat/action (його NOTIFICATOR_CALLBACK_TOKEN_SLATE).
    chat_token: SecretStr = Field(min_length=16)
    # Адреса notificator і токен slate як його клієнта (NOTIFICATOR_CLIENTS=slate:<токен>).
    notificator_url: AnyHttpUrl
    notificator_token: SecretStr = Field(min_length=16)
    # Куди notificator віддає натискання кнопок (адреса /chat/action, доступна йому з його мережі).
    chat_callback_url: AnyHttpUrl
    # Ім'я бота notificator; без нього — типовий бот.
    chat_bot: str | None = Field(default=None, pattern=r"^[a-z0-9_]{1,32}$")
    # Початкові користувачі для `python -m bootstrap.users`: `id:роль,id:роль`, наприклад `1001:admin,1002:user`.
    bootstrap_users: Annotated[tuple[tuple[str, Role], ...], NoDecode] = ()

    # Пошук. Без ключа Prowlarr пошук відповідає «не відповідає»; без ключа TMDB — без другої мови й постера.
    prowlarr_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:9696")
    prowlarr_api_key: SecretStr = SecretStr("")
    # Prowlarr опитує всі трекери по черзі, тож відповідає довго.
    prowlarr_timeout_seconds: float = Field(default=120, gt=0)
    tmdb_url: AnyHttpUrl = AnyHttpUrl("https://api.themoviedb.org/3")
    tmdb_api_key: SecretStr = SecretStr("")
    # Короткий: без відповіді TMDB пошук іде далі лише назвою з чату.
    tmdb_timeout_seconds: float = Field(default=4, gt=0)

    # Перевірка файлів і «вже є» (docs/search.md). Без пароля qBittorrent його позначок нема.
    torrserver_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8090")
    qbit_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8091")
    qbit_user: str = "admin"
    qbit_password: SecretStr = SecretStr("")

    # «▶️ Стрім» (docs/stream.md). Адреса потоку в `.strm` — та, яку відкривають і ТВ, і Jellyfin;
    # з `torrserver_url` вона не виводиться навмисно.
    stream_base_url: AnyHttpUrl | None = None
    strm_dir: str = ""
    jellyfin_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8096")
    jellyfin_api_key: SecretStr = SecretStr("")

    # Авторемукс (docs/remux.md). Без теки скачувань його нема.
    downloads_dir: str = ""  # тека скачувань, як її бачить worker
    qbit_save_path: str = "/downloads"  # та сама тека, як її бачить qBittorrent
    remux_dv_convert: bool = False  # Dolby Vision P7 → P8.1 через dovi_tool

    @field_validator(
        "qbit_save_path",
        "remux_dv_convert",
        "download_limit_gb",
        "tv_dolby_vision",
        "tv_max_mbps",
        mode="before",
    )
    @classmethod
    def _empty_is_default(cls, raw: object, info: ValidationInfo) -> object:
        if raw != "" or info.field_name is None:
            return raw
        return cls.model_fields[info.field_name].default

    @field_validator(
        "prowlarr_url",
        "tmdb_url",
        "torrserver_url",
        "qbit_url",
        "jellyfin_url",
        mode="before",
    )
    @classmethod
    def _empty_url_is_default(cls, raw: object, info: ValidationInfo) -> object:
        # compose передає незадану змінну порожнім рядком.
        if raw != "" or info.field_name is None:
            return raw
        return cls.model_fields[info.field_name].default

    @field_validator("stream_base_url", mode="before")
    @classmethod
    def _empty_stream_base_is_unset(cls, raw: object) -> object:
        return None if raw == "" else raw

    @field_validator("qbit_user", mode="before")
    @classmethod
    def _empty_user_is_default(cls, raw: object) -> object:
        return "admin" if raw == "" else raw

    @field_validator("series_check_times", mode="before")
    @classmethod
    def _parse_times(cls, raw: object) -> object:
        if not isinstance(raw, str):
            return raw
        if not raw.strip():
            # compose передає незадану змінну порожнім рядком.
            return cls.model_fields["series_check_times"].default
        try:
            times = [time.fromisoformat(item.strip()) for item in raw.split(",")]
        except ValueError:
            raise ValueError("час перевірки задається як `09:00,18:00`") from None
        if any(t.second or t.microsecond or t.tzinfo for t in times):
            raise ValueError("час перевірки задається як `09:00,18:00`")
        return tuple(sorted(set(times)))

    @field_validator("chat_bot", mode="before")
    @classmethod
    def _empty_bot_is_default(cls, raw: object) -> object:
        # compose передає незадану змінну порожнім рядком.
        return None if raw == "" else raw

    @field_validator("bootstrap_users", mode="before")
    @classmethod
    def _parse_bootstrap_users(cls, raw: object) -> object:
        if not isinstance(raw, str):
            return raw
        if not raw.strip():
            return ()
        entries: list[tuple[str, str]] = []
        for item in raw.split(","):
            chat_user_id, separator, role = item.strip().partition(":")
            if not separator:
                raise ValueError("користувач задається як `id:роль`")
            try:
                chat_user_id = ChatUserId(chat_user_id).value
            except InvalidValue as error:
                raise ValueError(error.message) from None
            entries.append((chat_user_id, role.strip()))
        ids = [chat_user_id for chat_user_id, _ in entries]
        if len(set(ids)) != len(ids):
            raise ValueError("id користувача повторюється")
        return tuple(entries)


class DatabaseSettings(BaseSettings):
    """Лише адреса бази: для міграцій, яким решта налаштувань (чат, токени) ні до чого."""

    model_config = SettingsConfigDict(env_prefix="SLATE_", frozen=True, extra="ignore")

    database_url: SecretStr
