"""Кроки майстра: мережа, теки, фаєрвол."""

from collections.abc import Sequence

from application.ports.setup import Firewall, Folders, Network
from application.setup.wizard import Step

LAN_IP = "SLATE_LAN_IP"
LAN_CIDR = "SLATE_LAN_CIDR"
JELLYFIN_PORT = "SLATE_JELLYFIN_PORT"
TORRSERVER_PORT = "SLATE_TORRSERVER_PORT"
MEDIA_DIR = "SLATE_MEDIA_DIR"
DOWNLOADS_DIR = "SLATE_DOWNLOADS_DIR"
STRM_DIR = "SLATE_STRM_DIR"
QBIT_GROUP = "SLATE_QBIT_GROUP"


def build_steps(
    network: Network,
    folders: Folders,
    firewall: Firewall,
    *,
    service_user: str = "slate",
) -> Sequence[Step]:
    raise NotImplementedError
