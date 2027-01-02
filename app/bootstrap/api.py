"""ASGI-застосунок. Тільки фабрика — модульного `app` нема.

Запуск: `uvicorn --factory bootstrap.api:create_app`.
"""

import socket
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager, nullcontext
from pathlib import Path

from fastapi import FastAPI
from starlette.applications import Starlette
from starlette.types import ASGIApp

from bootstrap.container import Container, build_container
from bootstrap.settings import Settings
from infrastructure.http.board import install_board
from infrastructure.http.board_account import install_board_account
from infrastructure.http.board_catalog import install_board_catalog
from infrastructure.http.board_notifications import install_board_notifications
from infrastructure.http.board_prowlarr import install_board_prowlarr
from infrastructure.http.board_qbittorrent import install_board_qbittorrent
from infrastructure.http.board_remove import install_board_remove
from infrastructure.http.board_searches import install_board_searches
from infrastructure.http.board_settings import install_board_settings
from infrastructure.http.board_titles import install_board_play, install_board_titles
from infrastructure.http.board_trackers import install_board_trackers
from infrastructure.http.board_waitlist import install_board_waitlist
from infrastructure.http.correlation import CorrelationIdMiddleware
from infrastructure.http.errors import install_error_handlers
from infrastructure.http.health import health_router
from infrastructure.http.jellyfin import install_jellyfin_webhook
from infrastructure.http.lan_guard import LanGuard
from infrastructure.http.metrics import install_metrics
from infrastructure.http.prowlarr_proxy import (
    create_prowlarr_proxy,
    serve_prowlarr_proxy,
)
from infrastructure.http.qbittorrent_proxy import create_qbittorrent_proxy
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
    """Імена, за якими до API звертаються: localhost, LAN-адреса, ім'я сервера й додані вручну."""
    name = socket.gethostname().strip().lower()
    names = [*_LOOPBACK, *settings.allowed_hosts]
    if settings.lan_ip:
        names.append(settings.lan_ip)
    if name:
        names += [name, f"{name}.local"]
    return tuple(dict.fromkeys(names))


def _prowlarr_listener(
    container: Container, proxy: ASGIApp, *, listen: bool
) -> AbstractAsyncContextManager[None]:
    """Порт проксі Prowlarr слухає сам slate; `listen=False` — порт не займається (тести йдуть без мережі)."""
    port = container.prowlarr_board.proxy_port
    if not listen or port is None or not container.prowlarr_board.connected:
        return nullcontext()
    return serve_prowlarr_proxy(proxy, host=container.settings.api_host, port=port)


def _qbittorrent_listener(
    container: Container, proxy: ASGIApp, *, listen: bool
) -> AbstractAsyncContextManager[None]:
    """Так само для порту проксі qBittorrent."""
    port = container.qbittorrent_board.proxy_port
    if not listen or port is None or not container.qbittorrent_board.connected:
        return nullcontext()
    return serve_prowlarr_proxy(
        proxy, host=container.settings.api_host, port=port, name="qBittorrent"
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Без `settings` (запуск `uvicorn --factory`) налаштування беруться з оточення, і slate сам слухає порт проксі Prowlarr."""
    container = build_container(settings if settings is not None else Settings())

    proxy = create_prowlarr_proxy(
        container.prowlarr_board, allowed_hosts=allowed_hosts(container.settings)
    )

    qbittorrent_proxy = create_qbittorrent_proxy(
        container.qbittorrent_board, allowed_hosts=allowed_hosts(container.settings)
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        listen = settings is None
        async with (
            _prowlarr_listener(container, proxy, listen=listen),
            _qbittorrent_listener(container, qbittorrent_proxy, listen=listen),
        ):
            yield
        await container.engine.dispose()

    app = FastAPI(
        title="slate",
        root_path=container.settings.base_path,
        lifespan=lifespan,
    )
    app.state.container = container
    app.state.prowlarr_proxy = proxy
    app.state.qbittorrent_proxy = qbittorrent_proxy
    # Останній доданий — зовнішній: correlation id вже є, коли захист відмовляє.
    app.add_middleware(LanGuard, allowed_hosts=allowed_hosts(container.settings))
    app.add_middleware(CorrelationIdMiddleware)
    install_error_handlers(app)
    app.include_router(health_router())
    install_metrics(app, collect=container.collect_metrics)
    # Борда: сторінка й файли без входу.
    if (directory := board_dir(container.settings)) is not None:
        install_board(app, directory)
    # Вхід від плагіна Webhook Jellyfin; без секрету його нема.
    if (secret := container.settings.jellyfin_webhook_secret) is not None:
        install_jellyfin_webhook(
            app,
            secret=secret.get_secret_value(),
            record=container.record_playback,
        )
    install_board_titles(
        app,
        wall=container.board_wall,
        title=container.board_title,
        notes=container.title_notes,
        follow=container.follow_series,
    )
    install_board_play(
        app,
        play=container.board_play,
        jellyfin_port=container.settings.jellyfin_url.port or 8096,
    )
    install_board_remove(app, remove=container.board_remove)
    install_board_notifications(
        app, notices=container.board_notices, actions=container.notice_actions
    )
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
        prowlarr_connected=container.prowlarr_board.connected,
        qbittorrent_connected=container.qbittorrent_board.connected,
    )
    install_board_settings(app, board=container.settings_board)
    install_board_trackers(app, board=container.tracker_board)
    install_board_prowlarr(app, board=container.prowlarr_board)
    install_board_qbittorrent(app, board=container.qbittorrent_board)
    install_board_searches(
        app, desk=container.search_desk, author=container.board_author
    )
    install_board_catalog(app, search=container.catalog_search)
    install_board_waitlist(app, desk=container.wait_desk, author=container.board_author)
    return app


def container_of(app: FastAPI) -> Container:
    container = app.state.container
    if not isinstance(container, Container):
        raise TypeError("app.state.container не є Container")
    return container


def proxy_of(app: FastAPI) -> Starlette:
    """Проксі Prowlarr цього застосунку: окремий ASGI-застосунок для окремого порту."""
    proxy = app.state.prowlarr_proxy
    if not isinstance(proxy, FastAPI | Starlette):
        raise TypeError("app.state.prowlarr_proxy не є застосунком")
    return proxy


def qbittorrent_proxy_of(app: FastAPI) -> Starlette:
    """Проксі qBittorrent цього застосунку: окремий ASGI-застосунок для окремого порту."""
    proxy = app.state.qbittorrent_proxy
    if not isinstance(proxy, FastAPI | Starlette):
        raise TypeError("app.state.qbittorrent_proxy не є застосунком")
    return proxy
