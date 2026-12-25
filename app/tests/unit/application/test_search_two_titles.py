"""Пошук питає Prowlarr обома назвами одночасно, не чекаючи відповіді першого запиту."""

import pytest
from anyio import Event, move_on_after
from anyio.from_thread import BlockingPortal, start_blocking_portal

from application.ports.media import IndexUnavailable, TitleMatch
from application.search.owned import OwnedLookup
from application.search.run import RunSearch
from domain.search.releases import FoundRelease
from tests.support.clock import FakeClock
from tests.support.concurrency import TaskGroupConcurrently
from tests.support.messenger import FakeMessenger
from tests.support.profile import search_profile
from tests.support.search import FakeCatalog, FakeIndex
from tests.support.torrents import FakeDownloads, FakeStreamer

MATCH = TitleMatch(tmdb_id=1, kind="movie", title="Dune")


class _WaitingIndex(FakeIndex):
    """Кожен запит чекає, поки стартує другий; журнал — хто почав і хто скінчив."""

    def __init__(self) -> None:
        super().__init__()
        self.log: list[str] = []
        self._started: dict[str, Event] = {}

    async def search(self, query: str) -> list[FoundRelease]:
        self.log.append(f"start {query}")
        self._started.setdefault(query, Event()).set()
        for other in ("Дюна", "Dune"):
            if other != query:
                with move_on_after(0.3):
                    await self._started.setdefault(other, Event()).wait()
        self.log.append(f"end {query}")
        return await super().search(query)


def _run(index: FakeIndex) -> RunSearch:
    clock = FakeClock()
    return RunSearch(
        uow=lambda: (_ for _ in ()).throw(AssertionError("база не потрібна")),
        index=index,
        catalog=FakeCatalog(),
        messenger=FakeMessenger(),
        clock=clock,
        queue=None,  # type: ignore[arg-type]
        owned=OwnedLookup(streamer=FakeStreamer(clock), downloads=FakeDownloads()),
        concurrently=TaskGroupConcurrently(),
        **search_profile(),
    )


def test_both_titles_are_asked_without_waiting_for_each_other(
    portal: BlockingPortal,
) -> None:
    index = _WaitingIndex()
    portal.call(lambda: _run(index).collect("Дюна", MATCH, title="Дюна", year=None))
    assert index.log[:2] == ["start Дюна", "start Dune"]
    assert index.log[2:] == ["end Дюна", "end Dune"] or index.log[2:] == [
        "end Dune",
        "end Дюна",
    ]


def _release(title: str, link: str) -> FoundRelease:
    return FoundRelease(title=title, indexer="Toloka", link=link, seeders=50)


def test_second_query_failed_keeps_first_result_with_note() -> None:
    index = FakeIndex()
    index.releases["Дюна"] = [_release("Дюна 2021 1080p WEB-DL", "http://p/1")]
    index.failing.add("Dune")
    with start_blocking_portal() as portal:
        found = portal.call(
            lambda: _run(index).collect("Дюна", MATCH, title="Дюна", year=None)
        )
    assert [row.title for row in found.rows] == ["Дюна 2021 1080p WEB-DL"]
    assert found.notes == ("другою мовою не перевірено",)


def test_main_query_failed_means_index_unavailable() -> None:
    index = FakeIndex()
    index.releases["Dune"] = [_release("Dune 2021 1080p WEB-DL", "http://p/2")]
    index.failing.add("Дюна")
    with start_blocking_portal() as portal, pytest.raises(IndexUnavailable):
        portal.call(lambda: _run(index).collect("Дюна", MATCH, title="Дюна", year=None))


def test_same_release_in_both_answers_is_listed_once() -> None:
    same = _release("Дюна 2021 1080p WEB-DL", "http://p/1")
    index = FakeIndex()
    index.releases["Дюна"] = [same]
    index.releases["Dune"] = [same]
    with start_blocking_portal() as portal:
        found = portal.call(
            lambda: _run(index).collect("Дюна", MATCH, title="Дюна", year=None)
        )
    assert len(found.rows) == 1


def test_without_second_title_only_one_query_is_sent() -> None:
    index = FakeIndex()
    same_title = TitleMatch(tmdb_id=1, kind="movie", title="Дюна")
    with start_blocking_portal() as portal:
        portal.call(
            lambda: _run(index).collect("Дюна", same_title, title="Дюна", year=None)
        )
    assert index.queries == ["Дюна"]
