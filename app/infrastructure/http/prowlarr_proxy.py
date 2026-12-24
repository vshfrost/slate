"""Проксі веб-інтерфейсу Prowlarr на окремому порту (docs/prowlarr-board.md).

Prowlarr віддає сторінки з кореня `/`, тож підшляху борди йому мало: потрібен свій порт. Пускає лише браузер із
ключем доступу з борди (`board_prowlarr.py`); решті — 403. Сам Prowlarr слухає лише 127.0.0.1.
Тіла запитів і відповідей не змінюються; кукі й Authorization браузера не йдуть до Prowlarr, кукі Prowlarr не йдуть
до браузера. Адреси запитів у журнал не пишуться: у них може бути ключ API.
"""

import asyncio
import contextlib
import logging
import socket
from collections.abc import AsyncIterator, Collection, Iterator
from typing import Any

import uvicorn
from fastapi.concurrency import run_in_threadpool
from starlette.applications import Starlette
from starlette.background import BackgroundTask
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response, StreamingResponse
from starlette.routing import Route
from starlette.types import ASGIApp

from application.prowlarr_board.board import ProwlarrBoard, ProwlarrBoardError
from infrastructure.http.board_prowlarr import CLOSED, COOKIE
from infrastructure.http.correlation import CorrelationIdMiddleware
from infrastructure.http.lan_guard import LanGuard

logger = logging.getLogger(__name__)

NO_WEBSOCKET = (
    "WebSocket через slate не потрібен: Prowlarr сам переходить на звичайні запити."
)
NOT_RETURNED = frozenset(
    {"set-cookie", "connection", "keep-alive", "transfer-encoding", "upgrade"}
)
ALL_METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]


def text_response(status: int, text: str) -> Response:
    return PlainTextResponse(text, status_code=status)


def request_target(request: Request) -> str:
    """Шлях і рядок запиту так, як їх надіслав браузер (без повторного кодування)."""
    path = request.scope.get("raw_path")
    target = path.decode("latin-1") if path else request.url.path
    query = request.scope["query_string"].decode("latin-1")
    return f"{target}?{query}" if query else target


def closing(body: Iterator[bytes], close: Any) -> Iterator[bytes]:
    try:
        yield from body
    finally:
        close()


def create_prowlarr_proxy(
    board: ProwlarrBoard, *, allowed_hosts: Collection[str]
) -> Starlette:
    async def handle(request: Request) -> Response:
        if not board.allows(request.cookies.get(COOKIE)):
            return text_response(403, CLOSED)
        if "upgrade" in request.headers:
            return text_response(400, NO_WEBSOCKET)
        headers = [
            (name.decode("latin-1"), value.decode("latin-1"))
            for name, value in request.scope["headers"]
        ]
        try:
            upstream = await run_in_threadpool(
                board.forward,
                request.method,
                request_target(request),
                headers,
                await request.body(),
            )
        except ProwlarrBoardError as error:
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


class InnerServer(uvicorn.Server):
    """Другий сервер у процесі slate: сигнали зупинки ловить лише перший."""

    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield


@contextlib.asynccontextmanager
async def serve_prowlarr_proxy(
    app: ASGIApp, *, host: str, port: int, name: str = "Prowlarr"
) -> AsyncIterator[None]:
    """Слухає порт проксі, поки живе slate. Порт зайнятий — slate працює далі, лише без `name` з борди."""
    sock = socket.socket(
        socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM
    )
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind((host, port))
    except OSError as error:
        sock.close()
        logger.warning(
            "%s з борди недоступний: порт %s не вдалося зайняти (%s)",
            name,
            port,
            error.strerror,
        )
        yield
        return
    # Журнал доступу вимкнено: у адресах запитів браузера до Prowlarr може бути його ключ API.
    config = uvicorn.Config(
        app, log_level="warning", access_log=False, lifespan="off", ws="none"
    )
    server = InnerServer(config)
    task = asyncio.create_task(server.serve(sockets=[sock]))
    try:
        yield
    finally:
        server.should_exit = True
        await task
        sock.close()
