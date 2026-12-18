"""Результат `slate doctor`: рядки перевірок, текст і код виходу."""

from dataclasses import dataclass, field
from typing import Literal

Level = Literal["ok", "warning", "problem"]

_MARKS: dict[Level, str] = {
    "ok": "ок",
    "warning": "попередження",
    "problem": "проблема",
}
_MARK_WIDTH = 14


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
        """Проблема або неможливість перевірити → 1; самі попередження → 0."""
        return int(bool(self.fatal) or any(f.level == "problem" for f in self.findings))

    def render(self) -> str:
        if self.fatal:
            return self.fatal
        lines: list[str] = []
        for finding in self.findings:
            text = (
                f"{finding.title}: {finding.detail}"
                if finding.detail
                else finding.title
            )
            lines.append(f"{_MARKS[finding.level]:<{_MARK_WIDTH}}{text}")
            if finding.advice:
                lines.append(f"{'':<{_MARK_WIDTH}}що зробити: {finding.advice}")
        return "\n".join(lines)
