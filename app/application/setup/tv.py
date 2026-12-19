"""`slate tv`: дані для телевізора й, за згодою, новий пароль користувача `tv`."""

from collections.abc import Callable

from application.ports.setup import JellyfinServers, Network, Prompter, SettingsFile


class ShowTv:
    def __init__(
        self,
        settings: SettingsFile,
        network: Network,
        jellyfin: JellyfinServers,
        prompter: Prompter,
        new_pin: Callable[[], str],
    ) -> None:
        raise NotImplementedError

    def execute(self) -> None:
        raise NotImplementedError
