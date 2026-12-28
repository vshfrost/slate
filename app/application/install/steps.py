"""Кроки `slate install`: що ставиться, в якому порядку, на яких портах."""

import hashlib
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from application.install import service_units as units
from application.install.artifacts import PINNED, Artifact
from application.install.envfile import has_setting, with_setting
from application.install.qbittorrent_port import PORT_KEY
from application.install.services import (
    ENV_FILE,
    ENV_FILE_MODE,
    SERVICE_USER,
    UNIT_DIR,
    UNIT_MODE,
    ChatChannel,
    InstallServices,
)
from application.ports.host import Host, HostError

DATABASE_URL_KEY = "SLATE_DATABASE_URL"
_PASSWORD = re.compile(r"[A-Za-z0-9_-]+")
_PSQL = ("runuser", "-u", "postgres", "--", "psql", "-X", "-q")
_VERSION_FILE = f"{units.SERVICES_DIR}/{{key}}/VERSION"
# Chrome з архіву FlareSolverr несе більшість бібліотек сам; із системи потрібні три з них
# (`ldd` на чистому debian:13), `libnss3` (`ldd` його нестачі не показує: Chrome довантажує
# `libsoftokn3.so` сам), конфіг fontconfig (без нього падає рендерер) і xvfb.
_FLARESOLVERR_PACKAGES = (
    "xvfb",
    "libdrm2",
    "libwayland-server0",
    "libxcb1",
    "libnss3",
    "fontconfig-config",
)
_JELLYFIN_KEY_FILE = "/etc/apt/keyrings/jellyfin.asc"
_JELLYFIN_SOURCES = "/etc/apt/sources.list.d/jellyfin.sources"
_JELLYFIN_SOURCES_TEXT = f"""Types: deb
URIs: https://repo.jellyfin.org/debian
Suites: trixie
Components: main
Architectures: amd64
Signed-By: {_JELLYFIN_KEY_FILE}
"""


@dataclass(frozen=True)
class Port:
    number: int
    service: str
    # Імена процесів, яким цей порт належить; інший процес на порту — чужий.
    owners: tuple[str, ...]


@dataclass(frozen=True)
class StepContext:
    host: Host
    channel: ChatChannel | None
    artifacts: Mapping[str, Artifact]
    new_password: Callable[[], str]


@dataclass(frozen=True)
class Step:
    key: str
    title: str
    ports: tuple[Port, ...]
    # `None` — крок виконується щоразу (він сам безпечний до повтору).
    is_done: Callable[[Host], bool] | None
    run: Callable[[StepContext], None]


def _download(host: Host, artifact: Artifact) -> bytes:
    """Завантажує й звіряє суму до того, як щось потрапить на диск."""
    data = host.fetch(artifact.url)
    actual = hashlib.sha256(data).hexdigest()
    if actual != artifact.sha256:
        raise HostError(
            f"контрольна сума {artifact.name} {artifact.version} не збіглася "
            f"(очікувано {artifact.sha256}, отримано {actual}); нічого не встановлено"
        )
    return data


def _ensure_user(host: Host, user: str) -> None:
    if not host.user_exists(user):
        host.create_system_user(user, home=f"{units.STATE_DIR}/{user}")


def _ensure_group_member(host: Host, user: str, group: str) -> None:
    if host.user_in_group(user, group):
        return
    try:
        host.add_user_to_group(user, group)
    except HostError as error:
        raise HostError(
            f"не вдалося додати користувача {user} до групи {group}: {error}"
        ) from error


def _start_service(
    host: Host, unit: str, *, text: str | None = None, restart: bool = False
) -> None:
    host.write_file(
        f"{UNIT_DIR}/{unit}",
        text or units.render_service_units()[unit],
        mode=UNIT_MODE,
    )
    host.reload_units()
    host.enable_units((unit,))
    # Уже працюючий сервіс `start` не чіпає: після доставлених пакетів потрібен `restart`.
    (host.restart_units if restart else host.start_units)((unit,))


