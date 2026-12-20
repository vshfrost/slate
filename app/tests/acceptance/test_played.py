"""Кроки для features/played_log.feature."""

from datetime import UTC, datetime
from typing import Any

import pytest
from anyio.from_thread import BlockingPortal
from pytest_bdd import given, parsers, scenarios, then, when
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from application.played.record import PlaybackEvent, RecordPlayback
from application.setup import webhook
from domain.shared.errors import InvalidValue
from infrastructure.db.unit_of_work import UnitOfWorkFactory, unit_of_work_factory
from infrastructure.http.jellyfin import WebhookBody
from tests.support.ids import SequentialIds
from tests.support.webhook_plugin import render

scenarios("features/played_log.feature")


@pytest.fixture
def uow(engine: AsyncEngine) -> UnitOfWorkFactory:
    return unit_of_work_factory(engine)


@pytest.fixture
def record(uow: UnitOfWorkFactory, ids: SequentialIds) -> RecordPlayback:
    return RecordPlayback(uow=uow, ids=ids)


@pytest.fixture
def rejected() -> list[InvalidValue]:
    return []


def _at(stamp: str) -> datetime:
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=UTC)


def _send(portal: BlockingPortal, record: RecordPlayback, event: PlaybackEvent) -> None:
    portal.call(record.execute, event)


@given(parsers.parse('фільм "{title}" {year:d} додивились до кінця "{at}"'))
@when(parsers.parse('фільм "{title}" {year:d} додивились до кінця "{at}"'))
def movie_finished(
    portal: BlockingPortal,
    record: RecordPlayback,
    title: str,
    year: int,
    at: str,
) -> None:
    event = PlaybackEvent(
        notification_type="PlaybackStop",
        item_type="Movie",
        played_to_completion=True,
        name=title,
        year=year,
        at=_at(at),
    )
    _send(portal, record, event)


def _plugin_sends(
    portal: BlockingPortal, record: RecordPlayback, values: dict[str, str]
) -> None:
    """Тіло, яке зібрав би плагін за шаблоном slate, проходить той самий розбір, що й у `POST /jellyfin/webhook`."""
    template = str(webhook.hook_option("http://127.0.0.1:8000/x", "s" * 16)["Template"])
    body = WebhookBody.model_validate_json(render(template, values))
    _send(portal, record, body.event())


@when(
    parsers.parse('плагін за шаблоном slate надсилає фільм «{title}» {year:d} "{at}"')
)
def plugin_movie(
    portal: BlockingPortal, record: RecordPlayback, title: str, year: int, at: str
) -> None:
    _plugin_sends(
        portal,
        record,
        {
            "NotificationType": "PlaybackStop",
            "ItemType": "Movie",
            "Name": title,
            "Year": str(year),
            "SeriesName": "",
            "SeasonNumber": "",
            "EpisodeNumber": "",
            "PlayedToCompletion": "True",
            "UtcTimestamp": f"{at.replace(' ', 'T')}:00.0000000Z",
        },
    )


@when(
    parsers.parse(
        'плагін за шаблоном slate надсилає серію {episode:d} сезону {season:d} серіалу «{series}» "{at}"'
    )
)
def plugin_episode(
    portal: BlockingPortal,
    record: RecordPlayback,
    episode: int,
    season: int,
    series: str,
    at: str,
) -> None:
    _plugin_sends(
        portal,
        record,
        {
            "NotificationType": "PlaybackStop",
            "ItemType": "Episode",
            "Name": "Серія",
            "Year": "",
            "SeriesName": series,
            "SeasonNumber": str(season),
            "EpisodeNumber": str(episode),
            "PlayedToCompletion": "True",
            "UtcTimestamp": f"{at.replace(' ', 'T')}:00.0000000Z",
        },
    )


@when(parsers.parse('фільм "{title}" {year:d} зупинили не до кінця "{at}"'))
def movie_stopped(
    portal: BlockingPortal,
    record: RecordPlayback,
    title: str,
    year: int,
    at: str,
) -> None:
    event = PlaybackEvent(
        notification_type="PlaybackStop",
        item_type="Movie",
        played_to_completion=False,
        name=title,
        year=year,
        at=_at(at),
    )
    _send(portal, record, event)


@given(
    parsers.parse(
        'серію {episode:d} сезону {season:d} серіалу "{series}" додивились до кінця "{at}"'
    )
)
@when(
    parsers.parse(
        'серію {episode:d} сезону {season:d} серіалу "{series}" додивились до кінця "{at}"'
    )
)
def episode_finished(
    portal: BlockingPortal,
    record: RecordPlayback,
    episode: int,
    season: int,
    series: str,
    at: str,
) -> None:
    event = PlaybackEvent(
        notification_type="PlaybackStop",
        item_type="Episode",
        played_to_completion=True,
        name=f"Серія {episode}",
        year=2022,
        series_name=series,
        season=season,
        episode=episode,
        at=_at(at),
    )
    _send(portal, record, event)


