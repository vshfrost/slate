"""`qBittorrent.conf`: логін, пароль (PBKDF2), порт веб-інтерфейсу й тека збереження."""


def hash_password(password: str, salt: bytes) -> str:
    """Рядок `@ByteArray(сіль:хеш)` для `WebUI\\Password_PBKDF2`."""
    raise NotImplementedError


def merge(  # noqa: PLR0913 — параметри конфігу
    existing: str | None,
    *,
    port: int,
    user: str,
    password: str,
    save_path: str,
    salt: bytes,
) -> str:
    """Конфіг із цими значеннями; решта рядків `existing` лишається як була."""
    raise NotImplementedError