def _package_step(
    key: str, title: str, packages: tuple[str, ...], ports: tuple[Port, ...] = ()
) -> Step:
    return Step(
        key,
        title,
        ports,
        lambda host: all(host.package_installed(name) for name in packages),
        lambda ctx: ctx.host.install_packages(packages),
    )


@dataclass(frozen=True)
class _Service:
    """systemd-сервіс, який крок ставить разом із бінарником."""

    user: str
    unit: str
    port: Port
    # Пакети Debian, потрібні сервісу; ставляться до його запуску.
    packages: tuple[str, ...] = ()


def _release_step(
    key: str,
    title: str,
    artifact: Artifact,
    dest: str,
    service: _Service | None = None,
) -> Step:
    marker = _VERSION_FILE.format(key=key)
    packages = service.packages if service else ()

    def run(ctx: StepContext) -> None:
        # Пакети першими: не встановились — нічого не змінено й сервіс не стартує.
        if packages:
            ctx.host.install_packages(packages)
        data = _download(ctx.host, artifact)
        installed_before = ctx.host.read_file(marker) is not None
        if service:
            _ensure_user(ctx.host, service.user)
        ctx.host.unpack(data, dest, archive=artifact.archive)
        if service:
            _start_service(ctx.host, service.unit, restart=installed_before)
        # Версія останньою: перерваний крок не вважається готовим.
        ctx.host.write_file(marker, artifact.version, mode=UNIT_MODE)

    return Step(
        key,
        title,
        (service.port,) if service else (),
        lambda host: (
            host.read_file(marker) == artifact.version
            and all(host.package_installed(name) for name in packages)
        ),
        run,
    )


def _qbittorrent_step(port: int) -> Step:
    unit_path = f"{UNIT_DIR}/{units.QBITTORRENT}"
    unit = units.render_service_units(port)[units.QBITTORRENT]

    def run(ctx: StepContext) -> None:
        ctx.host.install_packages(("qbittorrent-nox",))
        _ensure_user(ctx.host, "qbittorrent")
        # `slate` (авторемукс) пише поруч із файлами qBittorrent: потрібна його група.
        # До запуску сервісу: збій лишає крок неготовим, повтор його продовжує.
        _ensure_group_member(ctx.host, SERVICE_USER, "qbittorrent")
        settings = ctx.host.read_file(ENV_FILE)
        if settings is None:
            raise HostError(f"нема файлу налаштувань {ENV_FILE}")
        # До юніта: `slate setup` і повтор `slate install` беруть порт звідси.
        ctx.host.write_file(
            ENV_FILE,
            with_setting(settings, PORT_KEY, str(port)),
            mode=ENV_FILE_MODE,
        )
        _start_service(ctx.host, units.QBITTORRENT, text=unit)

    return Step(
        "qbittorrent-nox",
        "qbittorrent-nox",
        (Port(port, "qbittorrent-nox", ("qbittorrent-nox",)),),
        lambda host: (
            host.package_installed("qbittorrent-nox")
            and host.read_file(unit_path) == unit
            and host.user_in_group(SERVICE_USER, "qbittorrent")
        ),
        run,
    )


def _install_slate(ctx: StepContext) -> None:
    InstallServices(ctx.host).execute(ctx.channel)


def _slate_step() -> Step:
    return Step(
        "slate",
        "Користувач і сервіси slate",
        (),
        None,
        _install_slate,
    )


