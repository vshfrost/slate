"""Юніти systemd сервісів, які `slate install` ставить поруч зі slate."""

SERVICES_DIR = "/opt/slate/services"
STATE_DIR = "/var/lib"

TORRSERVER = "torrserver.service"
PROWLARR = "prowlarr.service"
FLARESOLVERR = "flaresolverr.service"
QBITTORRENT = "qbittorrent-nox.service"

TORRSERVER_PORT = 8090
PROWLARR_PORT = 9696
FLARESOLVERR_PORT = 8191
QBITTORRENT_PORT = 8080

TORRSERVER_BIN = f"{SERVICES_DIR}/torrserver/TorrServer"
PROWLARR_DIR = f"{SERVICES_DIR}/prowlarr"
FLARESOLVERR_DIR = f"{SERVICES_DIR}/flaresolverr"
_PROWLARR_BIN = f"{PROWLARR_DIR}/Prowlarr/Prowlarr"
_FLARESOLVERR_BIN = f"{FLARESOLVERR_DIR}/flaresolverr/flaresolverr"


def _unit(
    description: str,
    user: str,
    command: str,
    *,
    environment: tuple[str, ...] = (),
    umask: str | None = None,
) -> str:
    env = "".join(f"Environment={line}\n" for line in environment)
    mask = f"UMask={umask}\n" if umask else ""
    return f"""[Unit]
Description={description}
After=network-online.target
Wants=network-online.target

[Service]
User={user}
Group={user}
WorkingDirectory={STATE_DIR}/{user}
{env}{mask}ExecStart={command}
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
"""


def render_service_units(qbit_port: int = QBITTORRENT_PORT) -> dict[str, str]:
    """Ім'я файлу юніта → його текст."""
    return {
        TORRSERVER: _unit(
            "TorrServer",
            "torrserver",
            f"{TORRSERVER_BIN} --port {TORRSERVER_PORT} --path {STATE_DIR}/torrserver",
        ),
        PROWLARR: _unit(
            "Prowlarr",
            "prowlarr",
            f"{_PROWLARR_BIN} -nobrowser -data={STATE_DIR}/prowlarr",
            # Без ICU: самодостатня збірка .NET інакше вимагає libicu.
            environment=("DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1",),
        ),
        FLARESOLVERR: _unit(
            "FlareSolverr",
            "flaresolverr",
            _FLARESOLVERR_BIN,
            environment=(f"PORT={FLARESOLVERR_PORT}", f"HOME={STATE_DIR}/flaresolverr"),
        ),
        QBITTORRENT: _unit(
            "qBittorrent (без інтерфейсу)",
            "qbittorrent",
            "/usr/bin/qbittorrent-nox --confirm-legal-notice"
            f" --profile={STATE_DIR}/qbittorrent --webui-port={qbit_port}",
            # Теки й файли роздач доступні на запис групі: `slate` (авторемукс) входить до неї.
            umask="0002",
        ),
    }
