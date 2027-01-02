"""Лист очікування з борди: список, додавання за назвою, умови запису, «Прибрати», «Ще чекаємо», роздачі знайденого, постер.

Список віддає всі записи зі станом, зокрема знайдені (`state`); їх показує й стіна (`board_titles.py`). Помилки — тіло slate з `errors.py`.
"""

from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Query, Response
from pydantic import BaseModel, StrictBool, StrictInt, StrictStr

from application.board.author import BoardAuthor
from application.ports.media import TitleMatch
from application.ports.waitlist import CheckState, WaitEntry
from application.waitlist import replies
from application.waitlist.best import best_of
from application.waitlist.desk import NewWait, WaitDesk
from domain.identity.access import Action
from domain.waitlist.conditions import Conditions, needs_language, searchable

DAY = 24 * 3600
POSTER = "/board/waitlist/{}/poster"


class ConditionsView(BaseModel):
    resolutions: list[str]
    ranges: list[str]
    sources: list[str]
    languages: list[str]  # лише ті, що ще є в налаштуваннях, у їхньому порядку
    auto_add: bool


class CheckBody(BaseModel):
    state: Literal["idle", "checking"]
    checked: int  # скільки роздач перевірено, поки перевірка йде
    total: int
    last_checked_at: (
        datetime | None
    )  # коли остання перевірка завершилась; `None` — ще не перевіряли
    error: str | None  # чому остання перевірка не вдалася; `None` — вдалася


class AutoBody(BaseModel):
    method: Literal["stream", "download"]
    quality: str  # що додано чи додається: «4K HDR10»
    others: int  # скільки ще підхожих варіантів було
    error: str | None  # чому не вдалося додати; `None` — вдалося


class OfferBody(BaseModel):
    """Найкраща знайдена роздача, яку людина ще не додала: за `n` її додають (`POST /{id}/rows/{n}`)."""

    n: int
    quality: str  # як на екрані: «2160p WEB-DL»
    method: Literal["stream", "download"]  # як її додати за замовчуванням
    others: int  # скільки ще підхожих варіантів


class WaitItemBody(BaseModel):
    id: str
    title: str
    year: int | None
    season: int | None  # лише серіал
    kind: Literal["movie", "tv"]
    poster: str | None  # адреса постера на slate; `None` — нема
    added_at: datetime
    state: Literal["waiting", "found"]  # found — уже є роздачі, людина ще не вирішила
    # Автододавання: `waiting` — ще нічого, `adding` — додається (стрім чи скачування триває),
    # `better` — додано, шукаємо краще, `error` — додати не вдалося (причина в `auto.error`).
    stage: Literal["waiting", "adding", "better", "error"]
    auto: AutoBody | None
    version: int  # версія для правки умов
    offer: OfferBody | None  # лише для `state: found`; `None` — нема що додати
    needs_language: bool  # жодної мови запису в налаштуваннях: потрібно вибрати мову
    conditions: ConditionsView
    check: CheckBody


class WaitListBody(BaseModel):
    items: list[WaitItemBody]
    languages: list[str]  # мови з налаштувань у їхньому порядку: з них людина вибирає


class NewConditionsBody(BaseModel):
    resolutions: list[StrictStr]
    ranges: list[StrictStr]
    sources: list[StrictStr]
    languages: list[StrictStr]
    auto_add: StrictBool


class AddBody(BaseModel):
    query: StrictStr
    tmdb_id: StrictInt
    kind: Literal["movie", "tv"]
    season: StrictInt | None = None  # лише серіал; не вказано — найновіший сезон
    conditions: NewConditionsBody | None = None  # не вказано — початкові з налаштувань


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


def _check(state: CheckState) -> CheckBody:
    return CheckBody(
        state="checking" if state.checking else "idle",
        checked=state.checked,
        total=state.total,
        last_checked_at=state.at,
        error=state.error or None,
    )


def _offer(entry: WaitEntry) -> OfferBody | None:
    """Найкраща роздача знайденого. Номер — місце в повній видачі, як у `WaitDesk.order`."""
    best = best_of(entry)
    if best is None:
        return None
    row = best.row
    return OfferBody(
        n=best.n,
        quality=" ".join(p for p in (row.res, row.source, row.hdr) if p),
        method="stream" if best.stream else "download",
        others=best.others,
    )


def _item(
    entry: WaitEntry, languages: tuple[str, ...], state: CheckState
) -> WaitItemBody:
    return WaitItemBody(
        id=entry.id.hex,
        title=entry.name,
        year=entry.year,
        season=entry.season,
        kind=entry.kind,
        poster=POSTER.format(entry.id.hex) if entry.poster else None,
        added_at=entry.added_at,
        state="found" if entry.found else "waiting",
        stage=entry.stage,
        auto=None
        if entry.auto is None or entry.auto.state == "waiting"
        else AutoBody(
            method=entry.auto.method,
            quality=entry.auto.quality,
            others=entry.auto.others,
            error=entry.auto.error or None,
        ),
        version=entry.version,
        offer=_offer(entry),
        needs_language=needs_language(entry.conditions, languages),
        conditions=ConditionsView(
            resolutions=list(entry.conditions.resolutions),
            ranges=list(entry.conditions.ranges),
            sources=list(entry.conditions.sources),
            languages=list(searchable(entry.conditions, languages)),
            auto_add=entry.conditions.auto_add,
        ),
        check=_check(state),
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
        languages = await desk.languages()
        entries = await desk.items()
        states = await desk.check_states(entries)
        return WaitListBody(
            items=[_item(entry, languages, states[entry.id]) for entry in entries],
            languages=list(languages),
        )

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
        wanted = body.conditions
        result = await desk.add(
            NewWait(
                body.query,
                body.tmdb_id,
                body.kind,
                body.season,
                None
                if wanted is None
                else Conditions(
                    resolutions=tuple(wanted.resolutions),
                    ranges=tuple(wanted.ranges),
                    sources=tuple(wanted.sources),
                    languages=tuple(wanted.languages),
                    auto_add=wanted.auto_add,
                ),
            ),
            user.id,
        )
        return {
            "status": result.status,
            "message": result.message or None,
            "id": None if result.entry is None else result.entry.id.hex,
            "version": None if result.entry is None else result.entry.version,
        }

    @router.put("/{entry_id}/conditions", response_model=WaitItemBody)
    async def conditions(entry_id: UUID, body: ConditionsBody) -> WaitItemBody:
        entry = await desk.change_conditions(
            entry_id,
            version=body.version,
            wanted=Conditions(
                resolutions=tuple(body.resolutions),
                ranges=tuple(body.ranges),
                sources=tuple(body.sources),
                languages=tuple(body.languages),
                auto_add=body.auto_add,
            ),
            season=body.season,
        )
        states = await desk.check_states([entry])
        return _item(entry, await desk.languages(), states[entry.id])

    @router.post("/{entry_id}/check", status_code=202)
    async def check_now(entry_id: UUID) -> dict[str, str]:
        await desk.check_now(entry_id)
        return {"status": "checking"}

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
