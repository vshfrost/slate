"""Доступ до Prowlarr з борди: один дозвіл на браузер, що живе, доки борда подає сигнал."""

from collections.abc import Callable
from datetime import datetime, timedelta

from application.ports.clock import Clock

# Скільки дозвіл живе без сигналу: браузер сповільнює фонові вкладки, тож сигнал може йти рідко.
LEASE = timedelta(minutes=3)


class BoardAccess:
    def __init__(self, clock: Clock, new_token: Callable[[], str]) -> None:
        self._clock = clock
        self._new_token = new_token
        self._until: dict[str, datetime] = {}

    def grant(self) -> str:
        """Новий дозвіл для браузера, що натиснув; повертає його ключ."""
        self._forget_expired()
        token = self._new_token()
        self._until[token] = self._clock.now() + LEASE
        return token

    def keep(self, token: str) -> bool:
        """Сигнал борди: продовжує дозвіл. `False` — дозволу нема чи він закінчився."""
        if not self.allows(token):
            return False
        self._until[token] = self._clock.now() + LEASE
        return True

    def revoke(self, token: str) -> None:
        self._until.pop(token, None)

    def allows(self, token: str | None) -> bool:
        if token is None:
            return False
        until = self._until.get(token)
        if until is None:
            return False
        if until <= self._clock.now():
            del self._until[token]
            return False
        return True

    def _forget_expired(self) -> None:
        now = self._clock.now()
        for token in [token for token, until in self._until.items() if until <= now]:
            del self._until[token]
