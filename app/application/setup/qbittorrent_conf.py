"""`qBittorrent.conf`: логін, пароль (PBKDF2), адреса й порт веб-інтерфейсу, тека збереження."""

import base64
import hashlib
import re

_ITERATIONS = 100_000  # так хешує пароль сам qBittorrent
_KEY_BYTES = 64
_PASSWORD_KEY = "WebUI\\Password_PBKDF2"  # noqa: S105 — назва ключа, не секрет
_STORED = re.compile(r'^"?@ByteArray\(([^:()]+):([^:()]+)\)"?$')


def _derive(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac(
        "sha512", password.encode(), salt, _ITERATIONS, dklen=_KEY_BYTES
    )


def hash_password(password: str, salt: bytes) -> str:
    """Рядок `@ByteArray(сіль:хеш)` для `WebUI\\Password_PBKDF2`."""
    salt_b64 = base64.b64encode(salt).decode()
    hash_b64 = base64.b64encode(_derive(password, salt)).decode()
    return f"@ByteArray({salt_b64}:{hash_b64})"


def _matches(stored: str, password: str) -> bool:
    found = _STORED.match(stored.strip())
    if not found:
        return False
    try:
        salt = base64.b64decode(found.group(1), validate=True)
        expected = base64.b64decode(found.group(2), validate=True)
    except ValueError:
        return False
    return _derive(password, salt) == expected


def _section_end(lines: list[str], start: int) -> int:
    return next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith("[")),
        len(lines),
    )


def _get(lines: list[str], section: str, key: str) -> str | None:
    header = f"[{section}]"
    if header not in lines:
        return None
    start = lines.index(header)
    for line in lines[start + 1 : _section_end(lines, start)]:
        name, sep, value = line.partition("=")
        if sep and name.strip() == key:
            return value.strip()
    return None


def _set(lines: list[str], section: str, key: str, value: str) -> None:
    header = f"[{section}]"
    if header not in lines:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [header, f"{key}={value}"]
        return
    start = lines.index(header)
    end = _section_end(lines, start)
    for index in range(start + 1, end):
        if lines[index].partition("=")[0].strip() == key:
            lines[index] = f"{key}={value}"
            return
    # Нове значення — після останнього рядка розділу, перед порожніми рядками.
    while end - 1 > start and not lines[end - 1].strip():
        end -= 1
    lines.insert(end, f"{key}={value}")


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
    lines = (existing or "").splitlines()
    stored = _get(lines, "Preferences", _PASSWORD_KEY)
    # Той самий пароль → лишається наявний хеш, тож конфіг не змінюється й qBittorrent не перезапускають.
    hashed = (
        stored
        if stored and _matches(stored, password)
        else f'"{hash_password(password, salt)}"'
    )
    # Веб-інтерфейс слухає лише сервер: з мережі до нього йде тільки проксі борди зі своїм переліком дій (docs/qbittorrent-board.md).
    _set(lines, "Preferences", "WebUI\\Address", "127.0.0.1")
    _set(lines, "Preferences", "WebUI\\Port", str(port))
    _set(lines, "Preferences", "WebUI\\Username", user)
    _set(lines, "Preferences", _PASSWORD_KEY, hashed)
    _set(lines, "Preferences", "Downloads\\SavePath", save_path)
    _set(lines, "BitTorrent", "Session\\DefaultSavePath", save_path)
    return "\n".join(lines) + "\n"
