"""Кабінет борди: `GET /board/account`, лише читання.

У відповіді нема токенів, ключів і паролів (кожне поле названо явно) та адреси самої борди.
Посилання на сервіси ведуть на ту адресу, за якою людина відкрила slate, і порт сервісу.
"""

from typing import Any

from fastapi import APIRouter, FastAPI, Request

from application.account.desk import AccountDesk, AccountView
from bootstrap.settings import Settings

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


def _services(request: Request, settings: Settings) -> list[dict[str, str]]:
    host = request.url.hostname or "localhost"
    if ":" in host:
        host = f"[{host}]"
    ports = {
        "jellyfin": settings.jellyfin_url.port,
        "torrserver": settings.torrserver_url.port,
    }
    return [
        {
            "id": key,
            "name": name,
            "description": description,
            "url": f"http://{host}:{ports[key]}",
        }
        for key, name, description in SERVICES
    ]


def _body(view: AccountView, services: list[dict[str, str]]) -> dict[str, Any]:
    telegram, shown = view.telegram, view.settings
    return {
        "version": view.version,
        "services": services,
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
        },
        "problems": [
            {"service": problem.service, "text": problem.text}
            for problem in view.problems
        ],
    }


def install_board_account(
    app: FastAPI, *, desk: AccountDesk, settings: Settings
) -> None:
    router = APIRouter(prefix="/board/account", tags=["board-account"])

    @router.get("")
    async def show(request: Request) -> dict[str, Any]:
        return _body(await desk.view(), _services(request, settings))

    app.include_router(router)
