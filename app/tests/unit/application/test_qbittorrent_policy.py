"""Що борда пускає в qBittorrent: чергу, паузу, продовження й обмеження швидкості; решта — відмова."""

import pytest

from application.qbittorrent_board.policy import is_allowed

ALLOWED = [
    # екран і його файли
    ("GET", "/"),
    ("GET", "/scripts/client.js"),
    ("GET", "/css/style.css"),
    ("GET", "/images/qbittorrent32.png"),
    ("GET", "/views/transferlist.html?v=1"),
    ("GET", "/views/filters.html"),
    ("GET", "/views/properties.html"),
    ("GET", "/views/propertiesToolbar.html"),
    ("GET", "/downloadlimit.html"),
    ("GET", "/uploadlimit.html"),
    ("GET", "/speedlimit.html"),
    ("GET", "/views/globalspeedlimits.html"),
    # перегляд черги
    ("GET", "/api/v2/sync/maindata?rid=0"),
    ("GET", "/api/v2/torrents/info?filter=all&sort=name"),
    ("POST", "/api/v2/torrents/info"),
    ("GET", "/api/v2/transfer/info"),
    ("GET", "/api/v2/app/version"),
    ("GET", "/api/v2/app/webapiVersion"),
    # пауза й продовження (4.x і 5.x)
    ("POST", "/api/v2/torrents/pause"),
    ("POST", "/api/v2/torrents/resume"),
    ("POST", "/api/v2/torrents/stop"),
    ("POST", "/api/v2/torrents/start"),
    # обмеження швидкості
    ("GET", "/api/v2/transfer/downloadLimit"),
    ("GET", "/api/v2/transfer/uploadLimit"),
    ("GET", "/api/v2/transfer/speedLimitsMode"),
    ("POST", "/api/v2/transfer/setDownloadLimit"),
    ("POST", "/api/v2/transfer/setUploadLimit"),
    ("POST", "/api/v2/transfer/toggleSpeedLimitsMode"),
    ("POST", "/api/v2/torrents/downloadLimit"),
    ("POST", "/api/v2/torrents/uploadLimit"),
    ("POST", "/api/v2/torrents/setDownloadLimit"),
    ("POST", "/api/v2/torrents/setUploadLimit"),
]

DENIED = [
    # налаштування: екран і прямі запити
    ("GET", "/views/preferences.html"),
    ("GET", "/views/downloadlimit.html"),
    ("GET", "/views/uploadlimit.html"),
    ("GET", "/views/log.html"),
    ("GET", "/views/rss.html"),
    ("GET", "/api/v2/app/preferences"),
    ("POST", "/api/v2/app/setPreferences"),
    ("POST", "/api/v2/app/setCookies"),
    ("POST", "/api/v2/app/shutdown"),
    # плагіни пошуку й сам пошук
    ("POST", "/api/v2/search/installPlugin"),
    ("POST", "/api/v2/search/updatePlugins"),
    ("POST", "/api/v2/search/enablePlugin"),
    ("POST", "/api/v2/search/uninstallPlugin"),
    ("POST", "/api/v2/search/start"),
    ("GET", "/api/v2/search/plugins"),
    ("GET", "/views/searchplugins.html"),
    # торенти: додавання, видалення, переміщення
    ("POST", "/api/v2/torrents/add"),
    ("POST", "/api/v2/torrents/delete"),
    ("POST", "/api/v2/torrents/setLocation"),
    ("POST", "/api/v2/torrents/rename"),
    ("POST", "/api/v2/torrents/setCategory"),
    ("POST", "/api/v2/torrents/topPrio"),
    ("POST", "/api/v2/torrents/recheck"),
    # RSS, журнал, вхід і вихід
    ("GET", "/api/v2/rss/items"),
    ("GET", "/api/v2/log/main"),
    ("POST", "/api/v2/auth/login"),
    ("POST", "/api/v2/auth/logout"),
    # метод не той: дія з пропущеної пари
    ("GET", "/api/v2/torrents/pause"),
    ("GET", "/api/v2/transfer/setDownloadLimit"),
    ("PUT", "/api/v2/torrents/pause"),
    ("DELETE", "/api/v2/torrents/info"),
    ("POST", "/scripts/client.js"),
    ("POST", "/"),
    # обхідні шляхи
    ("GET", "/css/../api/v2/app/setPreferences"),
    ("GET", "/api/v2/torrents/info/../add"),
    ("POST", "/api/v2/torrents/pause/../add"),
    ("POST", "/api/v2/%73earch/start"),
    ("GET", "/views/%70references.html"),
    ("POST", "//api/v2/app/setPreferences"),
    ("POST", "/api/v2/app/setPreferences/"),
    ("POST", "/api/v2/./app/setPreferences"),
    ("POST", "/API/V2/app/setPreferences"),
    ("POST", "/api/v2/app/setPreferences;x"),
    ("POST", "/api\\v2/app/setPreferences"),
    ("POST", "/api/v2/torrents/pause%2F..%2Fadd"),
    ("GET", "/scripts/\x00/../../views/preferences.html"),
    ("GET", "http://evil.example/api/v2/app/preferences"),
    ("GET", "*"),
    ("GET", ""),
]


@pytest.mark.parametrize(("method", "target"), ALLOWED)
def test_listed_action_is_allowed(method: str, target: str) -> None:
    assert is_allowed(method, target)


@pytest.mark.parametrize(("method", "target"), DENIED)
def test_everything_else_is_denied(method: str, target: str) -> None:
    assert not is_allowed(method, target)


def test_query_does_not_change_the_decision() -> None:
    assert not is_allowed("POST", "/api/v2/app/setPreferences?x=/api/v2/torrents/pause")
    assert is_allowed("POST", "/api/v2/torrents/pause?x=/../add")
