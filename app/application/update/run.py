"""`slate update`: знайти реліз, перевірити суму, поставити поруч, перемкнути, мігрувати, перезапустити."""

from contextlib import suppress
from dataclasses import dataclass
from typing import Literal

from application.ports.updates import (
    InstallFailed,
    MigrationFailed,
    ReleaseFeed,
    ReleaseNotFound,
    ReleaseStore,
    RestartFailed,
    Services,
)
from application.update.versions import version_key

Status = Literal[
    "up_to_date",
    "updated",
    "checksum_mismatch",
    "install_failed",
    "migration_failed",
    "restart_failed",
    "not_found",
    "not_installed",
]

# Скільки версій лишається після оновлення: нова (активна) і попередня.
KEPT_VERSIONS = 2


@dataclass(frozen=True)
class UpdateResult:
    status: Status
    text: str


class UpdateSlate:
    def __init__(
        self, feed: ReleaseFeed, store: ReleaseStore, services: Services
    ) -> None:
        self._feed = feed
        self._store = store
        self._services = services

    def execute(self, version: str | None = None) -> UpdateResult:
        """Без `version` ставить останній реліз, якщо він новіший за встановлений.

        Будь-яка помилка до перемикання лишає все як було; після невдалої міграції `current` повертається.
        """
        store = self._store
        previous = store.active()
        if previous is None:
            return UpdateResult(
                "not_installed",
                "slate не встановлено: спершу запусти install.sh з архіву релізу",
            )
        target = version or self._feed.latest()
        if target == previous or (
            version is None and version_key(target) <= version_key(previous)
        ):
            return UpdateResult("up_to_date", f"оновлень немає, стоїть {previous}")
        already_there = target in store.installed()
        failure = self._fetch_and_install(target, previous)
        if failure is not None:
            return failure
        store.activate(target)
        try:
            self._services.migrate()
        except MigrationFailed:
            self._roll_back(previous, target, keep=already_there)
            return UpdateResult(
                "migration_failed", f"міграція не пройшла, повернуто {previous}"
            )
        try:
            self._services.restart()
        except RestartFailed:
            self._roll_back(previous, target, keep=already_there)
            return UpdateResult(
                "restart_failed", f"перезапуск не вдався, повернуто {previous}"
            )
        self._prune(target)
        return UpdateResult("updated", f"оновлено до {target}")

    def _roll_back(self, previous: str, target: str, *, keep: bool) -> None:
        """Повертає `current` на `previous`; версію, яку поставив цей запуск, прибирає."""
        self._store.activate(previous)
        if not keep:
            self._store.remove(target)
        # Стара версія лишається активною навіть якщо й цей перезапуск не вдався.
        with suppress(RestartFailed):
            self._services.restart()

    def _fetch_and_install(self, target: str, previous: str) -> UpdateResult | None:
        """`None` — версія стоїть поруч; інакше причина, чому ні (стара версія не чіпана)."""
        try:
            with self._feed.download(target) as download:
                if self._store.checksum(download.path) != download.sha256:
                    return UpdateResult(
                        "checksum_mismatch",
                        f"контрольна сума не збігається, оновлення скасовано, стоїть {previous}",
                    )
                self._store.install(target, download.path)
        except ReleaseNotFound:
            return UpdateResult("not_found", f"версії {target} немає в релізах")
        except InstallFailed:
            return UpdateResult(
                "install_failed", f"не вдалося поставити {target}, стоїть {previous}"
            )
        return None

    def _prune(self, active: str) -> None:
        others = sorted(
            (name for name in self._store.installed() if name != active),
            key=version_key,
        )
        for name in others[: -(KEPT_VERSIONS - 1)]:
            self._store.remove(name)
