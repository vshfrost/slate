"""Правила ufw."""

from collections.abc import Callable

from application.ports.setup import FirewallRule


class UfwFirewall:
    def __init__(self, run: Callable[[list[str]], str]) -> None:
        raise NotImplementedError

    def has_rule(self, rule: FirewallRule) -> bool:
        raise NotImplementedError

    def allow(self, rule: FirewallRule) -> None:
        raise NotImplementedError
