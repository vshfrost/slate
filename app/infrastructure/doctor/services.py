"""Запити `slate doctor` до сервісів: лише читання. Помилки — без адрес, ключів і паролів."""

import json
import urllib.parse
import urllib.request
from collections.abc import Callable
from http import HTTPStatus
from typing import Any

from application.ports.doctor import (
    BotStanding,
    DownloadUsage,
    NotAdmin,
    ProbeFailed,
    Rejected,
)
from domain.releases.ownership import DOWNLOAD_CATEGORY
from infrastructure.doctor.http import Answer, call

Urlopen = Callable[..., Any]

_SERVER_ERROR = 500
_CLIENT = 'MediaBrowser Client="slate", Device="slate doctor", DeviceId="slate-doctor", Version="1"'
_TVMAZE_PROBE = "/lookup/shows?imdb=tt0944947"
_WIKIDATA_PROBE = {"query": "ASK {}", "format": "json"}
_WIKIDATA_AGENT = "slate/1 (https://github.com/vshfrost/slate)"
_TELEGRAM = "https://api.telegram.org"
_ADMIN_STATUSES = ("creator", "administrator")
_MEMBER_STATUSES = ("member", *_ADMIN_STATUSES)


def _json(answer: Answer, what: str) -> Any:
    try:
        return json.loads(answer.body)
    except ValueError:
        raise ProbeFailed(f"{what} відповів не JSON") from None


def _expect_ok(answer: Answer, what: str) -> None:
    if answer.status != HTTPStatus.OK:
        raise ProbeFailed(f"{what} відповів HTTP {answer.status}")


class QBittorrentUsage:
    def __init__(self, urlopen: Urlopen) -> None:
        self._urlopen = urlopen

    def usage(self, url: str, user: str, password: str) -> DownloadUsage:
        base = url.rstrip("/")
        form = urllib.parse.urlencode({"username": user, "password": password})
        login = call(
            self._urlopen,
            urllib.request.Request(  # noqa: S310 — адреса з налаштувань
                f"{base}/api/v2/auth/login",
                data=form.encode(),
                headers={"Referer": base},
            ),
        )
        _expect_ok(login, "qBittorrent")
        cookie = str(login.headers.get("Set-Cookie", "")).partition(";")[0]
        if login.body.strip() != b"Ok." or not cookie:
            raise Rejected("qBittorrent не прийняв логін і пароль")
        state = self._get(base, "/api/v2/sync/maindata?rid=0", cookie)
        category = urllib.parse.urlencode({"category": DOWNLOAD_CATEGORY})
        torrents = self._get(base, f"/api/v2/torrents/info?{category}", cookie)
        free = (state.get("server_state") or {}).get("free_space_on_disk")
        if not isinstance(torrents, list):
            raise ProbeFailed("qBittorrent відповів не списком торентів")
        used = sum(
            size
            for item in torrents
            if isinstance(item, dict)
            and isinstance(size := item.get("size"), int)
            and size > 0
        )
        return DownloadUsage(
            free if isinstance(free, int) and free >= 0 else None, used
        )

    def _get(self, base: str, path: str, cookie: str) -> Any:
        answer = call(
            self._urlopen,
            urllib.request.Request(  # noqa: S310 — адреса з налаштувань
                f"{base}{path}", headers={"Cookie": cookie, "Referer": base}
            ),
        )
        _expect_ok(answer, "qBittorrent")
        found = _json(answer, "qBittorrent")
        return found if found is not None else {}


class ProwlarrIndexers:
    def __init__(self, urlopen: Urlopen) -> None:
        self._urlopen = urlopen

    def enabled_indexers(self, url: str, key: str) -> int:
        answer = call(
            self._urlopen,
            urllib.request.Request(  # noqa: S310 — адреса з налаштувань
                f"{url.rstrip('/')}/api/v1/indexer", headers={"X-Api-Key": key}
            ),
        )
        if answer.status == HTTPStatus.UNAUTHORIZED:
            raise Rejected("Prowlarr не прийняв ключ")
        _expect_ok(answer, "Prowlarr")
        indexers = _json(answer, "Prowlarr")
        if not isinstance(indexers, list):
            raise ProbeFailed("Prowlarr відповів не списком індексаторів")
        return sum(
            1 for item in indexers if isinstance(item, dict) and item.get("enable")
        )


