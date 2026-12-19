"""Користувач Jellyfin `tv` і текст «що ввести на телевізорі»; без прив'язки до кроків майстра."""

from collections.abc import Callable

from application.ports.setup import JellyfinServers

TV_USER = "tv"
LOST_HINT = "Загубив? Виконай: slate tv"


def access_lines(ip: str, port: str, password: str | None) -> list[str]:
    """Адреси, логін і пароль (лише коли його щойно створено) для застосунку Jellyfin на ТВ."""
    lines = [
        f"На цьому комп'ютері: http://localhost:{port}",
        f"На телевізорі: http://{ip}:{port}",
        f"Логін: {TV_USER}",
    ]
    if password:
        lines.append(f"Пароль: {password}")
    lines.append(LOST_HINT)
    return lines


def ensure_tv(
    jellyfin: JellyfinServers, url: str, token: str, new_pin: Callable[[], str]
) -> str | None:
    """Створює `tv`, якщо його нема; повертає пароль лише новоствореного. Наявного не чіпає."""
    if TV_USER in jellyfin.user_names(url, token):
        return None
    password = new_pin()
    jellyfin.create_user(url, token, TV_USER, password)
    return password


def renew_tv(
    jellyfin: JellyfinServers, url: str, token: str, new_pin: Callable[[], str]
) -> str:
    """Новий пароль `tv` (старий не діє); користувача нема — створюється."""
    password = new_pin()
    if TV_USER in jellyfin.user_names(url, token):
        jellyfin.set_user_password(url, token, TV_USER, password)
    else:
        jellyfin.create_user(url, token, TV_USER, password)
    return password
