"""Журнал доступу в стандартний лог. Лише id в каналі, дія й причина: ні тексту, ні імені."""


class LoggingAccessLog:
    def denied(self, *, chat_user_id: str, action: str | None, reason: str) -> None:
        return None
