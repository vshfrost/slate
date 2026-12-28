"""Серії сезону в журналі: скільки є, скільки має бути й чи можна оновлювати роздачу."""

from application.ports.searches import SearchRow


def update_link(row: SearchRow) -> tuple[str, str]:
    """Лінк, за яким топік віддає свіжий `.torrent`, і причина, чому його нема (`magnet`, `own_torrent`)."""
    raise NotImplementedError
