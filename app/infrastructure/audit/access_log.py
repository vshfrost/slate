"""Журнал доступу в стандартний лог. Лише id в каналі, дія й причина: ні тексту, ні імені."""

import logging

logger = logging.getLogger(__name__)


class LoggingAccessLog:
    def denied(self, *, chat_user_id: str, action: str | None, reason: str) -> None:
        # chat_user_id іде в лог як є: це число від notificator, не текст людини. Довгий чи дивний id обрізаємо.
        shown = chat_user_id[:64].replace("\n", " ").replace("\r", " ")
        logger.warning(
            "access denied chat_user_id=%s action=%s reason=%s",
            shown,
            action or "-",
            reason,
        )
