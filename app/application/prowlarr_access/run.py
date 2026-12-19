"""`slate prowlarr`: відкрити Prowlarr для домашньої мережі й закрити знову.

Закритий Prowlarr слухає лише 127.0.0.1 (так і з вимкненим ufw); відкритий — усі адреси, але ufw пускає лише домашню мережу.
"""

from collections.abc import Callable
from dataclasses import dataclass

from application.ports.setup import (
    Firewall,
    FirewallRule,
    ProwlarrAccess,
    SettingsFile,
)
from application.setup.steps import (
    LAN_CIDR,
    LAN_IP,
    PROWLARR_API_KEY,
    PROWLARR_PASSWORD,
    PROWLARR_USER,
)
from application.setup.wizard import SetupError

PROWLARR_PORT = 9696
LOCAL_ONLY = "127.0.0.1"
EVERYWHERE = "*"
CLOSE_COMMAND = "slate prowlarr --close"

_NOT_ROOT = (
    "slate prowlarr змінює Prowlarr і фаєрвол: запусти від root (sudo slate prowlarr)"
)
_NOT_SET_UP = "slate ще не налаштований (нема мережі чи ключа Prowlarr у slate.env). Що зробити: slate setup"
_NOT_STARTED = (
    "Prowlarr не запустився після зміни. Причина в журналі: journalctl -u prowlarr -n 50. "
    "Виправ і запусти: systemctl restart prowlarr. Повернути, як було: {undo}"
)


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
        return self._guarded(self._open)

    def close(self) -> AccessResult:
        return self._guarded(self._close)

    def _guarded(
        self, action: Callable[[dict[str, str]], AccessResult]
    ) -> AccessResult:
        if not self._is_root():
            return AccessResult(False, _NOT_ROOT)
        values = dict(self._settings.read())
        if not all(values.get(key) for key in (LAN_IP, LAN_CIDR, PROWLARR_API_KEY)):
            return AccessResult(False, _NOT_SET_UP)
        try:
            return action(values)
        except SetupError as error:
            return AccessResult(False, str(error))

    def _open(self, values: dict[str, str]) -> AccessResult:
        rule = FirewallRule(values[LAN_CIDR], PROWLARR_PORT)
        if self._prowlarr.set_bind_address(EVERYWHERE) and not self._prowlarr.restart():
            return AccessResult(False, _NOT_STARTED.format(undo=CLOSE_COMMAND))
        if not self._firewall.has_rule(rule):
            self._firewall.allow(rule)
        lines = [
            f"Prowlarr відкрито для домашньої мережі ({rule.source}).",
            f"Адреса: http://{values[LAN_IP]}:{PROWLARR_PORT}",
        ]
        password = values.get(PROWLARR_PASSWORD)
        if password:
            lines += [
                f"Логін: {values.get(PROWLARR_USER, '')}",
                f"Пароль: {password}",
            ]
        else:
            lines.append(
                "Вхід у Prowlarr ви задали самі: slate не знає пароля, використай свій."
            )
        lines.append(f"Закрити доступ: {CLOSE_COMMAND}")
        return AccessResult(True, "\n".join(lines))

    def _close(self, values: dict[str, str]) -> AccessResult:
        rule = FirewallRule(values[LAN_CIDR], PROWLARR_PORT)
        already = self._prowlarr.bind_address() == LOCAL_ONLY
        if self._prowlarr.set_bind_address(LOCAL_ONLY) and not self._prowlarr.restart():
            return AccessResult(False, _NOT_STARTED.format(undo=CLOSE_COMMAND))
        if already and not self._firewall.has_rule(rule):
            return AccessResult(
                True, "Доступ уже закритий: Prowlarr приймає з'єднання лише з сервера."
            )
        self._firewall.delete(rule)
        return AccessResult(
            True,
            "Доступ закрито: Prowlarr приймає з'єднання лише з сервера, правило фаєрвола прибрано. "
            "Додані трекери лишились.",
        )
