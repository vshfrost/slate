"""Користувач Jellyfin `tv` і текст «що ввести на телевізорі»; без прив'язки до кроків майстра."""

from collections.abc import Callable

from application.ports.setup import JellyfinServers

TV_USER = "tv"
SHOWN_ONCE = "Пароль показаний один раз; загубиш — виконай slate tv ще раз."
SEPARATOR = "-" * 31
UNCHANGED_PASSWORD = "той самий, що й раніше; новий дасть slate tv"  # noqa: S105 — текст, не секрет
HIDDEN_PASSWORD = "******"  # noqa: S105 — зірочки замість невідомого пароля


NO_BOARD = "Борда ще не налаштована: slate setup api"


def address_lines(ip: str, port: str, board_port: str | None) -> list[str]:
    """Адреса борди для комп'ютера й адреса Jellyfin для телевізора; борди нема — підказка замість адреси."""
    board = (
        f"На цьому комп'ютері: http://{ip}:{board_port}/" if board_port else NO_BOARD
    )
    return [board, f"На телевізорі: http://{ip}:{port}"]


def setup_block(
    ip: str, port: str, password: str | None, board_port: str | None
) -> list[str]:
    """Кінець `slate setup`: два порожні рядки, лінія й дані для входу; `None` — пароль не змінювався."""
    lines = [
        "",
        "",
        SEPARATOR,
        *address_lines(ip, port, board_port),
        f"Ім'я користувача: {TV_USER}",
    ]
    if password is None:
        return [*lines, f"Пароль: {UNCHANGED_PASSWORD}"]
    return [*lines, f"Пароль: {password}", "", SHOWN_ONCE]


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
