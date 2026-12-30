"""Тексти «▶️ Стрім»."""

from application.now import view
from application.ports.messenger import Button, OutgoingMessage
from domain.identity.access import Action

NOT_CONFIGURED = "❌ стрім не налаштовано: задай SLATE_STREAM_BASE_URL і SLATE_STRM_DIR"
NO_FILES = "TorrServer не віддав список файлів за 60 с"
NO_VIDEO = "у роздачі нема відеофайлу"
NO_EPISODES = "не розпізнав номери серій у назвах файлів"


def adding(number: int) -> OutgoingMessage:
    return OutgoingMessage(title=f"Роздача {number}", text="⏳ додаю на стрім …")


def added(title: str) -> str:
    return f"▶️ додано, за хвилину буде в Jellyfin\n{title}"


def added_without_refresh(title: str) -> str:
    return (
        "▶️ додано, але Jellyfin не відповідає: зʼявиться після його наступного "
        f"сканування бібліотеки\n{title}"
    )


def failed(reason: str, *, left_behind: bool = False) -> str:
    note = "\n⚠️ торент не вдалося прибрати з TorrServer" if left_behind else ""
    return f"❌ не додано на стрім: {reason}{note}"


OLD_NOT_REMOVED = "⚠️ стару роздачу не вдалося прибрати з TorrServer, спробую ще"


def replace_text(titles: list[str]) -> str:
    """Що видалить стрім: для питання в чаті й для борди."""
    named = ", ".join(f"«{title}»" for title in titles)
    return (
        f"У Jellyfin уже є скачана версія: {named}. Стрім замінить її: "
        "скачані файли буде видалено, коли стрім додасться. Замінити?"
    )


def replace_question(titles: list[str], *, search: str, number: int) -> OutgoingMessage:
    """«Так» ставить стрім, «Ні» нічого не міняє."""
    return OutgoingMessage(
        title=f"Роздача {number}",
        text=replace_text(titles),
        buttons=(
            (
                Button("Так", Action.STREAM_YES, {"search": search, "n": number}),
                Button("Ні", Action.NOW, view.args(p=1)),
            ),
        ),
    )
