"""Дзвіночок борди: `GET /board/notifications`, `POST /board/notifications/read`, `DELETE /board/notifications/<id>`.

Список — найновіші першими, не старші за 30 днів; `unread` — скільки з них нові. `POST …/read` читає все (прочитане
спільне для всіх). `DELETE` прибирає одне сповіщення з дзвіночка: `404`, якщо його нема. Куди веде сповіщення — `link`.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Response
from pydantic import BaseModel

from application.board.notice_actions import NoticeActions
from application.board.notices import BoardNotices, Notice, NoticeLink


class LinkBody(BaseModel):
    kind: Literal["title", "search", "wait"]
    id: str  # лист очікування id не має: порожньо
    season: int | None  # сезон, який відкрити
    release: str | None  # версія (hash), яку відкрити; `null` — не задано чи прибрана


class ActionBody(BaseModel):
    action: str  # add, keep, follow, stop, retry, conditions
    label: str


class AnswerBody(BaseModel):
    status: Literal["done", "resolved", "stale", "info"]
    text: str


class NoticeBody(BaseModel):
    id: str
    kind: str
    title: str
    text: str
    at: datetime
    unread: bool
    link: LinkBody | None
    actions: list[ActionBody]  # що можна зробити; закрите питання — порожньо
    resolved: str | None  # чим закрито питання
    season: int | None  # сезон нових серій
    episodes: list[int]  # номери нових серій за зростанням; `[]` — не про серії
    poster: str | None  # постер тайтла; `null` — нема


class NoticesBody(BaseModel):
    unread: int
    items: list[NoticeBody]


def _link(link: NoticeLink | None) -> LinkBody | None:
    return (
        None
        if link is None
        else LinkBody(
            kind=link.kind, id=link.id, season=link.season, release=link.release
        )
    )


def _item(notice: Notice) -> NoticeBody:
    return NoticeBody(
        id=notice.id.hex,
        kind=notice.kind.value,
        title=notice.title,
        text=notice.text,
        at=notice.at,
        unread=notice.unread,
        link=_link(notice.link),
        actions=[ActionBody(action=a.action, label=a.label) for a in notice.actions],
        resolved=notice.resolved,
        season=notice.season,
        episodes=notice.episodes,
        poster=notice.poster,
    )


def install_board_notifications(
    app: FastAPI, *, notices: BoardNotices, actions: NoticeActions
) -> None:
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

    @router.post(
        "/board/notifications/{notice_id}/actions/{action}", response_model=AnswerBody
    )
    async def press(notice_id: UUID, action: str) -> AnswerBody:
        outcome = await actions.press(notice_id, action)
        return AnswerBody(status=outcome.status, text=outcome.text)

    app.include_router(router)
