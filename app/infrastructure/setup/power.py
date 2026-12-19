"""Сон ноутбука при закритті кришки: налаштування systemd-logind."""

import subprocess
from collections.abc import Callable
from pathlib import Path

_CONF_NAME = "slate-lid.conf"
_LID_INPUT = "Lid Switch"
# Постійний файл: logind читає `logind.conf.d` при кожному запуску, тож налаштування живе й після перезавантаження.
_CONF = """[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
"""


def reload_logind() -> None:
    """HUP змушує logind перечитати конфіг, не завершуючи сесії (`restart` їх обірвав би)."""
    subprocess.run(
        ["systemctl", "kill", "-s", "HUP", "systemd-logind"],  # noqa: S607
        check=True,
    )


class LocalPower:
    def __init__(
        self,
        *,
        conf_dir: Path = Path("/etc/systemd/logind.conf.d"),
        acpi_lid: Path = Path("/proc/acpi/button/lid"),
        input_class: Path = Path("/sys/class/input"),
        reload: Callable[[], None] = reload_logind,
    ) -> None:
        self._conf_dir = conf_dir
        self._acpi_lid = acpi_lid
        self._input_class = input_class
        self._reload = reload

    def has_lid(self) -> bool:
        """Кришка є, якщо ACPI показує `LID*` або ядро має пристрій введення «Lid Switch»."""
        if self._acpi_lid.is_dir() and any(self._acpi_lid.iterdir()):
            return True
        if not self._input_class.is_dir():
            return False
        return any(
            name.read_text().strip() == _LID_INPUT
            for name in self._input_class.glob("input*/name")
        )

    def keep_awake_when_closed(self) -> None:
        self._conf_dir.mkdir(parents=True, exist_ok=True)
        target = self._conf_dir / _CONF_NAME
        if target.exists() and target.read_text() == _CONF:
            return
        target.write_text(_CONF)
        target.chmod(0o644)
        self._reload()
