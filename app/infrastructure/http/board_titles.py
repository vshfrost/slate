"""`GET /board/titles`: стіна тайтлів частинами (`limit`, `offset`)."""

from typing import Annotated

from fastapi import APIRouter, FastAPI, Query
from pydantic import BaseModel

from application.board.wall import BuildWall, WallItem

DEFAULT_LIMIT = 48
MAX_LIMIT = 200


class WallItemBody(BaseModel):
    id: str
    title: str
    year: int | None
    poster: str | None  # мала копія постера slate; `None` — нема
    available: bool
    downloading: int | None  # відсоток; `None` — не скачується
    watched: bool


class WallBody(BaseModel):
    items: list[WallItemBody]
    total: int
    unavailable: list[str]  # `torrserver`, `qbittorrent`: джерела, що не відповіли


def _body(item: WallItem) -> WallItemBody:
    return WallItemBody(
        id=item.id,
        title=item.title,
        year=item.year,
        poster=item.poster,
        available=item.available,
        downloading=item.downloading,
        watched=item.watched,
    )


def install_board_titles(app: FastAPI, *, wall: BuildWall) -> None:
    router = APIRouter(tags=["board"])

    @router.get("/board/titles", response_model=WallBody)
    async def titles(
        limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> WallBody:
        page = await wall.execute(offset=offset, limit=limit)
        return WallBody(
            items=[_body(item) for item in page.items],
            total=page.total,
            unavailable=page.unavailable,
        )

    app.include_router(router)
