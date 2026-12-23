"""Що з веб-інтерфейсу qBittorrent борда пускає: лише черга, пауза, продовження й обмеження швидкості."""


def is_allowed(method: str, target: str) -> bool:
    """Чи можна переслати запит браузера (метод і шлях із запитом) у qBittorrent."""
    raise NotImplementedError