def _postgres_step() -> Step:
    def is_done(host: Host) -> bool:
        return host.package_installed("postgresql") and has_setting(
            host.read_file(ENV_FILE) or "", DATABASE_URL_KEY
        )

    def run(ctx: StepContext) -> None:
        host = ctx.host
        host.install_packages(("postgresql",))
        settings = host.read_file(ENV_FILE)
        if settings is None:
            raise HostError(f"нема файлу налаштувань {ENV_FILE}")
        if has_setting(settings, DATABASE_URL_KEY):
            return  # база й пароль уже налаштовані, їх не чіпаємо
        password = ctx.new_password()
        if not _PASSWORD.fullmatch(password):
            raise HostError("згенерований пароль бази має недозволені символи")
        # Пароль іде лише в stdin: не в аргументи команди й не в повідомлення про помилку.
        host.run(
            (*_PSQL, "-v", "ON_ERROR_STOP=1"),
            stdin=f"""DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'slate') THEN
    CREATE ROLE slate LOGIN PASSWORD '{password}';
  ELSE
    ALTER ROLE slate LOGIN PASSWORD '{password}';
  END IF;
END $$;
""",
        )
        found = host.run(
            (*_PSQL, "-tA", "-c", "SELECT 1 FROM pg_database WHERE datname = 'slate'")
        )
        if found.strip() != "1":
            host.run((*_PSQL, "-c", "CREATE DATABASE slate OWNER slate"))
        url = f"postgresql+psycopg://slate:{password}@127.0.0.1:5432/slate"
        host.write_file(
            ENV_FILE,
            with_setting(settings, DATABASE_URL_KEY, url),
            mode=ENV_FILE_MODE,
        )

    return Step(
        "postgresql",
        "PostgreSQL",
        (Port(5432, "PostgreSQL", ("postgres",)),),
        is_done,
        run,
    )


def _jellyfin_step(key: Artifact) -> Step:
    def run(ctx: StepContext) -> None:
        host = ctx.host
        host.write_file(
            _JELLYFIN_KEY_FILE, _download(host, key).decode(), mode=UNIT_MODE
        )
        host.write_file(_JELLYFIN_SOURCES, _JELLYFIN_SOURCES_TEXT, mode=UNIT_MODE)
        host.run(("apt-get", "update"))
        host.install_packages(("jellyfin",))

    return Step(
        "jellyfin",
        "Jellyfin",
        (Port(8096, "Jellyfin", ("jellyfin",)),),
        lambda host: host.package_installed("jellyfin"),
        run,
    )


def build_steps(
    artifacts: Mapping[str, Artifact] = PINNED,
    qbit_port: int = units.QBITTORRENT_PORT,
) -> tuple[Step, ...]:
    return (
        _slate_step(),
        _postgres_step(),
        _package_step("ffmpeg", "FFmpeg", ("ffmpeg",)),
        _package_step("mkvtoolnix", "MKVToolNix", ("mkvtoolnix",)),
        _qbittorrent_step(qbit_port),
        _package_step("ufw", "ufw", ("ufw",)),
        _release_step(
            "torrserver",
            "TorrServer",
            artifacts["torrserver"],
            units.TORRSERVER_BIN,
            _Service(
                "torrserver",
                units.TORRSERVER,
                Port(units.TORRSERVER_PORT, "TorrServer", ("TorrServer",)),
            ),
        ),
        _release_step(
            "prowlarr",
            "Prowlarr",
            artifacts["prowlarr"],
            units.PROWLARR_DIR,
            _Service(
                "prowlarr",
                units.PROWLARR,
                Port(units.PROWLARR_PORT, "Prowlarr", ("Prowlarr",)),
            ),
        ),
        _release_step(
            "flaresolverr",
            "FlareSolverr",
            artifacts["flaresolverr"],
            units.FLARESOLVERR_DIR,
            _Service(
                "flaresolverr",
                units.FLARESOLVERR,
                Port(units.FLARESOLVERR_PORT, "FlareSolverr", ("flaresolverr",)),
                _FLARESOLVERR_PACKAGES,
            ),
        ),
        _release_step(
            "dovi-tool", "dovi_tool", artifacts["dovi-tool"], "/usr/local/bin"
        ),
        _jellyfin_step(artifacts["jellyfin-key"]),
    )
