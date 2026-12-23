"""Доступ до Prowlarr з борди: один дозвіл на браузер, що живе, доки борда подає сигнал."""

from collections.abc import Callable

from application.ports.clock import Clock


class BoardAccess:
    def __init__(self, clock: Clock, new_token: Callable[[], str]) -> None:
        self._clock = clock
        self._new_token = new_token

    def grant(self) -> str:
        """Новий дозвіл для браузера, що натиснув; повертає його ключ."""
        raise NotImplementedError

    def keep(self, token: str) -> bool:
        """Сигнал борди: продовжує дозвіл. `False` — дозволу нема чи він закінчився."""
        raise NotImplementedError

    def revoke(self, token: str) -> None:
        raise NotImplementedError

    def allows(self, token: str | None) -> bool:
        raise NotImplementedError
