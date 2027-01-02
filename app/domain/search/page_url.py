"""Адреса сторінки роздачі на трекері: без ключів і сесій, лише http(s) (чиста функція)."""

from urllib.parse import unquote_plus, urlsplit

_SECRET_PARAMS = frozenset({"sid", "passkey", "apikey", "token", "auth", "key"})


def safe_page_url(raw: object) -> str:
    """Безпечна адреса сторінки роздачі; порожньо — адреси нема або її не можна показувати.

    Прибирає параметри `sid`, `passkey`, `apikey`, `token`, `auth`, `key` (будь-який регістр); решту адреси не чіпає.
    """
    if not isinstance(raw, str):
        return ""
    address = raw.strip()
    try:
        parts = urlsplit(address)
    except ValueError:
        return ""
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return ""
    if "@" in parts.netloc:  # логін чи пароль в адресі
        return ""
    before, hash_mark, fragment = address.partition("#")
    path, _, query = before.partition("?")
    kept = [pair for pair in query.split("&") if _name_of(pair) not in _SECRET_PARAMS]
    if not kept or kept == [""]:
        return f"{path}{hash_mark}{fragment}"
    return f"{path}?{'&'.join(kept)}{hash_mark}{fragment}"


def _name_of(pair: str) -> str:
    return unquote_plus(pair.partition("=")[0]).strip().casefold()
