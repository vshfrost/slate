"""Доступ до Prowlarr з борди: `POST|PUT|DELETE /board/prowlarr/access`.

Натискання в кабінеті дає браузеру кукі `slate_prowlarr` (HttpOnly, SameSite=Strict): ключ доступу до проксі на окремому
порту (`prowlarr_proxy.py`). Кукі не залежить від порту, тож нова вкладка на порту проксі її шле. Борда подає сигнал
(`PUT`), поки вкладка Prowlarr відкрита, і закриває доступ (`DELETE`), коли її закрито. У відповідях ключів Prowlarr нема.
"""

from typing import Any

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from application.prowlarr_board.board import ProwlarrBoard, ProwlarrBoardError
from infrastructure.http.errors import error_response

COOKIE = "slate_prowlarr"
CLOSED = "Доступ до Prowlarr закрито. Відкрийте його з кабінету slate."
_STATUS = {
    "prowlarr_not_connected": 409,
    "prowlarr_login_refused": 502,
    "prowlarr_unavailable": 502,
}


def host_of(request: Request) -> str:
    host = request.url.hostname or "localhost"
    return f"[{host}]" if ":" in host else host


def install_board_prowlarr(app: FastAPI, *, board: ProwlarrBoard) -> None:
    router = APIRouter(prefix="/board/prowlarr", tags=["board-prowlarr"])

    @router.post("/access", response_model=None)
    async def open_access(request: Request) -> Any:
        try:
            token = await run_in_threadpool(board.open)
        except ProwlarrBoardError as error:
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
            return error_response(request, 404, "prowlarr_access_closed", CLOSED)
        return Response(status_code=204)

    @router.delete("/access", status_code=204)
    async def close_access(request: Request) -> Response:
        board.close(request.cookies.get(COOKIE, ""))
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, httponly=True, samesite="strict", path="/")
        return response

    app.include_router(router)
