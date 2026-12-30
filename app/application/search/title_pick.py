"""Вибір тайтла в чаті: каталог показує тайтли (в Telegram таблицею назв-посилань), трекерів питають лише після натискання.

Дані кнопки несуть усе потрібне (хто питав, коли, що шукали, який тайтл), тож окремого запису списку нема:
список живе, доки живе повідомлення, і застаріває за добу, як і пошук.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from application.board.catalog_search import FoundTitle, SearchCatalog
from application.ports.clock import Clock
from application.ports.ids import IdGenerator
from application.ports.messenger import (
    BlockKind,
    Button,
    CardBlock,
    Messenger,
    OutgoingMessage,
)
from application.ports.searches import SEARCH_TTL
from application.search import replies
from application.search.selection import CATALOG_DOWN, Selection
from application.search.start import MAX_QUERY, StartSearch
from domain.identity.access import Action
from domain.identity.channel import Channel
from domain.identity.ids import UserId
from domain.search.errors import CatalogDown
from domain.shared.errors import InvalidValue

LIMIT = 5  # тайтлів у списку
BUTTON_LIMIT = 64  # знаків у назві кнопки для каналів без таблиці; повна назва стоїть у тексті списку
CELL_MARK = "🎞"  # однакове для фільму й серіалу
TEXT_SEARCH = "Шукати за текстом"
LIST_TTL = SEARCH_TTL
_KINDS = {"movie": "фільм", "tv": "серіал"}


def label(title: FoundTitle, *, fit: int | None = None, mark: str = "") -> str:
    """«Дюна, 2021, фільм» і позначки «у колекції», «в очікуванні»; `fit` — найбільша довжина, довга назва скорочується."""
    year = f", {title.year}" if title.year is not None else ""
    marks = [
        mark
        for mark, on in (
            ("у колекції", title.in_collection),
            ("в очікуванні", title.in_waitlist),
        )
        if on
    ]
    tail = f"{year}, {_KINDS[title.kind]}" + (f" · {', '.join(marks)}" if marks else "")
    name = title.title
    if fit is not None and len(name) + len(tail) > fit:
        name = name[: max(fit - len(tail) - 1, 1)].rstrip() + "…"
    return f"{mark} {name}{tail}" if mark else name + tail


@dataclass(frozen=True, slots=True)
class _Pick:
    """Розібрані дані кнопки списку."""

    pick: str
    user: str
    at: int
    query: str
    selection: Selection | None  # `None` — шукати за текстом


def _parse(data: Mapping[str, object]) -> _Pick | None:
    pick, user, at, query = (data.get(k) for k in ("pick", "user", "at", "q"))
    if not (isinstance(pick, str) and pick and isinstance(user, str) and user):
        return None
    if type(at) is not int or not isinstance(query, str) or not query.strip():
        return None
    if data.get("text") == 1:
        return _Pick(pick, user, at, query, None)
    tmdb_id, kind = data.get("id"), data.get("kind")
    if type(tmdb_id) is not int or kind not in ("movie", "tv"):
        return None
    try:
        selection = Selection(tmdb_id, kind, None)
    except InvalidValue:
        return None
    return _Pick(pick, user, at, query, selection)


def _text_button(base: Mapping[str, str | int]) -> Button:
    return Button(TEXT_SEARCH, Action.TITLE, {**base, "text": 1})


@dataclass(frozen=True, kw_only=True)
class TitlePick:
    catalog: SearchCatalog
    messenger: Messenger
    clock: Clock
    ids: IdGenerator
    start: StartSearch

    async def offer(self, query: str, user_id: UserId) -> None:
        """Показує тайтли каталогу за запитом; трекерів не питає."""
        text = " ".join(query.split())[:MAX_QUERY]
        if not text:
            return
        base: dict[str, str | int] = {
            "pick": self.ids.new().hex,
            "user": str(user_id),
            "at": int(self.clock.now().timestamp()),
            "q": text,
        }
        try:
            found = (await self.catalog(text))[:LIMIT]
        except CatalogDown:
            await self.messenger.send(_without_catalog(text, base, user_id))
            return
        except InvalidValue:
            return
        if not found:
            await self.messenger.send(_no_titles(text, base, user_id))
            return
        await self.messenger.send(_list(text, base, found, user_id))

    async def choose(
        self,
        data: Mapping[str, object],
        user_id: UserId,
        channel: Channel | None,
    ) -> bool:
        """`False` — дані кнопки хибні."""
        parsed = _parse(data)
        if parsed is None:
            return False
        if parsed.user != str(user_id):
            await self.messenger.send(_not_yours())
        elif self.clock.now().timestamp() - parsed.at >= LIST_TTL.total_seconds():
            await self.messenger.send(_expired())
        else:
            await self._start(parsed, user_id, channel)
        return True

    async def _start(
        self, parsed: _Pick, user_id: UserId, channel: Channel | None
    ) -> None:
        try:
            # Один список — один пошук: друге натискання (подвійне чи іншої кнопки) нічого не робить.
            await self.start.execute(
                parsed.query,
                user_id,
                channel,
                parsed.selection,
                once=f"title:{parsed.pick}",
            )
        except CatalogDown:
            await self.messenger.send(_catalog_down())
        except InvalidValue:
            await self.messenger.send(_title_gone())


def _list(
    query: str, base: Mapping[str, str | int], found: list[FoundTitle], user_id: UserId
) -> OutgoingMessage:
    lines = "\n".join(f"{n}. {label(title)}" for n, title in enumerate(found, 1))
    rows = tuple(
        (
            Button(
                label(title, fit=BUTTON_LIMIT),
                Action.TITLE,
                {**base, "id": title.tmdb_id, "kind": title.kind},
            ),
        )
        for title in found
    )
    cells = tuple(
        Button(
            label(title, mark=CELL_MARK),
            Action.TITLE,
            {**base, "id": title.tmdb_id, "kind": title.kind},
            link=True,
        )
        for title in found
    )
    shown = replies.short(query)
    return OutgoingMessage(
        title="🔎 Що саме шукаємо?",
        text=(
            f"Знайшов у каталозі за «{shown}»:\n\n{lines}\n\n"
            "Вибери тайтл — трекери спитаю після вибору."
        ),
        buttons=rows,
        mention=user_id,
        local=True,
        # Telegram показує картку: таблицю з назвами-посиланнями; `text` і `buttons` беруть решта каналів.
        card=(
            CardBlock(BlockKind.TEXT, f"Знайшов у каталозі за «{shown}»:"),
            CardBlock(BlockKind.TABLE, buttons=cells),
        ),
    )


def _no_titles(
    query: str, base: Mapping[str, str | int], user_id: UserId
) -> OutgoingMessage:
    return OutgoingMessage(
        title="🔎 Нічого в каталозі",
        text=(
            f"У каталозі нічого не знайшов за «{replies.short(query)}». "
            "Можу пошукати за самим текстом."
        ),
        buttons=((_text_button(base),),),
        mention=user_id,
        local=True,
    )


def _without_catalog(
    query: str, base: Mapping[str, str | int], user_id: UserId
) -> OutgoingMessage:
    return OutgoingMessage(
        title="🔎 Каталог мовчить",
        text=(
            f"{CATALOG_DOWN} Можу пошукати «{replies.short(query)}» за самим текстом, "
            "але поради будуть неточні."
        ),
        buttons=((_text_button(base),),),
        mention=user_id,
        local=True,
    )


def _not_yours() -> OutgoingMessage:
    return OutgoingMessage(
        title="Не твій список",
        text="Вибрати тайтл може лише той, хто питав. Напиши /find сам.",
        local=True,
    )


def _expired() -> OutgoingMessage:
    return OutgoingMessage(
        title="Список застарів",
        text="Цей список застарів. Напиши /find ще раз.",
        local=True,
    )


def _catalog_down() -> OutgoingMessage:
    return OutgoingMessage(title="Каталог мовчить", text=CATALOG_DOWN, local=True)


def _title_gone() -> OutgoingMessage:
    return OutgoingMessage(
        title="Тайтла нема",
        text="Каталог уже не знає цього тайтла. Напиши /find ще раз.",
        local=True,
    )
