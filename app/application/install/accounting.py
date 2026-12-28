"""Облік диска й мережі в systemd: доповнення до служб кожної апки, яке пише `slate install`.

Доповнення (`<служба>.d/10-slate-accounting.conf`) не чіпає файлів служб: Jellyfin і Postgres ставить apt,
і `slate install` їхні юніти не змінює.
"""

from collections.abc import Sequence

from application.install.service_units import (
    FLARESOLVERR,
    PROWLARR,
    QBITTORRENT,
    TORRSERVER,
)
from application.ports.host import Host

JELLYFIN = "jellyfin.service"
# Служба Postgres у Debian — екземпляр шаблону (`postgresql@17-main.service`): доповнення лягає на шаблон.
POSTGRES_TEMPLATE = "postgresql@.service"
POSTGRES_INSTANCE_PATTERN = "postgresql@*"
DROPIN_NAME = "10-slate-accounting.conf"
DROPIN_TEXT = """[Service]
IOAccounting=yes
IPAccounting=yes
"""
# Екземпляр Postgres сам у `system-postgresql.slice`: після `daemon-reload` мережа повертається лише тоді, коли в тій
# самій групі стартує інша служба. У `system.slice` це щохвилини робить `slate-torrserver-watch`.
POSTGRES_DROPIN_TEXT = """[Service]
Slice=system.slice
IOAccounting=yes
IPAccounting=yes
"""
_DROPIN_MODE = 0o644
_UNIT_DIR = "/etc/systemd/system"
# Лічильники, яких systemd не віддає (`[not set]`), поки облік у службі не діє.
_PROBE = "--property=Id,ActiveState,ControlGroup,IOReadBytes,IPIngressBytes"
_NOT_SET = "[not set]"
# Групу Postgres systemd міняє лише з перезапуску; поки екземпляр у старій, мережа після `daemon-reload` не повертається.
_OLD_POSTGRES_GROUP = "/system-postgresql.slice/"


def dropin_path(unit: str) -> str:
    return f"{_UNIT_DIR}/{unit}.d/{DROPIN_NAME}"


def accounted_units(slate_units: Sequence[str]) -> tuple[str, ...]:
    """Служби з доповненням: сусідні апки й служби slate, які передав виклик."""
    return (
        JELLYFIN,
        TORRSERVER,
        QBITTORRENT,
        PROWLARR,
        FLARESOLVERR,
        POSTGRES_TEMPLATE,
        *slate_units,
    )


def write_dropins(host: Host, slate_units: Sequence[str]) -> None:
    """Пише доповнення; юніти перечитує викликач (`reload_units`)."""
    for unit in accounted_units(slate_units):
        text = POSTGRES_DROPIN_TEXT if unit == POSTGRES_TEMPLATE else DROPIN_TEXT
        host.write_file(dropin_path(unit), text, mode=_DROPIN_MODE)


def units_to_restart(host: Host, slate_units: Sequence[str]) -> tuple[str, ...]:
    """Працюючі служби, у яких облік ще не діє: systemd вмикає його лише з (пере)запуску служби."""
    listing = host.run(
        (
            "systemctl",
            "list-units",
            "--all",
            "--plain",
            "--no-legend",
            "--no-pager",
            POSTGRES_INSTANCE_PATTERN,
        )
    )
    instances = [line.split()[0] for line in listing.splitlines() if line.strip()]
    units = [
        unit for unit in accounted_units(slate_units) if unit != POSTGRES_TEMPLATE
    ] + instances
    shown = host.run(("systemctl", "show", _PROBE, *units))
    stale = []
    for block in shown.split("\n\n"):
        properties = dict(
            line.partition("=")[::2] for line in block.splitlines() if "=" in line
        )
        if properties.get("ActiveState") != "active":
            continue
        # `[no data]` — тимчасово після `daemon-reload`, облік діє: перезапуск не потрібен.
        unit = properties["Id"]
        in_old_group = unit in instances and _OLD_POSTGRES_GROUP in properties.get(
            "ControlGroup", ""
        )
        if in_old_group or _NOT_SET in (
            properties.get("IOReadBytes"),
            properties.get("IPIngressBytes"),
        ):
            stale.append(unit)
    return tuple(stale)


def restart_advice(units: Sequence[str]) -> str | None:
    if not units:
        return None
    names = " ".join(units)
    return (
        "Облік диска й мережі почне діяти в працюючих службах лише після їхнього перезапуску; "
        "slate install їх не перезапускає. Перезапусти, коли зручно: "
        f"sudo systemctl restart {names}"
    )
