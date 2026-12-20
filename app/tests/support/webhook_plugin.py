"""Поведінка справжнього плагіна Webhook Jellyfin, потрібна фейкам і тестам шаблону."""

import base64
import html
import json
import re
from typing import Any

# Поля запису вебхука, які знає плагін; усе інше він не зберігає й не повертає (зокрема `EnableProgressEvents`).
KNOWN_OPTION_FIELDS = frozenset(
    {
        "WebhookName",
        "WebhookUri",
        "NotificationTypes",
        "EnableMovies",
        "EnableEpisodes",
        "EnableSeries",
        "EnableSeasons",
        "EnableAlbums",
        "EnableSongs",
        "EnableVideos",
        "SendAllProperties",
        "TrimWhitespace",
        "SkipEmptyMessageBody",
        "Template",
        "Headers",
    }
)

# Шаблон, який slate записував до SL-59: у подвійних дужках плагін кодує нелатинські літери.
OLD_TEMPLATE = (
    "{\n"
    + ",\n".join(
        f'  "{name}": "{{{{{name}}}}}"'
        for name in (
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
    )
    + "\n}"
)
OLD_TEMPLATE_B64 = base64.b64encode(OLD_TEMPLATE.encode()).decode()

_TRIPLE = re.compile(r"\{\{\{(\w+)\}\}\}")
_DOUBLE = re.compile(r"\{\{(\w+)\}\}")


def stored(option: dict[str, Any]) -> dict[str, Any]:
    """Запис так, як його збереже й поверне плагін: лише відомі йому поля."""
    return {key: value for key, value in option.items() if key in KNOWN_OPTION_FIELDS}


def _html_encode(value: str) -> str:
    escaped = html.escape(value, quote=True).replace("&#x27;", "&#39;")
    return "".join(c if ord(c) < 128 else f"&#{ord(c)};" for c in escaped)


def render(template_b64: str, values: dict[str, str]) -> str:
    """Тіло запиту: `{{{X}}}` — значення для JSON-рядка, `{{X}}` — те саме, але HTML-закодоване."""
    template = base64.b64decode(template_b64).decode()
    json_text = _TRIPLE.sub(lambda m: json.dumps(values[m[1]])[1:-1], template)
    return _DOUBLE.sub(lambda m: _html_encode(values[m[1]]), json_text)
