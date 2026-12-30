"""Rich-вигляд `/now` для тестів: блоки картки, клітинки таблиць і зведений текст."""

from itertools import pairwise

from application.ports.messenger import (
    BlockKind,
    Button,
    CardBlock,
    MessageEdit,
    OutgoingMessage,
)
from tests.support.messenger import FakeMessenger

NBSP = " "


def plain(text: str) -> str:
    """Нерозривний пробіл бачимо звичайним; сам він перевіряється окремим кроком."""
    return text.replace(NBSP, " ")


def card_of(message: OutgoingMessage) -> tuple[CardBlock, ...]:
    assert message.card is not None, "повідомлення не rich-картка"
    return message.card


def current(messenger: FakeMessenger, number: int) -> tuple[str, tuple[CardBlock, ...]]:
    """Заголовок і блоки повідомлення `number` з усіма правками."""
    message = messenger.sent[number - 1]
    title, card = message.title, card_of(message)
    for sent, change in messenger.edits:
        if sent.id == f"m{number}":
            title = title if change.title is None else change.title
            card = card if change.card is None else change.card
    return title, card


def paragraphs(card: tuple[CardBlock, ...]) -> list[str]:
    return [b.text for b in card if b.kind is BlockKind.TEXT]


def cells(card: tuple[CardBlock, ...], heading: str) -> list[Button]:
    """Клітинки таблиці, що стоїть одразу після абзацу `heading`."""
    for first, second in pairwise(card):
        if (
            first.kind is BlockKind.TEXT
            and first.text == heading
            and second.kind is BlockKind.TABLE
        ):
            return list(second.buttons)
    return []


def card_buttons(card: tuple[CardBlock, ...]) -> list[Button]:
    return [button for block in card for button in block.buttons]


def everything(title: str, card: tuple[CardBlock, ...]) -> str:
    """Увесь видимий текст картки: заголовок, абзаци, кнопки й описи клітинок."""
    parts = [title]
    for block in card:
        parts.append(block.text)
        for button in block.buttons:
            parts += [button.text, button.note]
    return plain("\n".join(parts))


def edited(change: MessageEdit) -> bool:
    return change.card is not None
