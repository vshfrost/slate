"""ASGI-застосунок. Тільки фабрика — модульного `app` нема.

Запуск: `uvicorn --factory bootstrap.api:create_app`.
"""

import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from bootstrap.container import Container, build_container
from bootstrap.settings import NotificatorChat, Settings
from infrastructure.http.board import install_board
from infrastructure.http.board_account import install_board_account
from infrastructure.http.board_searches import install_board_searches
from infrastructure.http.board_titles import install_board_titles
from infrastructure.http.chat import install_chat
from infrastructure.http.correlation import CorrelationIdMiddleware
from infrastructure.http.errors import install_error_handlers
from infrastructure.http.health import health_router
from infrastructure.http.jellyfin import install_jellyfin_webhook
from infrastructure.http.lan_guard import LanGuard
from infrastructure.http.torrent_files import install_torrent_files
from infrastructure.http.works import install_work_posters

_LOOPBACK = ("localhost", "127.0.0.1", "::1")
# Борда, зібрана в архів релізу (infra/release/bundle.sh кладе її в wheel поруч із кодом).
RELEASE_BOARD_DIR = Path(__file__).resolve().parent / "board"


def board_dir(settings: Settings) -> Path | None:
    """Тека борди: SLATE_WEB_DIR, інакше борда з релізу. Нема `index.html` — slate працює лише як API."""
    directory = settings.web_dir if settings.web_dir is not None else RELEASE_BOARD_DIR
    return directory if (directory / "index.html").is_file() else None


def allowed_hosts(settings: Settings) -> tuple[str, ...]:
    """Імена, за якими до API звертаються: localhost, LAN-адреса, ім'я сервера, додані вручну й хост виклику notificator."""
    name = socket.gethostname().strip().lower()
    names = [*_LOOPBACK, *settings.allowed_hosts]
    if settings.lan_ip:
        names.append(settings.lan_ip)
    if name:
        names += [name, f"{name}.local"]
    chat = settings.chat()
    if isinstance(chat, NotificatorChat) and chat.callback_url.host:
        names.append(chat.callback_url.host)
    return tuple(dict.fromkeys(names))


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
    # Останній доданий — зовнішній: correlation id вже є, коли захист відмовляє.
    app.add_middleware(LanGuard, allowed_hosts=allowed_hosts(container.settings))
    app.add_middleware(CorrelationIdMiddleware)
    install_error_handlers(app)
    app.include_router(health_router())
    # Борда: сторінка й файли без входу.
    if (directory := board_dir(container.settings)) is not None:
        install_board(app, directory)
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
    install_board_titles(app, wall=container.board_wall)
    install_work_posters(app, poster=container.work_poster)
    install_torrent_files(
        app, desk=container.torrent_files, author=container.board_author
    )
    install_board_account(
        app,
        desk=container.account_desk,
        ports={
            "jellyfin": container.settings.jellyfin_url.port or 80,
            "torrserver": container.settings.torrserver_url.port or 80,
        },
    )
    install_board_searches(
        app, desk=container.search_desk, author=container.board_author
    )
    return app


def container_of(app: FastAPI) -> Container:
    container = app.state.container
    if not isinstance(container, Container):
        raise TypeError("app.state.container не є Container")
    return container


def proxy_of(app: FastAPI) -> FastAPI:
    """Проксі Prowlarr цього застосунку: окремий ASGI-застосунок для окремого порту."""
    return FastAPI()
