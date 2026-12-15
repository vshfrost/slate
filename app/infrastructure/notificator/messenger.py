"""Адаптер Messenger на notificator: POST /v1/notify і PATCH /v1/messages/{id}."""

from application.ports.messenger import MessageEdit, OutgoingMessage, SentMessage


class NotificatorMessenger:
    def __init__(
        self,
        *,
        base_url: str,
        token: str,
        callback_url: str,
        bot: str | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._callback_url = callback_url
        self._bot = bot
        self._timeout = timeout

    async def send(self, message: OutgoingMessage) -> SentMessage:
        return SentMessage(id="")

    async def edit(self, sent: SentMessage, change: MessageEdit) -> None:
        return None
