"""Розбір тексту з чату в дію: `/version`, `/VERSION арг` → VERSION."""

from domain.identity.access import Action


def parse_command(text: str) -> Action | None:
    return None
