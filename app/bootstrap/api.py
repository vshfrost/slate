"""ASGI-застосунок. Тільки фабрика — модульного `app` нема.

Запуск: `uvicorn --factory bootstrap.api:create_app`.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from bootstrap.container import Container, build_container
from bootstrap.settings import NotificatorChat, Settings
from infrastructure.http.chat import install_chat
from infrastructure.http.correlation import CorrelationIdMiddleware
from infrastructure.http.errors import install_error_handlers
from infrastructure.http.health import health_router
from infrastructure.http.jellyfin import install_jellyfin_webhook
from infrastructure.http.works import install_work_posters


def create_app(settings: Settings | None = None) -> FastAPI:
    container = build_container(settings if settings is not None else Settings())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await container.engine.dispose()

    app = FastAPI(
        title="slate",
        root_path=container.settings.base_path,
        lifespan=lifespan,
    )
    app.state.container = container
    app.add_middleware(CorrelationIdMiddleware)
    install_error_handlers(app)
    app.include_router(health_router())
    chat = container.settings.chat()
    # Вхід від notificator; з каналом telegram його нема.
    if isinstance(chat, NotificatorChat):
        install_chat(
            app,
            service_token=chat.service_token.get_secret_value(),
            handle_message=container.handle_chat_message,
            handle_click=container.handle_chat_click,
        )
    # Вхід від плагіна Webhook Jellyfin; без секрету його нема.
    if (secret := container.settings.jellyfin_webhook_secret) is not None:
        install_jellyfin_webhook(
            app,
            secret=secret.get_secret_value(),
            record=container.record_playback,
        )
    install_work_posters(app, poster=container.work_poster)
    return app


def container_of(app: FastAPI) -> Container:
    container = app.state.container
    if not isinstance(container, Container):
        raise TypeError("app.state.container не є Container")
    return container
