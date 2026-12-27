"""Кабінет борди: `GET /board/account`, лише читання.

У відповіді нема токенів, ключів і паролів (кожне поле названо явно) та адреси самої борди.
Посилання на сервіси ведуть на ту адресу, за якою людина відкрила slate, і порт сервісу.
"""

from collections.abc import Mapping
from typing import Any

from fastapi import APIRouter, FastAPI, Request

from application.account.desk import LABELS, AccountDesk, AccountView
from application.prowlarr_board.board import COMMAND
from application.qbittorrent_board.board import COMMAND as QBITTORRENT_COMMAND

SERVICES = (
    (
        "jellyfin",
        "Jellyfin",
        "Дивитися фільми та серіали, вибирати озвучення й субтитри.",
    ),
    (
        "torrserver",
        "TorrServer",
        "Перевіряти активні стріми й підготовку відео до перегляду.",
    ),
)


def _services(request: Request, ports: Mapping[str, int]) -> list[dict[str, str]]:
    host = request.url.hostname or "localhost"
    if ":" in host:
        host = f"[{host}]"
    return [
        {
            "id": key,
            "name": name,
            "description": description,
            "url": f"http://{host}:{ports[key]}",
        }
        for key, name, description in SERVICES
    ]


def _prowlarr(connected: bool) -> dict[str, Any]:
    """Кнопка Prowlarr: без логіна slate чи порту проксі її нема, а є команда, що покаже вхід у Prowlarr."""
    return {"available": connected, "command": None if connected else COMMAND}


def _qbittorrent(connected: bool) -> dict[str, Any]:
    """Кнопка qBittorrent: без пароля slate чи порту проксі її нема, а є команда майстра."""
    return {
        "available": connected,
        "command": None if connected else QBITTORRENT_COMMAND,
    }


def _body(
    view: AccountView,
    services: list[dict[str, str]],
    prowlarr: dict[str, Any],
    qbittorrent: dict[str, Any],
) -> dict[str, Any]:
    telegram, shown = view.telegram, view.settings
    return {
        "version": view.version,
        "services": services,
        "prowlarr": prowlarr,
        "qbittorrent": qbittorrent,
        "disk": None
        if view.disk is None
        else {
            "used_bytes": view.disk.used_bytes,
            "limit_bytes": view.disk.limit_bytes,
            "free_bytes": view.disk.free_bytes,
            "available_bytes": view.disk.available_bytes,
        },
        "telegram": {
            "connected": telegram.connected,
            "group": telegram.group,
            "bot": None
            if telegram.bot_username is None
            else {"name": telegram.bot_name, "username": telegram.bot_username},
            "command": telegram.command,
        },
        "settings": {
            "disabled_trackers": sorted(shown.disabled_trackers),
            "wait_times": [f"{at:%H:%M}" for at in shown.wait_times],
            "series_times": [f"{at:%H:%M}" for at in shown.series_times],
            "timezone": shown.timezone,
            "remux": shown.remux,
            "remux_dv": shown.remux_dv,
            "download_limit_gb": shown.download_limit_gb,
            "tv_dolby_vision": shown.tv_dolby_vision,
            "tv_max_mbps": shown.tv_max_mbps,
            "languages": list(shown.languages),
            "min_quality": shown.min_quality,
            "screeners": shown.screeners,
        },
        "statuses": [
            {
                "id": status.id,
                "name": status.name,
                "state": status.state,
                "label": LABELS[status.state],
                "advice": status.advice,
            }
            for status in view.statuses
        ],
        "next_checks": {
            "waitlist": view.next_wait.isoformat(),
            "series": view.next_series.isoformat(),
        },
        "problems": [
            {"service": problem.service, "text": problem.text}
            for problem in view.problems
        ],
    }


def install_board_account(
    app: FastAPI,
    *,
    desk: AccountDesk,
    ports: Mapping[str, int],
    prowlarr_connected: bool,
    qbittorrent_connected: bool,
) -> None:
    """`ports` — порт кожного сервісу з `SERVICES` за його id; `*_connected` — чи працюють кнопки Prowlarr і qBittorrent."""
    router = APIRouter(prefix="/board/account", tags=["board-account"])

    @router.get("")
    async def show(request: Request) -> dict[str, Any]:
        return _body(
            await desk.view(),
            _services(request, ports),
            _prowlarr(prowlarr_connected),
            _qbittorrent(qbittorrent_connected),
        )

    app.include_router(router)
