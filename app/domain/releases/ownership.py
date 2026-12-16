"""Hash роздачі й позначка «вже є» (чисті функції)."""

from collections.abc import Mapping, Set


def magnet_hash(link: str) -> str:
    return ""


def owned_label(
    info_hash: str, streaming: Set[str], downloads: Mapping[str, float]
) -> str:
    return "?"
