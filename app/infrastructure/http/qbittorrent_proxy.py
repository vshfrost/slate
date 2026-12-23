"""Проксі веб-інтерфейсу qBittorrent на окремому порту (docs/qbittorrent-board.md).

Той самий устрій, що в проксі Prowlarr (`prowlarr_proxy.py`): пускає лише браузер із ключем доступу з борди
(`board_qbittorrent.py`), решті — 403; кукі й Authorization браузера не йдуть до qBittorrent, кукі qBittorrent не йдуть до
браузера; тіла не міняються. Додатково перевіряє кожен запит за переліком `application/qbittorrent_board/policy.py`:
борда без входу, тож з усього qBittorrent вона пускає лише чергу, паузу, продовження й обмеження швидкості. Перелік
перевіряється до того, як slate входить у qBittorrent, тож заборонений запит до qBittorrent не доходить зовсім.
"""

from collections.abc import Collection

from fastapi.concurrency import run_in_threadpool
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import Response, StreamingResponse
from starlette.routing import Route

from application.qbittorrent_board.board import QBittorrentBoard, QBittorrentBoardError
from application.qbittorrent_board.policy import is_allowed
from infrastructure.http.board_qbittorrent import CLOSED, COOKIE
from infrastructure.http.correlation import CorrelationIdMiddleware
from infrastructure.http.lan_guard import LanGuard
from infrastructure.http.prowlarr_proxy import (
    ALL_METHODS,
    NOT_RETURNED,
    closing,
    request_target,
    text_response,
)

NO_WEBSOCKET = "WebSocket через slate не потрібен: qBittorrent працює й без нього."
DENIED = (
    "slate не пускає цю дію в qBittorrent з борди: тут можна лише дивитися чергу, "
    "ставити на паузу, продовжувати й обмежувати швидкість."
)


def create_qbittorrent_proxy(
    board: QBittorrentBoard, *, allowed_hosts: Collection[str]
) -> Starlette:
    async def handle(request: Request) -> Response:
        if not board.allows(request.cookies.get(COOKIE)):
            return text_response(403, CLOSED)
        if "upgrade" in request.headers:
            return text_response(400, NO_WEBSOCKET)
        target = request_target(request)
        if not is_allowed(request.method, target):
            return text_response(403, DENIED)
        headers = [
            (name.decode("latin-1"), value.decode("latin-1"))
            for name, value in request.scope["headers"]
        ]
        try:
            upstream = await run_in_threadpool(
                board.forward, request.method, target, headers, await request.body()
            )
        except QBittorrentBoardError as error:
            return text_response(502, error.text)
        shown = {
            name: value
            for name, value in upstream.headers
            if name.lower() not in NOT_RETURNED
        }
        return StreamingResponse(
            closing(upstream.body, upstream.close),
            status_code=upstream.status,
            headers=shown,
            background=BackgroundTask(upstream.close),
        )

    middleware = [
        Middleware(LanGuard, allowed_hosts=allowed_hosts),
        Middleware(CorrelationIdMiddleware),
    ]
    return Starlette(
        routes=[Route("/{path:path}", handle, methods=ALL_METHODS)],
        middleware=middleware[::-1],
    )
