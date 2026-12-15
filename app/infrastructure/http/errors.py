"""Мапінг помилок у HTTP. Domain і application не знають статусів — їх знає лише цей модуль.

Тіло завжди одне: `{code, message, field_errors, correlation_id}`. Без stacktrace, SQL і
внутрішніх повідомлень: `NotFound` має однаковий текст, тож відповідь не розкриває, чи сутність
існує, чи вона чужа.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from domain.shared.errors import (
    Conflict,
    DomainError,
    Forbidden,
    InvalidValue,
    NotFound,
)
from infrastructure.http.correlation import correlation_id

logger = logging.getLogger(__name__)

NOT_FOUND_MESSAGE = "Не знайдено"
INVALID_REQUEST_MESSAGE = "Запит не пройшов перевірку"
INTERNAL_MESSAGE = "Внутрішня помилка. Повідом correlation_id, якщо повторюється."

# Категорія → статус. Підкласи (StaleVersion, свої Conflict контекстів) успадковують статус категорії.
_STATUS_BY_CATEGORY: tuple[tuple[type[DomainError], int], ...] = (
    (InvalidValue, 422),
    (NotFound, 404),
    (Forbidden, 403),
    (Conflict, 409),
)
_DEFAULT_DOMAIN_STATUS = 400


class FieldError(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    field_errors: list[FieldError]
    correlation_id: str


def status_for(error: DomainError) -> int:
    for category, status in _STATUS_BY_CATEGORY:
        if isinstance(error, category):
            return status
    return _DEFAULT_DOMAIN_STATUS


def _respond(
    request: Request,
    status: int,
    code: str,
    message: str,
    field_errors: list[FieldError] | None = None,
) -> JSONResponse:
    body = ErrorBody(
        code=code,
        message=message,
        field_errors=field_errors or [],
        correlation_id=correlation_id(request),
    )
    return JSONResponse(status_code=status, content=body.model_dump())


async def _domain_error(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, DomainError):
        raise TypeError("обробник DomainError отримав інший виняток")
    if isinstance(exc, NotFound):
        return _respond(request, 404, exc.code, NOT_FOUND_MESSAGE)
    field_errors = (
        [FieldError(field=exc.field, message=exc.message)]
        if isinstance(exc, InvalidValue)
        else []
    )
    return _respond(request, status_for(exc), exc.code, exc.message, field_errors)


async def _invalid_request(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        raise TypeError("обробник валідації отримав інший виняток")
    field_errors = [
        # loc: ("body" | "query" | "path", поле, …) — назовні лише шлях до поля.
        FieldError(
            field=".".join(str(part) for part in error["loc"][1:]) or "request",
            message=str(error["msg"]),
        )
        for error in exc.errors()
    ]
    return _respond(
        request, 422, "invalid_request", INVALID_REQUEST_MESSAGE, field_errors
    )


async def _unexpected(request: Request, exc: Exception) -> JSONResponse:
    logger.error(
        "unhandled error correlation_id=%s",
        correlation_id(request),
        exc_info=exc,
    )
    return _respond(request, 500, "internal_error", INTERNAL_MESSAGE)


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _domain_error)
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(Exception, _unexpected)