@when(
    parsers.parse(
        'серію {episode:d} сезону {season:d} серіалу "{series}" зупинили не до кінця "{at}"'
    )
)
def episode_stopped(
    portal: BlockingPortal,
    record: RecordPlayback,
    episode: int,
    season: int,
    series: str,
    at: str,
) -> None:
    event = PlaybackEvent(
        notification_type="PlaybackStop",
        item_type="Episode",
        played_to_completion=False,
        name=f"Серія {episode}",
        series_name=series,
        season=season,
        episode=episode,
        at=_at(at),
    )
    _send(portal, record, event)


@when(
    parsers.parse(
        'Jellyfin надсилає подію "{notification}" про фільм "{title}" {year:d} "{at}"'
    )
)
def other_event(
    portal: BlockingPortal,
    record: RecordPlayback,
    notification: str,
    title: str,
    year: int,
    at: str,
) -> None:
    event = PlaybackEvent(
        notification_type=notification,
        item_type="Movie",
        played_to_completion=True,
        name=title,
        year=year,
        at=_at(at),
    )
    _send(portal, record, event)


@when(
    parsers.parse(
        'додивились до кінця матеріал типу "{item_type}" з назвою "{title}" "{at}"'
    )
)
def other_item(
    portal: BlockingPortal,
    record: RecordPlayback,
    item_type: str,
    title: str,
    at: str,
) -> None:
    event = PlaybackEvent(
        notification_type="PlaybackStop",
        item_type=item_type,
        played_to_completion=True,
        name=title,
        at=_at(at),
    )
    _send(portal, record, event)


@when(
    parsers.parse('додивлена серія серіалу "{series}" прийшла без номера сезону "{at}"')
)
def episode_without_season(
    portal: BlockingPortal,
    record: RecordPlayback,
    rejected: list[InvalidValue],
    series: str,
    at: str,
) -> None:
    event = PlaybackEvent(
        notification_type="PlaybackStop",
        item_type="Episode",
        played_to_completion=True,
        name="Серія 1",
        series_name=series,
        episode=1,
        at=_at(at),
    )
    try:
        _send(portal, record, event)
    except InvalidValue as error:
        rejected.append(error)


@when(parsers.parse('додивлений фільм "{title}" {year:d} прийшов без часу події'))
def movie_without_time(
    portal: BlockingPortal,
    record: RecordPlayback,
    rejected: list[InvalidValue],
    title: str,
    year: int,
) -> None:
    event = PlaybackEvent(
        notification_type="PlaybackStop",
        item_type="Movie",
        played_to_completion=True,
        name=title,
        year=year,
    )
    try:
        _send(portal, record, event)
    except InvalidValue as error:
        rejected.append(error)


async def _rows(engine: AsyncEngine) -> list[dict[str, Any]]:
    async with engine.connect() as conn:
        result = await conn.execute(
            text(
                "SELECT kind, title, year, season, last_episode, played_at "
                "FROM played ORDER BY played_at, title"
            )
        )
        return [dict(row) for row in result.mappings()]


@then(parsers.parse("в історії записів: {count:d}"))
def history_has_count(portal: BlockingPortal, engine: AsyncEngine, count: int) -> None:
    assert len(portal.call(_rows, engine)) == count


@then(parsers.parse('в історії є запис: фільм "{title}" {year:d}, "{at}"'))
def history_has_movie(
    portal: BlockingPortal, engine: AsyncEngine, title: str, year: int, at: str
) -> None:
    expected = {
        "kind": "movie",
        "title": title,
        "year": year,
        "season": None,
        "last_episode": None,
        "played_at": _at(at),
    }
    assert expected in portal.call(_rows, engine)


@then(
    parsers.parse(
        'в історії є запис: серіал "{series}", сезон {season:d}, остання серія {episode:d}, "{at}"'
    )
)
def history_has_season(
    portal: BlockingPortal,
    engine: AsyncEngine,
    series: str,
    season: int,
    episode: int,
    at: str,
) -> None:
    expected = {
        "kind": "season",
        "title": series,
        "year": None,
        "season": season,
        "last_episode": episode,
        "played_at": _at(at),
    }
    assert expected in portal.call(_rows, engine)


@then(parsers.parse('подію відхилено з помилкою про поле "{field}"'))
def event_rejected(rejected: list[InvalidValue], field: str) -> None:
    assert [error.field for error in rejected] == [field]
