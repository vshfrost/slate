"""Вибір тайтла в чаті: каталог показує тайтли (в Telegram таблицею назв-посилань), трекерів питають лише після натискання.

Дані кнопки несуть усе потрібне (хто питав, коли, що шукали, який тайтл і сезон), тож окремого запису списку нема:
список живе, доки живе повідомлення, і застаріває за добу, як і пошук. Розкриті сезони — нове повідомлення з тими самими
`pick`, `user`, `at` і `q`: ні термін, ні «один список — один пошук» вони не міняють.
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

LIMIT = 5  # тайтлів у списку; рядки сезонів у цю межу не входять
SEASONS_LIMIT = 5  # сезонів одного серіалу, видимих спершу
MORE_SEASONS = "Ще сезони"
BUTTON_LIMIT = 64  # знаків у назві кнопки для каналів без таблиці; повна назва стоїть у тексті списку
CELL_MARK = "🎞"  # однакове для фільму й серіалу
TEXT_SEARCH = "Шукати за текстом"
LIST_TTL = SEARCH_TTL
_KINDS = {"movie": "фільм", "tv": "серіал"}


def label(title: FoundTitle, *, fit: int | None = None, mark: str = "") -> str:
    """«Дюна, 2021, фільм» чи «Рік та Морті · Сезон 9, 2026, серіал» і позначки «у колекції», «в очікуванні».

    `fit` — найбільша довжина: довга назва скорочується, а номер сезону, рік і тип лишаються.
    """
    year = f", {title.year}" if title.year is not None else ""
    marks = [
        mark
        for mark, on in (
            ("у колекції", title.in_collection),
            ("в очікуванні", title.in_waitlist),
        )
        if on
    ]
    if title.season is None:
        head = ""
        facts = f"{year}, {_KINDS[title.kind]}"
    else:
        head = f" · Сезон {title.season}"
        facts = ", ще не вийшов" if title.upcoming else f"{year}, {_KINDS[title.kind]}"
    tail = f"{head}{facts}" + (f" · {', '.join(marks)}" if marks else "")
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
    more: bool = False  # «Ще сезони»: показати всі сезони серіалу
    whole: bool = False  # серіал без сезонів: каталог їх не дав, шукати одразу за всіма


def _selection(data: Mapping[str, object]) -> Selection | None:
    tmdb_id, kind, season = data.get("id"), data.get("kind"), data.get("season")
    if type(tmdb_id) is not int or kind not in ("movie", "tv"):
        return None
    if season is not None and type(season) is not int:
        return None
    try:
        return Selection(tmdb_id, kind, season)
    except InvalidValue:
        return None


def _parse(data: Mapping[str, object]) -> _Pick | None:
    pick, user, at, query = (data.get(k) for k in ("pick", "user", "at", "q"))
    if not (isinstance(pick, str) and pick and isinstance(user, str) and user):
        return None
    if type(at) is not int or not isinstance(query, str) or not query.strip():
        return None
    if data.get("text") == 1:
        return _Pick(pick, user, at, query, None)
    selection = _selection(data)
    more = data.get("more") == 1
    if selection is None or (more and (selection.kind != "tv" or selection.season)):
        return None
    return _Pick(pick, user, at, query, selection, more, data.get("whole") == 1)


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
            found = await self.catalog(text, by_season=True)
        except CatalogDown:
            await self.messenger.send(_without_catalog(text, base, user_id))
            return
        except InvalidValue:
            return
        if not found:
            await self.messenger.send(_no_titles(text, base, user_id))
            return
        await self.messenger.send(_list(text, base, _groups(found)[:LIMIT], user_id))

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
        elif parsed.selection is not None and (parsed.more or _unopened(parsed)):
            await self._seasons(parsed, parsed.selection, _base(data), user_id, channel)
        else:
            await self._start(parsed, user_id, channel)
        return True

    async def _seasons(
        self,
        parsed: _Pick,
        selection: Selection,
        base: Mapping[str, str | int],
        user_id: UserId,
        channel: Channel | None,
    ) -> None:
        """Показує сезони серіалу; пошук не стартує, а коли сезонів каталог не дав — шукає за всіма."""
        try:
            seasons = await self.catalog.seasons_of(selection.tmdb_id)
        except CatalogDown:
            await self.messenger.send(_catalog_down())
            return
        except InvalidValue:
            await self.messenger.send(_title_gone())
            return
        if not any(title.season is not None for title in seasons):
            await self._start(parsed, user_id, channel)
            return
        shown = seasons if parsed.more else seasons[:SEASONS_LIMIT]
        await self.messenger.send(_season_list(base, shown, seasons, user_id))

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


def _unopened(parsed: _Pick) -> bool:
    """Серіал без сезону, якого не позначено «шукати за всіма»: його сезони ще не показували (чи кнопка зі старого списку)."""
    selection = parsed.selection
    return (
        selection is not None
        and selection.kind == "tv"
        and selection.season is None
        and not parsed.whole
    )


def _base(data: Mapping[str, object]) -> dict[str, str | int]:
    """Дані списку, що лишаються в кнопках розкритих сезонів: так той самий список, термін і ключ пошуку."""
    return {
        "pick": str(data["pick"]),
        "user": str(data["user"]),
        "at": int(data["at"]),  # type: ignore[call-overload]
        "q": str(data["q"]),
    }


def _groups(found: list[FoundTitle]) -> list[list[FoundTitle]]:
    """Тайтли за твором: сезони серіалу йдуть поспіль і лишаються однією групою."""
    groups: dict[tuple[str, int], list[FoundTitle]] = {}
    for title in found:
        groups.setdefault((title.kind, title.tmdb_id), []).append(title)
    return list(groups.values())


def _data(base: Mapping[str, str | int], title: FoundTitle) -> dict[str, str | int]:
    data: dict[str, str | int] = {**base, "id": title.tmdb_id, "kind": title.kind}
    if title.season is not None:
        data["season"] = title.season
    elif title.kind == "tv" and not title.expandable:
        data["whole"] = 1  # сезонів нема: натискання шукає за всіма
    return data


def _more_buttons(
    base: Mapping[str, str | int], groups: list[list[FoundTitle]]
) -> tuple[Button, ...]:
    """«Ще сезони» для кожного серіалу, чиї сезони не вмістились."""
    long = [group for group in groups if len(group) > SEASONS_LIMIT]
    return tuple(
        Button(
            MORE_SEASONS
            if len(long) == 1
            else f"{MORE_SEASONS} · {group[0].title}"[:BUTTON_LIMIT],
            Action.TITLE,
            {**base, "id": group[0].tmdb_id, "kind": group[0].kind, "more": 1},
        )
        for group in long
    )


@dataclass(frozen=True, slots=True)
class _Page:
    """Що показує список: вступ, підказка, видимі тайтли й кнопки «Ще сезони»."""

    intro: str
    hint: str
    shown: list[FoundTitle]
    more: tuple[Button, ...]


def _message(
    page: _Page, base: Mapping[str, str | int], user_id: UserId
) -> OutgoingMessage:
    shown = page.shown
    lines = "\n".join(f"{n}. {label(t)}" for n, t in enumerate(shown, 1))
    rows = tuple(
        (Button(label(t, fit=BUTTON_LIMIT), Action.TITLE, _data(base, t)),)
        for t in shown
    ) + tuple((button,) for button in page.more)
    cells = tuple(
        Button(label(t, mark=CELL_MARK), Action.TITLE, _data(base, t), link=True)
        for t in shown
    )
    return OutgoingMessage(
        title="🔎 Що саме шукаємо?",
        text=f"{page.intro}\n\n{lines}\n\n{page.hint}",
        buttons=rows,
        mention=user_id,
        local=True,
        # Telegram показує картку: таблицю з назвами-посиланнями; `text` і `buttons` беруть решта каналів.
        card=(
            CardBlock(BlockKind.TEXT, page.intro),
            CardBlock(BlockKind.TABLE, buttons=cells),
            *((CardBlock(BlockKind.BUTTONS, buttons=page.more),) if page.more else ()),
        ),
    )


def _list(
    query: str,
    base: Mapping[str, str | int],
    groups: list[list[FoundTitle]],
    user_id: UserId,
) -> OutgoingMessage:
    page = _Page(
        intro=f"Знайшов у каталозі за «{replies.short(query)}»:",
        hint="Вибери тайтл — трекери спитаю після вибору.",
        shown=[t for group in groups for t in group[:SEASONS_LIMIT]],
        more=_more_buttons(base, groups),
    )
    return _message(page, base, user_id)


def _season_list(
    base: Mapping[str, str | int],
    shown: list[FoundTitle],
    seasons: list[FoundTitle],
    user_id: UserId,
) -> OutgoingMessage:
    page = _Page(
        intro=f"Сезони «{replies.short(seasons[0].title)}»:",
        hint="Вибери сезон — трекери спитаю після вибору.",
        shown=shown,
        more=_more_buttons(base, [seasons]) if len(shown) < len(seasons) else (),
    )
    return _message(page, base, user_id)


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
