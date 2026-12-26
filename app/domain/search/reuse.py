"""Коли той самий запит бере готовий пошук: ключ пошуку й скільки він свіжий."""

from collections.abc import Collection


def reuse_key(
    query: str,
    *,
    languages: Collection[str],
    min_quality: str,
    screeners: bool,
    disabled_trackers: Collection[str],
) -> str:
    """Однаковий ключ — однаковий пошук: регістр і зайві пробіли в запиті не важать, зміна налаштувань пошуку важить."""
    raise NotImplementedError
