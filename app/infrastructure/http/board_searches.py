"""Пошук у мережі з борди: запуск, стан, дії з рядком і «Чекати».

У відповідях нема лінків на завантаження, ключів трекерів і hash; назва трекера й безпечна адреса сторінки роздачі є. Помилки — тіло slate з `errors.py`.
"""

from dataclasses import asdict
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StrictBool, StrictInt, StrictStr

from application.board.author import BoardAuthor
from application.ports.media import TitleMatch
from application.search.board_view import ON_TV, SearchView
from application.search.desk import Confirmed, SearchDesk
from application.search.selection import Selection
from application.waitlist import replies as wait_replies
from domain.identity.access import Action


class StartBody(BaseModel):
    """Без `tmdb_id` і `kind` пошук лише за текстом; з ними — за вибраним тайтлом (сезон лише серіалу)."""

    query: StrictStr
    tmdb_id: StrictInt | None = None
    kind: Literal["movie", "tv"] | None = None
    season: StrictInt | None = None


class RowBody(BaseModel):
    action: Literal["stream", "download"]
    confirmed: StrictBool = False
    replace_confirmed: StrictBool = False


class WaitBody(BaseModel):
    tmdb_id: StrictInt
    kind: Literal["movie", "tv"]


def _work(match: TitleMatch) -> dict[str, Any]:
    return {
        "tmdb_id": match.tmdb_id,
        "kind": match.kind,
        "title": match.title,
        "year": match.year,
        "poster": match.poster,
    }


def search_body(view: SearchView) -> dict[str, Any]:
    body = asdict(view)
    body["notes"] = list(view.notes)
    body["on_tv"] = {"hint": ON_TV} if view.on_tv else None
    return body


def install_board_searches(
    app: FastAPI, *, desk: SearchDesk, author: BoardAuthor
) -> None:
    router = APIRouter(prefix="/board/searches", tags=["board-searches"])

    @router.post("", status_code=202)
    async def start(body: StartBody) -> dict[str, str]:
        user = await author.resolve()
        selection = Selection.parse(body.tmdb_id, body.kind, body.season)
        return {"id": (await desk.start(body.query, user.id, selection)).hex}

    @router.get("/{search_id}")
    async def show(search_id: UUID) -> dict[str, Any]:
        return search_body(await desk.view(search_id))

    @router.post("/{search_id}/rows/{number}", status_code=202)
    async def add(search_id: UUID, number: int, body: RowBody) -> Response:
        user = await author.resolve()
        action = Action.STREAM if body.action == "stream" else Action.DOWNLOAD
        added = await desk.add(
            search_id,
            number,
            action,
            confirmed=Confirmed(body.confirmed, body.replace_confirmed),
            user_id=user.id,
        )
        if added.added:
            # Роздача вже є: нічого не поставлено, тож не 202.
            return JSONResponse({"status": "already", "added": added.added})
        return JSONResponse({"status": "adding"}, status_code=202)

    @router.post("/{search_id}/rows/{number}/check", status_code=202)
    async def check_longer(search_id: UUID, number: int) -> dict[str, str]:
        await desk.check_longer(search_id, number)
        return {"status": "checking"}

    @router.get("/{search_id}/wait")
    async def proposal(search_id: UUID) -> dict[str, Any]:
        proposed = await desk.proposal(search_id)
        if proposed.problem:
            status = (
                "unknown"
                if proposed.problem == wait_replies.UNKNOWN_WORK
                else "catalog_down"
            )
            return {"status": status, "message": proposed.problem}
        if proposed.sure is None:
            return {
                "status": "choose",
                "options": [_work(option) for option in proposed.options],
            }
        return {
            "status": "chosen" if proposed.chosen else "confirm",
            "work": _work(proposed.sure),
            "season": proposed.season,
        }

    @router.post("/{search_id}/wait")
    async def wait(search_id: UUID, body: WaitBody) -> dict[str, Any]:
        user = await author.resolve()
        result = await desk.wait(search_id, body.tmdb_id, body.kind, user.id)
        return {"status": result.status, "message": result.message or None}

    app.include_router(router)
