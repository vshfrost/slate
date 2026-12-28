"""Файл `.torrent` з борди: прийняти, показати стан заміру, вибрати твір, стрім чи скачування.

Вміст файлу й адреси трекерів не логуються й не повертаються. Помилки — тіло slate з `errors.py`.
"""

from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Request
from pydantic import BaseModel, StrictInt

from application.board.author import BoardAuthor
from application.ports.media import TitleMatch
from application.torrent_file.desk import TorrentFileDesk, TorrentFileView
from domain.shared.errors import InvalidValue
from domain.torrent_file.metainfo import MAX_TORRENT, TOO_BIG, RefusedTorrent


class WorkBody(BaseModel):
    tmdb_id: StrictInt
    kind: Literal["movie", "tv"]


class ChoiceBody(BaseModel):
    action: Literal["stream", "download", "auto"]


def _work(match: TitleMatch) -> dict[str, Any]:
    return {
        "tmdb_id": match.tmdb_id,
        "kind": match.kind,
        "title": match.title,
        "year": match.year,
        "poster": match.poster,
    }


def _body(view: TorrentFileView) -> dict[str, Any]:
    return {
        "id": view.id.hex,
        "name": view.name,
        "size": view.size,
        "files": [{"path": f.path, "size": f.length} for f in view.files],
        "fits": view.fits,
        "owned": view.owned or None,
        "work": None if view.work is None else _work(view.work),
        "doubt": view.doubt,
        "options": [_work(option) for option in view.options],
        "stage": view.stage.value,
        "measured_mbps": view.measured_mbps,
        "bitrate_mbps": view.bitrate_mbps,
        "advice": view.advice or None,
        "why": view.why or None,
        "reason": view.reason or None,
        "choice": None if view.choice is None else view.choice.value,
        "auto": view.auto,
        "note": view.note or None,
        "short": view.short,
        "card": view.card,
        "replaces": view.replaces,
    }


async def _upload(request: Request) -> bytes:
    """Тіло запиту: не більше 10 МБ."""
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > MAX_TORRENT:
            raise InvalidValue("file", TOO_BIG)
    return bytes(content)


def install_torrent_files(
    app: FastAPI, *, desk: TorrentFileDesk, author: BoardAuthor
) -> None:
    router = APIRouter(prefix="/torrent-files", tags=["torrent-files"])

    @router.post("", status_code=201)
    async def receive(request: Request) -> dict[str, Any]:
        content = await _upload(request)
        user = await author.resolve()
        try:
            return _body(await desk.receive(content, user.id))
        except RefusedTorrent as error:
            raise InvalidValue("file", str(error)) from None

    @router.get("/{record_id}")
    async def show(record_id: UUID) -> dict[str, Any]:
        return _body(await desk.get(record_id))

    @router.get("/{record_id}/works")
    async def works(record_id: UUID, query: str = "") -> list[dict[str, Any]]:
        return [_work(match) for match in await desk.works(record_id, query)]

    @router.put("/{record_id}/work")
    async def pick(record_id: UUID, body: WorkBody) -> dict[str, Any]:
        return _body(await desk.pick(record_id, body.tmdb_id, body.kind))

    @router.post("/{record_id}/choice")
    async def choose(record_id: UUID, body: ChoiceBody) -> dict[str, Any]:
        return _body(await desk.choose(record_id, body.action))

    app.include_router(router)
