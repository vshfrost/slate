"""Дії сповіщень листа очікування на борді: ті самі, що кнопки Telegram.

Дію шле борда за id сповіщення. Питання закривається один раз на обидва канали (`WaitClicks.decide`): хто відповів
першим, того й рішення, а в іншому каналі дія вже закрита й видно, що вирішено.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol
from uuid import UUID

from application.board.author import BoardAuthor
from application.ports.board import BoardEvent, BoardUnitOfWork
from application.ports.messenger import Button, SubjectKind
from application.ports.waitlist import WaitlistUnitOfWork
from application.waitlist import replies
from application.waitlist.best import best_of
from application.waitlist.clicks import NO_OFFER, Press, WaitClicks
from domain.identity.access import Action
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.shared.errors import Conflict, NotFound

NO_NOTICE = "Сповіщення нема"
NO_ACTION = "У цього сповіщення такої дії нема"

# Дія борди → кнопки Telegram, якими вона є, і підпис. «Додати» на борді одна: Telegram має кнопку на кожну роздачу.
LABELS = {
    "add": "Додати",
    "keep": "Ще чекаємо",
    "follow": "Стежити далі",
    "stop": "Припинити стеження",
    "retry": "Повторити",
    "conditions": "Змінити умови",
}
_NAMES = {
    Action.WAIT_STREAM: "add",
    Action.WAIT_DOWNLOAD: "add",
    Action.WAIT_KEEP: "keep",
    Action.WAIT_FOLLOW: "follow",
    Action.WAIT_STOP: "stop",
    Action.WAIT_RETRY: "retry",
    Action.WAIT_CONDITIONS: "conditions",
}
_PLAIN = {
    "keep": Action.WAIT_KEEP,
    "follow": Action.WAIT_FOLLOW,
    "stop": Action.WAIT_STOP,
    "retry": Action.WAIT_RETRY,
}


class NoticeActionsUnitOfWork(BoardUnitOfWork, WaitlistUnitOfWork, Protocol):
    """Події борди й лист очікування: за сповіщенням дія знаходить запис."""


@dataclass(frozen=True, slots=True)
class Outcome:
    """Що вийшло з натискання: виконано, вже вирішено, пропозиція застаріла чи лише пояснення."""

    status: Literal["done", "resolved", "stale", "info"]
    text: str


def actions_of(event: BoardEvent) -> list[str]:
    """Дії, які сповіщення пропонує зараз: закрите не пропонує нічого."""
    if event.resolved is not None or event.subject is None:
        return []
    if event.subject.kind is not SubjectKind.WAITLIST:
        return []
    names = (_NAMES.get(button.action) for row in event.buttons for button in row)
    return list(dict.fromkeys(name for name in names if name))


@dataclass(frozen=True, kw_only=True)
class NoticeActions:
    uow: Callable[[], NoticeActionsUnitOfWork]
    clicks: WaitClicks
    author: BoardAuthor

    async def press(self, notice_id: UUID, name: str) -> Outcome:
        """`NotFound` — сповіщення чи дії нема; `Conflict` — запис зараз додається чи нічого додавати."""
        async with self.uow() as tx:
            event = await tx.board.get(notice_id)
        if event is None or event.notice is None or event.subject is None:
            raise NotFound(NO_NOTICE)
        if event.resolved is not None:
            return Outcome("resolved", event.resolved)
        if name not in actions_of(event):
            raise NotFound(NO_ACTION)
        if name == "conditions":
            return Outcome("info", replies.CONDITIONS)
        entry_id = UUID(hex=event.subject.id)
        user = await self.author.resolve()
        if name == "add":
            return await self._add(event, entry_id, user.id)
        decided = await self.clicks.decide(
            Press(
                _PLAIN[name],
                entry_id,
                user.id,
                Channel.BOARD,
                offer_id=_offer_of(event),
                event_id=event.id,
            )
        )
        return Outcome(decided.status, decided.text)

    async def _add(self, event: BoardEvent, entry_id: UUID, user_id: UserId) -> Outcome:
        """«Додати»: найкраща роздача знайденого, як її обирає картка."""
        async with self.uow() as tx:
            entry = await tx.waitlist.get(entry_id)
        best = None if entry is None or entry.offer is None else best_of(entry)
        if (
            entry is not None
            and entry.offer is not None
            and entry.offer.id == _offer_of(event)
            and best is None
        ):
            raise Conflict(NO_OFFER)
        number, stream = (1, True) if best is None else (best.n, best.stream)
        action = Action.WAIT_STREAM if stream else Action.WAIT_DOWNLOAD

        async def order() -> None:
            await self.clicks.order_listed(
                entry_id, number, action, user_id, Channel.BOARD
            )

        decided = await self.clicks.decide(
            Press(
                action,
                entry_id,
                user_id,
                Channel.BOARD,
                offer_id=_offer_of(event),
                number=number,
                event_id=event.id,
            ),
            order,
        )
        return Outcome(decided.status, decided.text)


def _offer_of(event: BoardEvent) -> UUID | None:
    """Пропозиція, про яку сповіщення: її id лежить у даних кнопок."""
    for row in event.buttons:
        for button in row:
            offer = _arg(button, "o")
            if offer is not None:
                return offer
    return None


def _arg(button: Button, name: str) -> UUID | None:
    value = button.args.get(name)
    if not isinstance(value, str):
        return None
    try:
        return UUID(hex=value)
    except ValueError:
        return None
