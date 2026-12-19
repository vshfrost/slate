"""Сон ноутбука при закритті кришки: налаштування systemd-logind."""

from collections.abc import Callable
from pathlib import Path


class LocalPower:
    def __init__(
        self,
        *,
        conf_dir: Path | None = None,
        acpi_lid: Path | None = None,
        input_class: Path | None = None,
        reload: Callable[[], None] | None = None,
    ) -> None:
        raise NotImplementedError

    def has_lid(self) -> bool:
        raise NotImplementedError

    def keep_awake_when_closed(self) -> None:
        raise NotImplementedError
