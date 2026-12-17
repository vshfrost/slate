"""Які дії є в slate і яка роль потрібна для кожної."""

from collections.abc import Mapping
from enum import StrEnum

from domain.identity.role import Role


class Action(StrEnum):
    VERSION = "version"
    SEARCH = "search"  # будь-який текст, що не команда
    PAGE = "page"  # «◀️ ▶️» під результатом пошуку
    PICK = "pick"  # номер роздачі
    WAIT = "wait"  # «⏳ Чекати» і `/wait`
    CHECK = "check"  # «🔎 Перевірити» на картці
    STREAM = "stream"  # «▶️ Стрім»
    DOWNLOAD = "download"  # «⬇️ Скачати»
    DOWNLOADS = "downloads"  # `/downloads`
    ITEM = "item"  # номер у списку скачувань
    REMOVE = "remove"  # «🧹 Видалити з файлами» і «лише торент»
    REMOVE_YES = "remove_yes"  # «Так» під питанням про видалення
    NOW = "now"  # `/now` і «Ні» під питанням про стрім
    DROP = "drop"  # «🗑» біля стріму
    DROP_YES = "drop_yes"  # «Так» під питанням про стрім
    UNWAIT = "unwait"  # «🗑» у `/wait`
    WAIT_STREAM = "wait_stream"  # «стрімити» під повідомленням листа
    WAIT_DOWNLOAD = "wait_download"  # «скачати» там само
    WAIT_KEEP = "wait_keep"  # «Ще чекаємо»
    WATCHED = "watched"  # `/watched` і гортання
    NOTE = "note"  # «📝 нотатка»
    LOG = "log"  # `/log <назва>`
    SERIES = "series"  # `/series`
    UNWATCH = "unwatch"  # «перестати стежити»


ACTION_ROLES: Mapping[Action, Role] = {
    **dict.fromkeys(Action, Role.USER),
    # user — усе, крім нотаток, правки переглянутого й «перестати стежити».
    Action.NOTE: Role.ADMIN,
    Action.LOG: Role.ADMIN,
    Action.UNWATCH: Role.ADMIN,
}


def allowed(
    role: Role, action: Action, policy: Mapping[Action, Role] = ACTION_ROLES
) -> bool:
    """Роль може виконати дію, якщо вона не нижча за потрібну. Дії без запису в політиці заборонені всім."""
    required = policy.get(action)
    return required is not None and role.satisfies(required)
