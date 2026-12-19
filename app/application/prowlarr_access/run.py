"""`slate prowlarr`: відкрити Prowlarr для домашньої мережі й закрити знову."""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.setup import Firewall, ProwlarrAccess, SettingsFile

PROWLARR_PORT = 9696
LOCAL_ONLY = "127.0.0.1"
EVERYWHERE = "*"


@dataclass(frozen=True)
class AccessResult:
    ok: bool
    text: str


class ProwlarrDoor:
    def __init__(
        self,
        settings: SettingsFile,
        prowlarr: ProwlarrAccess,
        firewall: Firewall,
        *,
        is_root: Callable[[], bool],
    ) -> None:
        self._settings = settings
        self._prowlarr = prowlarr
        self._firewall = firewall
        self._is_root = is_root

    def open(self) -> AccessResult:
        raise NotImplementedError

    def close(self) -> AccessResult:
        raise NotImplementedError