class JellyfinLibraries:
    def __init__(self, urlopen: Urlopen) -> None:
        self._urlopen = urlopen

    def library_names(self, url: str, key: str) -> set[str]:
        # Список бібліотек Jellyfin віддає лише адміну: 401 — ключ невідомий, 403 — не адмін.
        answer = call(
            self._urlopen,
            urllib.request.Request(  # noqa: S310 — адреса з налаштувань
                f"{url.rstrip('/')}/Library/VirtualFolders",
                headers={"Authorization": f'{_CLIENT}, Token="{key}"'},
            ),
        )
        if answer.status == HTTPStatus.UNAUTHORIZED:
            raise Rejected("ключ Jellyfin недійсний")
        if answer.status == HTTPStatus.FORBIDDEN:
            raise NotAdmin("ключ Jellyfin без прав адміна")
        _expect_ok(answer, "Jellyfin")
        folders = _json(answer, "Jellyfin")
        if not isinstance(folders, list):
            raise ProbeFailed("Jellyfin відповів не списком бібліотек")
        return {
            str(folder["Name"])
            for folder in folders
            if isinstance(folder, dict) and "Name" in folder
        }


class WebInternet:
    """Сервіси відповіли будь-чим, крім збою сервера, — інтернет є."""

    def __init__(self, urlopen: Urlopen) -> None:
        self._urlopen = urlopen

    def tvmaze(self, base_url: str) -> None:
        address = f"{base_url.rstrip('/')}{_TVMAZE_PROBE}"
        self._reachable(urllib.request.Request(address))  # noqa: S310 — адреса з налаштувань

    def wikidata(self, base_url: str) -> None:
        query = urllib.parse.urlencode(_WIKIDATA_PROBE)
        self._reachable(
            urllib.request.Request(  # noqa: S310 — адреса з налаштувань
                f"{base_url}?{query}",
                headers={
                    "User-Agent": _WIKIDATA_AGENT,
                    "Accept": "application/sparql-results+json",
                },
            )
        )

    def _reachable(self, request: urllib.request.Request) -> None:
        answer = call(self._urlopen, request)
        if answer.status >= _SERVER_ERROR:
            raise ProbeFailed(f"сервіс відповів HTTP {answer.status}")


class TelegramBotProbe:
    """`getMe` і `getChatMember`. Не `getUpdates`: він забрав би повідомлення в запущеного `slate-telegram`."""

    def __init__(self, urlopen: Urlopen) -> None:
        self._urlopen = urlopen

    def standing(self, token: str, chat_id: str) -> BotStanding | None:
        me = self._post(token, "getMe", {})
        if me.status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.NOT_FOUND):
            return None
        _expect_ok(me, "Telegram")
        bot = _json(me, "Telegram").get("result")
        if not isinstance(bot, dict) or not isinstance(bot.get("id"), int):
            raise ProbeFailed("Telegram відповів без даних бота")
        member = self._post(
            token, "getChatMember", {"chat_id": chat_id, "user_id": bot["id"]}
        )
        in_group, is_admin = False, False
        # 400 — групи нема або бот про неї не знає, 403 — бота вилучили.
        if member.status == HTTPStatus.OK:
            result = _json(member, "Telegram").get("result")
            status = result.get("status") if isinstance(result, dict) else None
            is_admin = status in _ADMIN_STATUSES
            in_group = status in _MEMBER_STATUSES or (
                status == "restricted" and bool(result.get("is_member"))
            )
        elif member.status not in (HTTPStatus.BAD_REQUEST, HTTPStatus.FORBIDDEN):
            raise ProbeFailed(f"Telegram відповів HTTP {member.status}")
        return BotStanding(
            username=str(bot.get("username") or ""),
            in_group=in_group,
            is_admin=is_admin,
            sees_group_messages=bool(bot.get("can_read_all_group_messages")),
        )

    def _post(self, token: str, method: str, body: dict[str, Any]) -> Answer:
        return call(
            self._urlopen,
            urllib.request.Request(  # noqa: S310 — адреса стала: https
                f"{_TELEGRAM}/bot{token}/{method}",
                data=json.dumps(body).encode(),
                method="POST",
                headers={"Content-Type": "application/json"},
            ),
        )
