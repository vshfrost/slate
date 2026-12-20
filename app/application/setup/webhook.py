"""Вебхук slate у плагіні Webhook Jellyfin: налаштування запису й злиття з наявними."""

import base64
from typing import Any

PLUGIN = "Webhook"
HOOK_NAME = "slate"
MIN_SECRET_LENGTH = 16  # менше slate не приймає (`SLATE_JELLYFIN_WEBHOOK_SECRET`)

# Поля тіла, які читає slate (docs/played.md); значення підставляє плагін.
_FIELDS = (
    "NotificationType",
    "ItemType",
    "Name",
    "Year",
    "SeriesName",
    "SeasonNumber",
    "EpisodeNumber",
    "PlayedToCompletion",
    "UtcTimestamp",
)


# Назви плагін у `{{X}}` HTML-кодує (`&#1044;` замість літер); у `{{{X}}}` віддає як є й сам екранує для JSON.
_RAW_FIELDS = ("Name", "SeriesName")


def _placeholder(field: str) -> str:
    return f"{{{{{{{field}}}}}}}" if field in _RAW_FIELDS else f"{{{{{field}}}}}"


def _template() -> str:
    lines = ",\n".join(f'  "{field}": "{_placeholder(field)}"' for field in _FIELDS)
    return "{\n" + lines + "\n}"


def hook_option(uri: str, secret: str) -> dict[str, Any]:
    """Запис вебхука для `GenericOptions` плагіна: подія «переглянуто», фільми й серії."""
    return {
        "WebhookName": HOOK_NAME,
        "WebhookUri": uri,
        "NotificationTypes": ["PlaybackStop"],
        "EnableMovies": True,
        "EnableEpisodes": True,
        "EnableSeries": False,
        "EnableSeasons": False,
        "EnableAlbums": False,
        "EnableSongs": False,
        "EnableVideos": False,
        "SendAllProperties": False,
        "TrimWhitespace": False,
        "SkipEmptyMessageBody": False,
        "Headers": [{"Key": "Authorization", "Value": f"Bearer {secret}"}],
        "Template": base64.b64encode(_template().encode()).decode(),
    }


def merge(
    configuration: dict[str, Any], option: dict[str, Any]
) -> dict[str, Any] | None:
    """Налаштування плагіна з одним вебхуком slate; усе чуже лишається. Нічого міняти → `None`."""
    options = list(configuration.get("GenericOptions") or [])
    ours = [item for item in options if item.get("WebhookName") == HOOK_NAME]
    if len(ours) == 1 and all(
        ours[0].get(key) == value for key, value in option.items()
    ):
        return None
    merged = {**ours[0], **option} if ours else option
    rest = [item for item in options if item.get("WebhookName") != HOOK_NAME]
    return {**configuration, "GenericOptions": [*rest, merged]}
