"""Які дії є в slate і яка роль потрібна для кожної."""

from collections.abc import Mapping
from enum import StrEnum

from domain.identity.role import Role


class Action(StrEnum):
    VERSION = "version"
    SEARCH = "search"  # будь-який текст, що не команда
    PAGE = "page"  # «◀️ ▶️» під результатом пошуку
    PICK = "pick"  # номер роздачі, яку рядок не радить: питання «стрім, скачати чи ні»
    WAIT = "wait"  # «⏳ Чекати» і `/wait`
    STREAM = "stream"  # номер із ▶️ і «▶️ Стрім» у питанні
    DOWNLOAD = "download"  # номер із ⬇️ і «⬇️ Скачати» у питанні
    STREAM_YES = "stream_yes"  # «Так» під питанням про заміну скачаного стрімом
    ITEM = "item"  # назва скачування в `/now`: картка
    REMOVE = (
        "remove"  # «🗑 З файлами», «🗑 Лише торент» і «🗑 Прибрати» в картці скачування
    )
    REMOVE_YES = "remove_yes"  # «Так» під питанням про видалення
    NOW = "now"  # `/now`, гортання, «← До списку» і «Ні» під питанням про прибирання
    STREAM_CARD = "stream_card"  # назва стріму в `/now`: картка
    DROP = "drop"  # «🗑 Прибрати» в картці стріму
    DROP_YES = "drop_yes"  # «Так» під питанням про стрім
    UNWAIT = "unwait"  # «🗑» у `/wait`
    WAIT_STREAM = "wait_stream"  # «стрімити» під повідомленням листа
    WAIT_DOWNLOAD = "wait_download"  # «скачати» там само
    WAIT_KEEP = "wait_keep"  # «Ще чекаємо»
    WAIT_FOLLOW = "wait_follow"  # «Стежити далі» під повідомленням, що роздачу додано
    WAIT_STOP = "wait_stop"  # «Припинити стеження» там само
    WAIT_RETRY = "wait_retry"  # «Повторити» під повідомленням, що роздачу не додано
    WAIT_CONDITIONS = "wait_conditions"  # «Змінити умови» там само
    WAIT_ADD = "wait_add"  # «Так» і вибраний варіант у питанні перед листом очікування
    WAIT_NONE = "wait_none"  # «Ні» і «Жоден» там само
    WATCHED = "watched"  # `/watched` і гортання
    NOTE = "note"  # «📝 нотатка»
    LOG = "log"  # `/log` і гортання журналу
    SERIES = "series"  # `/series`
    UNWATCH = "unwatch"  # «перестати стежити»
    STALE_KEEP = "stale_keep"  # «Стежити далі» під питанням про застарілу роздачу
    STALE_STOP = "stale_stop"  # «Припинити стеження» там само
    STALE_FIND = "stale_find"  # «Знайти іншу роздачу» там само
    TITLE = "title"  # тайтл у списку перед пошуком і «Шукати за текстом»


ACTION_ROLES: Mapping[Action, Role] = {
    **dict.fromkeys(Action, Role.USER),
    # user — усе, крім «перестати стежити». Нотатку тайтла пише будь-хто, хто має доступ до чату.
    Action.UNWATCH: Role.ADMIN,
    Action.STALE_STOP: Role.ADMIN,
}


def allowed(
    role: Role, action: Action, policy: Mapping[Action, Role] = ACTION_ROLES
) -> bool:
    """Роль може виконати дію, якщо вона не нижча за потрібну. Дії без запису в політиці заборонені всім."""
    required = policy.get(action)
    return required is not None and role.satisfies(required)
