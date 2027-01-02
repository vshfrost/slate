"""Трекери на борді: перелік зі станом і перевірка одного трекера без повторного введення пароля."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from application.ports.clock import Clock
from application.ports.media import (
    CheckTimedOut,
    Indexer,
    IndexUnavailable,
    TrackerChecks,
)
from application.search.trackers import is_disabled
from application.settings.desk import CurrentSettings
from domain.settings.errors import CheckRunning, ProwlarrDown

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


REASONS: dict[Status, str] = {
    "ok": "Трекер відповідає.",
    "failed": "Prowlarr не зміг перевірити трекер. Перевір логін, пароль і адресу трекера в Prowlarr.",
    "timeout": "Трекер не відповів за 30 секунд. Спробуй пізніше.",
    "gone": "Prowlarr уже не знає цього трекера. Онови список.",
    "off": "Трекер вимкнений у Prowlarr. Спершу ввімкни його там.",
}
DISABLED_IN_PROWLARR = "Трекер вимкнений у Prowlarr"
BLOCKED = "Prowlarr тимчасово не питає цей трекер: він відповідав із помилками"
RUNNING = "Перевірка вже йде: дочекайся її кінця"
PROWLARR_DOWN = "Prowlarr не відповідає: трекери зараз не перевірити"
PRIVACY: dict[str, Literal["public", "semi_private", "private"]] = {
    "public": "public",
    "semiPrivate": "semi_private",
}


@dataclass(kw_only=True)
class TrackerBoard:
    checks: TrackerChecks
    settings: CurrentSettings
    clock: Clock
    _running: bool = field(default=False, init=False)

    async def listing(self) -> list[TrackerRow] | None:
        """`None` — Prowlarr не відповів."""
        try:
            indexers = await self.checks.indexers()
        except IndexUnavailable:
            return None
        disabled = (await self.settings.current()).disabled_trackers
        now = self.clock.now()
        rows = [
            TrackerRow(
                id=one.id,
                name=one.name,
                privacy=PRIVACY.get(one.privacy, "private"),
                enabled=not is_disabled(one.name, disabled),
                problem=_problem(one, now),
            )
            for one in indexers
        ]
        return sorted(rows, key=lambda row: row.name.casefold())

    async def test(self, tracker_id: int) -> CheckResult:
        """Одна перевірка за раз: друга під час першої — `CheckRunning`. Невдалу не повторюємо."""
        if self._running:
            raise CheckRunning(RUNNING)
        self._running = True
        try:
            status = await self._check(tracker_id)
        finally:
            self._running = False
        return CheckResult(status=status, reason=REASONS[status])

    async def _check(self, tracker_id: int) -> Status:
        try:
            return await self.checks.check(tracker_id)
        except CheckTimedOut:
            return "timeout"
        except IndexUnavailable:
            raise ProwlarrDown(PROWLARR_DOWN) from None


def _problem(one: Indexer, now: datetime) -> str | None:
    if not one.enabled:
        return DISABLED_IN_PROWLARR
    if one.blocked_till is not None and one.blocked_till > now:
        return BLOCKED
    return None
