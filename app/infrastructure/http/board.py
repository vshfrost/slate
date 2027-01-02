"""Віддача зібраної борди (web/): сторінка на адресах борди й статичні файли.

Борда — односторінковий застосунок: оновлення сторінки на `/title/<id>` має отримати той самий `index.html`.
Тому адреси борди перелічено явно, а не «все невідоме → index.html»: невідомий шлях лишається 404 у єдиному
форматі помилок. Вхід не потрібен; `Host` перевіряє `LanGuard` для всього API разом.
"""

from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException
from fastapi.responses import FileResponse, Response

# Файли з хешем у назві не змінюються; сторінку браузер перевіряє щоразу, щоб побачити нову версію.
_IMMUTABLE = "public, max-age=31536000, immutable"
_REVALIDATE = "no-cache"
_STATIC_DIRS = ("assets", "fonts")


def board_router(directory: Path) -> APIRouter:
    root = directory.resolve()
    router = APIRouter(include_in_schema=False)

    def page() -> FileResponse:
        return FileResponse(root / "index.html", headers={"Cache-Control": _REVALIDATE})

    for path in (
        "/",
        "/add",
        "/wait",
        "/account",
        "/settings/languages",
        "/settings/quality",
        "/settings/limits",
        "/settings/schedule",
        "/settings/trackers",
        "/settings/services",
        "/settings/status",
        "/settings/accounts",
        "/title/{title_id}",
        "/search",
        "/search/{search_id}",
    ):
        router.add_api_route(path, page, methods=["GET", "HEAD"])

    def static(folder: str) -> Callable[[str], Response]:
        def serve(path: str) -> Response:
            base = (root / folder).resolve()
            target = (base / path).resolve()
            if not target.is_relative_to(base) or not target.is_file():
                raise HTTPException(status_code=404)
            return FileResponse(target, headers={"Cache-Control": _IMMUTABLE})

        return serve

    for folder in _STATIC_DIRS:
        router.add_api_route(
            f"/{folder}/{{path:path}}", static(folder), methods=["GET", "HEAD"]
        )
    return router


def install_board(app: FastAPI, directory: Path) -> None:
    app.include_router(board_router(directory))
