"""Закріплені завантаження: версія, адреса й SHA-256. Невідповідність суми зупиняє крок.

Нова версія: взяти її з релізу на GitHub, скачати файл і перерахувати `sha256sum`; змінити версію, адресу й суму разом.
"""

from dataclasses import dataclass

from application.ports.host import ArchiveKind


@dataclass(frozen=True)
class Artifact:
    name: str
    version: str
    url: str
    sha256: str
    archive: ArchiveKind


TORRSERVER = Artifact(
    "TorrServer",
    "MatriX.152",
    "https://github.com/YouROK/TorrServer/releases/download/MatriX.152/TorrServer-linux-amd64",
    "0bb8209079ce8a4babe0ff07f3b92cea01bfe93c8741ecdc1b62d6e250e457bb",
    "file",
)
PROWLARR = Artifact(
    "Prowlarr",
    "3.1.0.5799",
    "https://github.com/Prowlarr/Prowlarr/releases/download/v3.1.0.5799/Prowlarr.master.3.1.0.5799.linux-core-x64.tar.gz",
    "e9c66fd3d2c5e94ca51e2495eb9e99ee16004dc396cac4e74905d1408fe31767",
    "tar.gz",
)
FLARESOLVERR = Artifact(
    "FlareSolverr",
    "3.5.2",
    "https://github.com/FlareSolverr/FlareSolverr/releases/download/v3.5.2/flaresolverr_linux_x64.tar.gz",
    "84f6df48849b2e1742692841805c4f284118fe4e2798b49d3a78159e89a46a91",
    "tar.gz",
)
DOVI_TOOL = Artifact(
    "dovi_tool",
    "2.3.4",
    "https://github.com/quietvoid/dovi_tool/releases/download/2.3.4/dovi_tool-2.3.4-x86_64-unknown-linux-musl.tar.gz",
    "1844258e13c26607b32224bf1fa82b595d3b35949f5467405fda560daad32b3f",
    "tar.gz",
)
# Ключ apt-репозиторію Jellyfin: не з GitHub, але так само закріплений сумою.
JELLYFIN_KEY = Artifact(
    "Jellyfin (ключ репозиторію)",
    "repo-key",
    "https://repo.jellyfin.org/jellyfin_team.gpg.key",
    "a0cde241ae297fa6f0265c0bf15ce9eb9ee97c008904a59ab367a67d59532839",
    "file",
)

PINNED: dict[str, Artifact] = {
    "torrserver": TORRSERVER,
    "prowlarr": PROWLARR,
    "flaresolverr": FLARESOLVERR,
    "dovi-tool": DOVI_TOOL,
    "jellyfin-key": JELLYFIN_KEY,
}
