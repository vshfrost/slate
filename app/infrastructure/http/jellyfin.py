"""Вхід вебхука Jellyfin: `POST /jellyfin/webhook` (плагін Webhook, `jellyfin-plugin-webhook`).

Секрет іде в `Authorization: Bearer`; немає чи хибний → 401, і перевіряється він раніше за тіло. Плагін
шле поля шаблону, а в шаблоні числа й булеве часто стоять у лапках, тож їх приймаємо і числом, і рядком.
Будь-яка інша подія, ніж «додивились до кінця», — 204 без жодного запису.
"""

import hmac
import re
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator, ConfigDict, ValidationError

from application.played.record import PlaybackEvent, RecordPlayback
from infrastructure.http.correlation import correlation_id
from infrastructure.http.errors import ErrorBody

_EXTRA_FRACTION = re.compile(r"(\.\d{6})\d+")


def _empty_is_none(raw: object) -> object:
    return None if raw in ("", None) else raw


def _flag(raw: object) -> object:
    return raw.strip().lower() == "true" if isinstance(raw, str) else raw


def _stamp(raw: object) -> object:
    """`2026-01-01T20:30:00.0000000Z`: Python читає не більше шести знаків після крапки."""
    if not isinstance(raw, str):
        return None
    try:
        value = datetime.fromisoformat(_EXTRA_FRACTION.sub(r"\1", raw.strip()))
    except ValueError:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class WebhookBody(BaseModel):
    """Лише потрібні поля шаблону Webhook; решту (ItemId, Provider_* тощо) ігноруємо."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    NotificationType: str = ""
    ItemType: str = ""
    PlayedToCompletion: Annotated[bool, BeforeValidator(_flag)] = False
    Name: str = ""
    Year: Annotated[int | None, BeforeValidator(_empty_is_none)] = None
    SeriesName: str = ""
    SeasonNumber: Annotated[int | None, BeforeValidator(_empty_is_none)] = None
    EpisodeNumber: Annotated[int | None, BeforeValidator(_empty_is_none)] = None
    UtcTimestamp: Annotated[datetime | None, BeforeValidator(_stamp)] = None

    def event(self) -> PlaybackEvent:
        return PlaybackEvent(
            notification_type=self.NotificationType,
            item_type=self.ItemType,
            played_to_completion=self.PlayedToCompletion,
            name=self.Name,
            year=self.Year,
            series_name=self.SeriesName,
            season=self.SeasonNumber,
            episode=self.EpisodeNumber,
            at=self.UtcTimestamp,
        )


def _unauthorized(request: Request) -> JSONResponse:
    body = ErrorBody(
        code="unauthorized",
        message="Потрібен секрет вебхука",
        field_errors=[],
        correlation_id=correlation_id(request),
    )
    return JSONResponse(
        status_code=HTTPStatus.UNAUTHORIZED,
        content=body.model_dump(),
        headers={"WWW-Authenticate": "Bearer"},
    )


def _authorized(request: Request, secret: str) -> bool:
    scheme, _, provided = request.headers.get("authorization", "").partition(" ")
    return (
        scheme.lower() == "bearer"
        and bool(provided.strip())
        and hmac.compare_digest(provided.strip().encode(), secret.encode())
    )


def install_jellyfin_webhook(
    app: FastAPI, *, secret: str, record: RecordPlayback
) -> None:
    router = APIRouter(tags=["jellyfin"])

    @router.post("/jellyfin/webhook", status_code=204)
    async def webhook(request: Request) -> Response:
        if not _authorized(request, secret):
            return _unauthorized(request)
        try:
            body = WebhookBody.model_validate_json(await request.body())
        except ValidationError as error:
            # Лише шляхи полів: у значеннях можуть бути назви з бібліотеки.
            raise RequestValidationError(
                [
                    {"loc": ("body", *e["loc"]), "msg": e["msg"], "type": e["type"]}
                    for e in error.errors(include_input=False, include_context=False)
                ]
            ) from None
        await record.execute(body.event())
        return Response(status_code=204)

    app.include_router(router)
