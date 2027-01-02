"""Адреса сторінки роздачі на трекері: без ключів і сесій, лише http(s) (чиста функція)."""

import re

_ADDRESS = re.compile(r"(?P<scheme>[A-Za-z][A-Za-z0-9+.-]*)://(?P<authority>[^/?#]*)")
_PERCENT = re.compile(r"%([0-9A-Fa-f]{2})")
_SECRET_PARAMS = frozenset({"sid", "passkey", "apikey", "token", "auth", "key"})


def safe_page_url(raw: object) -> str:
    """Безпечна адреса сторінки роздачі; порожньо — адреси нема або її не можна показувати.

    Прибирає параметри `sid`, `passkey`, `apikey`, `token`, `auth`, `key` (будь-який регістр); решту адреси не чіпає.
    """
    if not isinstance(raw, str):
        return ""
    address = raw.strip()
    found = _ADDRESS.match(address)
    if found is None or found["scheme"].lower() not in ("http", "https"):
        return ""
    authority = found["authority"]
    if "@" in authority:  # логін чи пароль в адресі
        return ""
    if not authority.rsplit(":", 1)[0].strip("[]"):  # без хоста
        return ""
    before, hash_mark, fragment = address.partition("#")
    path, _, query = before.partition("?")
    kept = [pair for pair in query.split("&") if _name_of(pair) not in _SECRET_PARAMS]
    if not kept or kept == [""]:
        return f"{path}{hash_mark}{fragment}"
    return f"{path}?{'&'.join(kept)}{hash_mark}{fragment}"


def _name_of(pair: str) -> str:
    name = pair.partition("=")[0].replace("+", " ")
    return _PERCENT.sub(lambda m: chr(int(m[1], 16)), name).strip().casefold()
