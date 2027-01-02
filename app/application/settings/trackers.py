"""Трекери на борді: перелік зі станом і перевірка одного трекера без повторного введення пароля."""

from dataclasses import dataclass
from typing import Literal

from application.ports.clock import Clock
from application.ports.media import TrackerChecks
from application.settings.desk import CurrentSettings

Status = Literal["ok", "failed", "timeout", "gone", "off"]


@dataclass(frozen=True, slots=True, kw_only=True)
class TrackerRow:
    id: int
    name: str
    privacy: Literal["public", "semi_private", "private"]
    enabled: bool
    problem: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckResult:
    status: Status
    reason: str


@dataclass(kw_only=True)
class TrackerBoard:
    checks: TrackerChecks
    settings: CurrentSettings
    clock: Clock

    async def listing(self) -> list[TrackerRow] | None:
        """`None` — Prowlarr не відповів."""
        raise NotImplementedError

    async def test(self, tracker_id: int) -> CheckResult:
        raise NotImplementedError
