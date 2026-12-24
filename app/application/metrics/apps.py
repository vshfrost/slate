"""Апки, про які розповідає `/metrics`: мітка `app` → служба systemd."""

from application.install.accounting import JELLYFIN
from application.install.service_units import (
    FLARESOLVERR,
    PROWLARR,
    QBITTORRENT,
    TORRSERVER,
)
from application.install.services import API, TELEGRAM, WORKER

# У Debian служба Postgres має версію в назві (`postgresql@17-main.service`): її знаходять, а не прописують.
POSTGRES = "postgres"

UNITS = {
    "jellyfin": JELLYFIN,
    "torrserver": TORRSERVER,
    "qbittorrent": QBITTORRENT,
    "prowlarr": PROWLARR,
    "flaresolverr": FLARESOLVERR,
    "slate-api": API,
    "slate-worker": WORKER,
    "slate-telegram": TELEGRAM,
}
TORRSERVER_APP = "torrserver"
