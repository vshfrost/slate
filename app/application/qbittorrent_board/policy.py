"""Що з веб-інтерфейсу qBittorrent борда пускає: лише черга, пауза, продовження й обмеження швидкості.

Борда без входу, а в налаштуваннях qBittorrent можна задати програму, яку він запускає на сервері. Тому обмеження
перевіряє slate на кожному запиті, а не лише інтерфейс: що не перелічено нижче, те відмова. Перелік точний: шлях
порівнюється дослівно, шлях зі спробою обійти (`..`, `%`, `;`, `\\`, `//`, не ASCII) відхиляється ще до порівняння.
"""

from typing import Final

_API = "/api/v2/"
_READ: Final = frozenset({"GET", "POST"})
_WRITE: Final = frozenset({"POST"})
_PAGE: Final = frozenset({"GET", "HEAD"})

# Перегляд: нічого не міняє, тож і GET, і POST (qBittorrent 5 приймає обидва).
_VIEW: Final = (
    "app/version",
    "app/webapiVersion",
    "sync/maindata",
    "torrents/info",
    "torrents/properties",
    "torrents/categories",
    "torrents/tags",
    "transfer/info",
    "transfer/speedLimitsMode",
    "transfer/downloadLimit",
    "transfer/uploadLimit",
    "torrents/downloadLimit",
    "torrents/uploadLimit",
)
# Дії: лише POST. `pause`/`resume` — qBittorrent 4, `stop`/`start` — 5.
_ACT: Final = (
    "torrents/pause",
    "torrents/resume",
    "torrents/stop",
    "torrents/start",
    "transfer/setDownloadLimit",
    "transfer/setUploadLimit",
    "transfer/toggleSpeedLimitsMode",
    "torrents/setDownloadLimit",
    "torrents/setUploadLimit",
)
_API_METHODS: Final = {
    **{f"{_API}{name}": _READ for name in _VIEW},
    **{f"{_API}{name}": _WRITE for name in _ACT},
}
# Екран і його файли (назви звірено з вихідним кодом qBittorrent 4.6, 5.0 і master). Панелі черги вантажить сам екран:
# `views/transferlist|filters|properties*.html`; вікна швидкості — `downloadlimit|uploadlimit.html` (4.x, 5.0),
# `speedlimit.html` і `views/globalspeedlimits.html` (новіші). Решта `views/` (налаштування, плагіни пошуку, RSS, журнал) закрита.
_PAGES: Final = frozenset({"/", "/favicon.ico"})
_ASSET_DIRS: Final = ("/css/", "/scripts/", "/images/", "/lang/", "/icons/")
_VIEWS: Final = frozenset(
    {
        "/views/transferlist.html",
        "/views/filters.html",
        "/views/properties.html",
        "/views/propertiesToolbar.html",
        "/views/globalspeedlimits.html",
        "/downloadlimit.html",
        "/uploadlimit.html",
        "/speedlimit.html",
    }
)
_FORBIDDEN_IN_PATH: Final = ("..", "%", ";", "\\", "//", "\x00")


def _plain(path: str) -> bool:
    return (
        path.startswith("/")
        and path.isascii()
        and path.isprintable()
        and not any(mark in path for mark in _FORBIDDEN_IN_PATH)
        and "/./" not in f"{path}/"
    )


def is_allowed(method: str, target: str) -> bool:
    """Чи можна переслати запит браузера (метод і шлях із запитом) у qBittorrent."""
    path = target.partition("?")[0]
    if not _plain(path):
        return False
    if path in _API_METHODS:
        return method in _API_METHODS[path]
    if method not in _PAGE:
        return False
    return path in _PAGES or path in _VIEWS or path.startswith(_ASSET_DIRS)
