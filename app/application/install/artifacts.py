"""Закріплені завантаження: версія, адреса й SHA-256. Невідповідність суми зупиняє крок."""

from dataclasses import dataclass

from application.ports.host import ArchiveKind


@dataclass(frozen=True)
class Artifact:
    name: str
    version: str
    url: str
    sha256: str
    archive: ArchiveKind


TORRSERVER = Artifact("TorrServer", "", "", "", "file")
PROWLARR = Artifact("Prowlarr", "", "", "", "tar.gz")
FLARESOLVERR = Artifact("FlareSolverr", "", "", "", "tar.gz")
DOVI_TOOL = Artifact("dovi_tool", "", "", "", "tar.gz")
JELLYFIN_KEY = Artifact("Jellyfin (ключ репозиторію)", "", "", "", "file")

PINNED: dict[str, Artifact] = {
    "torrserver": TORRSERVER,
    "prowlarr": PROWLARR,
    "flaresolverr": FLARESOLVERR,
    "dovi-tool": DOVI_TOOL,
    "jellyfin-key": JELLYFIN_KEY,
}
