"""Налаштування застосунку. Читаються з оточення ЛИШЕ тут, у bootstrap.

Решта коду отримує вже готові значення через конструктори. Жодного глобального
екземпляра: кожен `create_app()` будує власні Settings.
"""

from dataclasses import dataclass
from datetime import time
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AnyHttpUrl,
    Field,
    SecretStr,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from bootstrap.version import installed_version
from domain.identity.role import Role
from domain.identity.user import ChatUserId
from domain.shared.errors import InvalidValue


@dataclass(frozen=True, slots=True)
class NotificatorChat:
    service_token: SecretStr
    url: AnyHttpUrl
    token: SecretStr
    callback_url: AnyHttpUrl


@dataclass(frozen=True, slots=True)
class TelegramChat:
    bot_token: SecretStr
    chat_id: str


_NOTIFICATOR_FIELDS = (
    "chat_token",
    "notificator_url",
    "notificator_token",
    "chat_callback_url",
)


def _required_for(channel: str, value: object, info: ValidationInfo) -> object:
    # Невідомий канал у data не потрапляє: тоді помилка лише про нього.
    if value is None and info.data.get("chat_channel") == channel:
        raise ValueError(f"обов'язкове для каналу {channel}")
    return value


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SLATE_",
        frozen=True,
        extra="forbid",
    )

    environment: Literal["dev", "test", "staging", "prod"] = "dev"
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, ge=1, le=65535)
    # Адреса сервера в домашній мережі (пише `slate setup`): API відповідає за нею, не лише за localhost.
    lan_ip: str | None = None
    # Додаткові імена, за якими до API звертаються (Host): `home.lan,slate.example`.
    allowed_hosts: Annotated[tuple[str, ...], NoDecode] = ()
    # Публічний префікс за reverse proxy: https://<host>/slate/…
    base_path: str = Field(
        default="/slate",
        pattern=r"^/[a-z0-9-]+$",
    )
    # Тека з готовою бордою (index.html і assets/). Не задано — тека `bootstrap/board` з релізу, якщо вона є.
    web_dir: Path | None = None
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
    # Скільки задач воркер виконує одночасно; авторемукс — окремою смугою понад це число.
    worker_concurrency: int = Field(default=4, ge=1)
    job_max_attempts: int = Field(default=5, ge=1)
    job_retry_base_seconds: float = Field(default=30, gt=0)
    job_retry_max_seconds: float = Field(default=3600, gt=0)
    # Воркер, що працює над задачею, поновлює захоплення; без поновлення стільки часу вона покинута.
    job_abandoned_after_seconds: float = Field(default=60, gt=0)
    # Коли перевіряти неповні серіали, за `timezone`: `09:00,18:00`.
    series_check_times: Annotated[tuple[time, ...], NoDecode] = (time(9), time(18))
    # Слот розкладу, що минув давніше, не наздоганяємо.
    schedule_grace_seconds: float = Field(default=600, gt=0)

    # Версія для `/version`: образ Docker задає її аргументом збірки SLATE_VERSION, інакше це
    # встановлений реліз, а код без релізу — `dev`.
    version: str = Field(default_factory=installed_version, min_length=1, max_length=64)

    # Стеля всіх скачувань slate разом і ваги одного для поради «не влізе» (docs/download.md).
    download_limit_gb: int = Field(default=70, gt=0)
    # Профіль ТВ (docs/search.md): чи показує Dolby Vision і найбільший бітрейт, який тягне.
    tv_dolby_vision: bool = True
    tv_max_mbps: int = Field(default=150, gt=0)

    # Канал чату. Обов'язкові лише поля вибраного, тож оголошений він перед ними.
    # Не задано (порожньо) — зовнішнього каналу нема, slate працює з бордою; з заповненими полями notificator
    # (без вибору каналу) це notificator, як було до SL-97.
    chat_channel: Literal["notificator", "telegram"] | None = None
    # Свій бот slate (канал telegram).
    telegram_bot_token: SecretStr | None = Field(default=None, validate_default=True)
    telegram_chat_id: str | None = Field(default=None, validate_default=True)

    # Чат через notificator.
    # Токен, яким notificator викликає /chat/inbound і /chat/action (його NOTIFICATOR_CALLBACK_TOKEN_SLATE).
    chat_token: SecretStr | None = Field(
        default=None, min_length=16, validate_default=True
    )
    # Адреса notificator і токен slate як його клієнта (NOTIFICATOR_CLIENTS=slate:<токен>).
    notificator_url: AnyHttpUrl | None = Field(default=None, validate_default=True)
    notificator_token: SecretStr | None = Field(
        default=None, min_length=16, validate_default=True
    )
    # Куди notificator віддає натискання кнопок (адреса /chat/action, доступна йому з його мережі).
    chat_callback_url: AnyHttpUrl | None = Field(default=None, validate_default=True)

    @model_validator(mode="before")
    @classmethod
    def _choose_default_channel(cls, data: object) -> object:
        """Канал не обрано (compose передає незадану змінну порожнім рядком): notificator, якщо задано його поля, інакше нічого."""
        if not isinstance(data, dict) or data.get("chat_channel") not in (None, ""):
            return data
        has_notificator = any(
            data.get(name) not in (None, "") for name in _NOTIFICATOR_FIELDS
        )
        return {**data, "chat_channel": "notificator" if has_notificator else None}

    @field_validator(
        "telegram_bot_token",
        "telegram_chat_id",
        "chat_token",
        "notificator_url",
        "notificator_token",
        "chat_callback_url",
        mode="before",
    )
    @classmethod
    def _empty_chat_field_is_unset(cls, raw: object) -> object:
        return None if raw == "" else raw

    @field_validator("telegram_bot_token", "telegram_chat_id")
    @classmethod
    def _required_for_telegram(cls, value: object, info: ValidationInfo) -> object:
        return _required_for("telegram", value, info)

    @field_validator(
        "chat_token", "notificator_url", "notificator_token", "chat_callback_url"
    )
    @classmethod
    def _required_for_notificator(cls, value: object, info: ValidationInfo) -> object:
        return _required_for("notificator", value, info)

    def chat(self) -> NotificatorChat | TelegramChat | None:
        """Налаштування вибраного каналу; `None` — каналу нема, лише борда. Що поля каналу задані, перевірили валідатори."""
        if self.chat_channel is None:
            return None
        if (
            self.chat_channel == "telegram"
            and self.telegram_bot_token is not None
            and self.telegram_chat_id is not None
        ):
            return TelegramChat(
                bot_token=self.telegram_bot_token, chat_id=self.telegram_chat_id
            )
        if (
            self.chat_channel == "notificator"
            and self.chat_token is not None
            and self.notificator_url is not None
            and self.notificator_token is not None
            and self.chat_callback_url is not None
        ):
            return NotificatorChat(
                service_token=self.chat_token,
                url=self.notificator_url,
                token=self.notificator_token,
                callback_url=self.chat_callback_url,
            )
        raise ValueError(f"канал «{self.chat_channel}» налаштовано не повністю")

    # Ім'я бота notificator; без нього — типовий бот.
    chat_bot: str | None = Field(default=None, pattern=r"^[a-z0-9_]{1,32}$")
    # Початкові користувачі для `python -m bootstrap.users`: `id:роль,id:роль`, наприклад `1001:admin,1002:user`.
    bootstrap_users: Annotated[tuple[tuple[str, Role], ...], NoDecode] = ()

    # Пошук. Без ключа Prowlarr пошук відповідає «не відповідає»; без ключа Jellyfin (каталог назв) — без другої мови й постера, тривалість фільму дає Wikidata, серіали (серії, сезон, тривалість серії) — TVmaze, обидва без ключа.
    prowlarr_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:9696")
    prowlarr_api_key: SecretStr = SecretStr("")
    # Prowlarr опитує всі трекери по черзі, тож відповідає довго.
    prowlarr_timeout_seconds: float = Field(default=120, gt=0)
    # Prowlarr з борди (docs/prowlarr-board.md): slate входить у нього сам цим логіном (його пише `slate setup`) і віддає
    # браузеру на окремому порту. Без порту чи пароля кнопки в кабінеті нема.
    prowlarr_user: str = ""
    prowlarr_password: SecretStr = SecretStr("")
    prowlarr_proxy_port: int | None = Field(default=None, ge=1, le=65535)
    # Запити браузера до Prowlarr довгі (його довгі опитування), тому ліміт більший, ніж для пошуку.
    prowlarr_web_timeout_seconds: float = Field(default=150, gt=0)
    # Короткий: без відповіді Jellyfin чи TVmaze пошук іде далі без другої назви, тривалості й серій.
    catalog_timeout_seconds: float = Field(default=4, gt=0)
    wikidata_url: AnyHttpUrl = AnyHttpUrl("https://query.wikidata.org/sparql")
    # Ще коротший: без відповіді Wikidata тривалість невідома, пошук не чекає.
    wikidata_timeout_seconds: float = Field(default=3, gt=0)
    tvmaze_url: AnyHttpUrl = AnyHttpUrl("https://api.tvmaze.com")

    # Перевірка файлів і «вже є» (docs/search.md). Без пароля qBittorrent його позначок нема.
    torrserver_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8090")
    qbit_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8091")
    qbit_user: str = "admin"
    qbit_password: SecretStr = SecretStr("")
    # qBittorrent з борди (docs/qbittorrent-board.md): окремий порт проксі; без нього чи без пароля кнопки в кабінеті нема.
    qbit_proxy_port: int | None = Field(default=None, ge=1, le=65535)
    qbit_web_timeout_seconds: float = Field(default=30, gt=0)

    # «▶️ Стрім» (docs/stream.md). Адреса потоку в `.strm` — та, яку відкривають і ТВ, і Jellyfin;
    # з `torrserver_url` вона не виводиться навмисно.
    stream_base_url: AnyHttpUrl | None = None
    strm_dir: str = ""
    jellyfin_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:8096")
    jellyfin_api_key: SecretStr = SecretStr("")

    # Секрет, яким плагін Webhook Jellyfin підписує події (docs/played.md). Без нього вхід вебхука не підіймається.
    jellyfin_webhook_secret: SecretStr | None = Field(default=None, min_length=16)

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
        "worker_concurrency",
        mode="before",
    )
    @classmethod
    def _empty_is_default(cls, raw: object, info: ValidationInfo) -> object:
        if raw != "" or info.field_name is None:
            return raw
        return cls.model_fields[info.field_name].default

    @field_validator(
        "prowlarr_url",
        "wikidata_url",
        "tvmaze_url",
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

    @field_validator("allowed_hosts", mode="before")
    @classmethod
    def _parse_allowed_hosts(cls, raw: object) -> object:
        if not isinstance(raw, str):
            return raw
        return tuple(item.strip().lower() for item in raw.split(",") if item.strip())

    @field_validator(
        "stream_base_url",
        "jellyfin_webhook_secret",
        "lan_ip",
        "web_dir",
        "prowlarr_proxy_port",
        "qbit_proxy_port",
        mode="before",
    )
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
