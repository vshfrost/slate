"""Результат `slate doctor`: рядки перевірок, текст і код виходу."""

from dataclasses import dataclass, field
from typing import Literal

Level = Literal["ok", "warning", "problem"]


@dataclass(frozen=True, slots=True)
class Finding:
    level: Level
    title: str
    detail: str = ""
    # Для попередження й проблеми: що зробити (команда або дія).
    advice: str = ""


@dataclass(frozen=True, slots=True)
class Report:
    findings: list[Finding] = field(default_factory=list)
    # Перевірки неможливі (не root, нема slate.env): лише це повідомлення.
    fatal: str = ""

    @property
    def exit_code(self) -> int:
        raise NotImplementedError

    def render(self) -> str:
        raise NotImplementedError
