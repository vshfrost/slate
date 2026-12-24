"""Тексти авторемуксу."""

from application.ports.messenger import NoticeKind, OutgoingMessage
from application.ports.remux import Remux
from domain.releases.remux import RemuxState

DONE_TITLE = "✅ ремукс готовий"
FAILED_TITLE = "⚠️ ремукс не вдався"
DEFERRED_TITLE = "⚠️ ремукс відкладено"
WATCHED = "фільм дивляться"
JELLYFIN_DOWN = "Jellyfin недоступний"
QBIT_DOWN = "qBittorrent не відповідає"
NOT_SETTLED = "qBittorrent ще переносить файли"
SEVERAL = "кілька відеофайлів"
INTERRUPTED = "воркер перестав відповідати"
DV_DONE = "Dolby Vision P8.1"


def no_space(free: int, needed: int) -> str:
    return (
        f"мало місця на диску: треба {needed / 1024**3:.0f} ГБ, "
        f"вільно {free / 1024**3:.0f} ГБ"
    )


def message(title: str, text: str) -> OutgoingMessage:
    return OutgoingMessage(title=title, text=text, notice=NoticeKind.REMUX)


def step(remux: Remux, *, downloaded: bool) -> str:
    """Стан у рядку `/now`; порожньо — додати нічого."""
    if not downloaded:
        return ""
    return {
        RemuxState.WAITING: "⏳ чекає аналізу",
        RemuxState.ANALYZING: "⏳ аналіз",
        RemuxState.REMUXING: "⏳ ремукс",
        RemuxState.DEFERRED: f"✅ готово · ремукс відкладено: {remux.note}",
        RemuxState.SKIPPED: f"✅ готово · ремукс пропущено: {remux.note}",
        RemuxState.FAILED: "✅ готово · ⚠️ ремукс не вдався",
    }.get(remux.state, "")
