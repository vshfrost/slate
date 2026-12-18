"""Огляд теки старого агента для майстра `slate setup`."""

from application.ports.setup import LegacyFolder


def inspect_folder(folder: str) -> LegacyFolder:
    raise NotImplementedError
