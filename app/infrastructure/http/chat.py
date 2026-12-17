"""Вхід чату від notificator: `POST /chat/inbound` (текст) і `POST /chat/action` (натискання кнопки).

Приймає лише сервісний токен notificator (`Authorization: Bearer`): немає чи не Bearer → 401, чужий → 403.
Токен перевіряється раніше за тіло. Хто це й чи може — вирішує use case, не цей модуль. Текст повідомлень
і токени тут не логуються й не повертаються у відповідях.
"""

import hmac
from http import HTTPStatus
from typing import Any

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, StrictInt, StrictStr, ValidationError

from application.chat.use_cases import ChatPerson, HandleChatClick, HandleChatMessage
from application.ports.messenger import MessengerUnavailable
from infrastructure.http.correlation import correlation_id
from infrastructure.http.errors import ErrorBody

MAX_TEXT = 16384


class ChatUser(BaseModel):
    id: StrictInt | StrictStr
    name: StrictStr = ""


class InboundBody(BaseModel):
    text: StrictStr
    user: ChatUser


class ActionBody(BaseModel):
    data: Any = None
    user: ChatUser


def _error(request: Request, status: int, code: str, message: str) -> JSONResponse:
    body = ErrorBody(
        code=code,
        message=message,
        field_errors=[],
        correlation_id=correlation_id(request),
    )
    headers = (
        {"WWW-Authenticate": "Bearer"} if status == HTTPStatus.UNAUTHORIZED else None
    )
    return JSONResponse(status_code=status, content=body.model_dump(), headers=headers)


def _authenticate(request: Request, service_token: str) -> JSONResponse | None:
    scheme, _, provided = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not provided.strip():
        return _error(request, 401, "unauthorized", "Потрібен сервісний токен")
    if not hmac.compare_digest(provided.strip().encode(), service_token.encode()):
        return _error(request, 403, "forbidden", "Токен не підходить")
    return None


async def _parse[M: BaseModel](request: Request, model: type[M]) -> M:
    """Тіло після перевірки токена. Помилка містить лише шляхи полів, без значень (там може бути текст)."""
    try:
        return model.model_validate_json(await request.body())
    except ValidationError as error:
        raise RequestValidationError(
            [
                {"loc": ("body", *e["loc"]), "msg": e["msg"], "type": e["type"]}
                for e in error.errors(include_input=False, include_context=False)
            ]
        ) from None


def install_chat(
    app: FastAPI,
    *,
    service_token: str,
    handle_message: HandleChatMessage,
    handle_click: HandleChatClick,
) -> None:
    router = APIRouter(tags=["chat"])

    @router.post("/chat/inbound", status_code=204)
    async def inbound(request: Request) -> Response:
        if (rejected := _authenticate(request, service_token)) is not None:
            return rejected
        body = await _parse(request, InboundBody)
        if len(body.text) > MAX_TEXT:
            return _error(request, 413, "too_large", "Повідомлення задовге")
        person = ChatPerson(str(body.user.id), body.user.name)
        try:
            await handle_message.execute(person, body.text)
        except MessengerUnavailable:
            return _error(request, 502, "messenger_unavailable", "Канал недоступний")
        return Response(status_code=204)

    @router.post("/chat/action", status_code=204)
    async def action(request: Request) -> Response:
        if (rejected := _authenticate(request, service_token)) is not None:
            return rejected
        body = await _parse(request, ActionBody)
        person = ChatPerson(str(body.user.id), body.user.name)
        try:
            await handle_click.execute(person, body.data)
        except MessengerUnavailable:
            return _error(request, 502, "messenger_unavailable", "Канал недоступний")
        return Response(status_code=204)

    app.include_router(router)
