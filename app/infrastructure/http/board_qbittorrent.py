"""Доступ до qBittorrent з борди: `POST|PUT|DELETE /board/qbittorrent/access`.

Так само, як для Prowlarr (`board_prowlarr.py`): натискання в кабінеті дає браузеру кукі `slate_qbittorrent` (HttpOnly,
SameSite=Strict) — ключ доступу до проксі на окремому порту (`qbittorrent_proxy.py`). Борда подає сигнал (`PUT`), поки
вкладка qBittorrent відкрита, і закриває доступ (`DELETE`), коли її закрито. У відповідях пароля й сесії qBittorrent нема.
"""

from typing import Any

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from application.qbittorrent_board.board import QBittorrentBoard, QBittorrentBoardError
from infrastructure.http.board_prowlarr import host_of
from infrastructure.http.errors import error_response

COOKIE = "slate_qbittorrent"
CLOSED = "Доступ до qBittorrent закрито. Відкрийте його з кабінету slate."
_STATUS = {
    "qbittorrent_not_connected": 409,
    "qbittorrent_login_refused": 502,
    "qbittorrent_unavailable": 502,
}


def install_board_qbittorrent(app: FastAPI, *, board: QBittorrentBoard) -> None:
    router = APIRouter(prefix="/board/qbittorrent", tags=["board-qbittorrent"])

    @router.post("/access", response_model=None)
    async def open_access(request: Request) -> Any:
        try:
            token = await run_in_threadpool(board.open)
        except QBittorrentBoardError as error:
            return error_response(
                request, _STATUS.get(error.code, 502), error.code, error.text
            )
        response = JSONResponse(
            {"url": f"http://{host_of(request)}:{board.proxy_port}/"}
        )
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/")
        return response

    @router.put("/access", status_code=204, response_model=None)
    async def keep_access(request: Request) -> Any:
        if not board.keep(request.cookies.get(COOKIE, "")):
            return error_response(request, 404, "qbittorrent_access_closed", CLOSED)
        return Response(status_code=204)

    @router.delete("/access", status_code=204)
    async def close_access(request: Request) -> Response:
        board.close(request.cookies.get(COOKIE, ""))
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, httponly=True, samesite="strict", path="/")
        return response

    app.include_router(router)
