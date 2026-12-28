"""Лист очікування з борди: список, додавання за назвою, «Прибрати», «Ще чекаємо», роздачі знайденого, постер.

Знайдене в список не потрапляє: його показує стіна (`board_titles.py`). Помилки — тіло slate з `errors.py`.
"""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Query, Response
from pydantic import BaseModel, StrictBool, StrictInt, StrictStr

from application.board.author import BoardAuthor
from application.ports.media import TitleMatch
from application.ports.waitlist import WaitEntry
from application.waitlist import replies
from application.waitlist.desk import WaitDesk
from domain.identity.access import Action

DAY = 24 * 3600
POSTER = "/board/waitlist/{}/poster"


class WaitItemBody(BaseModel):
    id: str
    title: str
    year: int | None
    season: int | None  # лише серіал
    kind: Literal["movie", "tv"]
    poster: str | None  # адреса постера на slate; `None` — нема
    added_at: datetime


class WaitListBody(BaseModel):
    items: list[WaitItemBody]


class AddBody(BaseModel):
    query: StrictStr
    tmdb_id: StrictInt
    kind: Literal["movie", "tv"]


class RowBody(BaseModel):
    action: Literal["stream", "download"]


class ConditionsBody(BaseModel):
    version: StrictInt  # версія запису, яку бачила людина
    resolutions: list[StrictStr]
    ranges: list[StrictStr]
    sources: list[StrictStr]
    languages: list[StrictStr]
    auto_add: StrictBool
    season: StrictInt | None = None  # лише серіал; не вказано — сезон не змінюється


def _item(entry: WaitEntry) -> WaitItemBody:
    return WaitItemBody(
        id=entry.id.hex,
        title=entry.name,
        year=entry.year,
        season=entry.season,
        kind=entry.kind,
        poster=POSTER.format(entry.id.hex) if entry.poster else None,
        added_at=entry.added_at,
    )


def _work(match: TitleMatch) -> dict[str, Any]:
    return {
        "tmdb_id": match.tmdb_id,
        "kind": match.kind,
        "title": match.title,
        "year": match.year,
        "poster": match.poster,
    }


def install_board_waitlist(
    app: FastAPI, *, desk: WaitDesk, author: BoardAuthor
) -> None:
    router = APIRouter(prefix="/board/waitlist", tags=["board-waitlist"])

    @router.get("", response_model=WaitListBody)
    async def items() -> WaitListBody:
        return WaitListBody(items=[_item(entry) for entry in await desk.items()])

    @router.get("/proposal")
    async def proposal(query: Annotated[str, Query()]) -> dict[str, Any]:
        proposed = await desk.proposal(query)
        if proposed.problem:
            status = (
                "unknown"
                if proposed.problem == replies.UNKNOWN_WORK
                else "catalog_down"
            )
            return {"status": status, "message": proposed.problem}
        if proposed.sure is None:
            return {
                "status": "choose",
                "options": [_work(option) for option in proposed.options],
            }
        return {
            "status": "confirm",
            "work": _work(proposed.sure),
            "season": proposed.season,
        }

    @router.post("")
    async def add(body: AddBody) -> dict[str, Any]:
        user = await author.resolve()
        result = await desk.add(body.query, body.tmdb_id, body.kind, user.id)
        return {"status": result.status, "message": result.message or None}

    @router.put("/{entry_id}/conditions", response_model=WaitItemBody)
    async def conditions(entry_id: UUID, body: ConditionsBody) -> WaitItemBody:
        raise NotImplementedError

    @router.delete("/{entry_id}", status_code=204)
    async def remove(entry_id: UUID) -> Response:
        await desk.remove(entry_id)
        return Response(status_code=204)

    @router.post("/{entry_id}/keep", status_code=204)
    async def keep(entry_id: UUID) -> Response:
        await desk.keep(entry_id)
        return Response(status_code=204)

    @router.post("/{entry_id}/rows/{number}", status_code=202)
    async def order(entry_id: UUID, number: int, body: RowBody) -> dict[str, str]:
        user = await author.resolve()
        action = Action.WAIT_STREAM if body.action == "stream" else Action.WAIT_DOWNLOAD
        await desk.order(entry_id, number, action, user.id)
        return {"status": "adding"}

    @router.get("/{entry_id}/poster", response_class=Response)
    async def poster(entry_id: UUID) -> Response:
        return Response(
            content=await desk.poster(entry_id),
            media_type="image/jpeg",
            headers={"Cache-Control": f"public, max-age={DAY}"},
        )

    app.include_router(router)
