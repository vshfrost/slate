"""Дзвіночок борди: `GET /board/notifications`, `POST /board/notifications/read`, `DELETE /board/notifications/<id>`.

Список — найновіші першими, не старші за 30 днів; `unread` — скільки з них нові. `POST …/read` читає все (прочитане
спільне для всіх). `DELETE` прибирає одне сповіщення з дзвіночка: `404`, якщо його нема. Куди веде сповіщення — `link`.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Response
from pydantic import BaseModel

from application.board.notices import BoardNotices, Notice, NoticeLink


class LinkBody(BaseModel):
    kind: Literal["title", "search", "wait"]
    id: str  # лист очікування id не має: порожньо


class NoticeBody(BaseModel):
    id: str
    kind: str
    title: str
    text: str
    at: datetime
    unread: bool
    link: LinkBody | None


class NoticesBody(BaseModel):
    unread: int
    items: list[NoticeBody]


def _link(link: NoticeLink | None) -> LinkBody | None:
    return None if link is None else LinkBody(kind=link.kind, id=link.id)


def _item(notice: Notice) -> NoticeBody:
    return NoticeBody(
        id=notice.id.hex,
        kind=notice.kind.value,
        title=notice.title,
        text=notice.text,
        at=notice.at,
        unread=notice.unread,
        link=_link(notice.link),
    )


def install_board_notifications(app: FastAPI, *, notices: BoardNotices) -> None:
    router = APIRouter(tags=["board"])

    @router.get("/board/notifications", response_model=NoticesBody)
    async def list_notifications() -> NoticesBody:
        found = await notices.list()
        return NoticesBody(unread=found.unread, items=[_item(n) for n in found.items])

    @router.post("/board/notifications/read", status_code=204)
    async def read_notifications() -> Response:
        await notices.read()
        return Response(status_code=204)

    @router.delete("/board/notifications/{notice_id}", status_code=204)
    async def dismiss_notification(notice_id: UUID) -> Response:
        await notices.dismiss(notice_id)
        return Response(status_code=204)

    app.include_router(router)
