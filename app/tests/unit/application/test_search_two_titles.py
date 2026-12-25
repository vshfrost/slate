"""Пошук питає Prowlarr обома назвами одночасно, не чекаючи відповіді першого запиту."""

from anyio import Event, move_on_after
from anyio.from_thread import BlockingPortal

from application.ports.media import TitleMatch
from application.search.owned import OwnedLookup
from application.search.run import RunSearch
from domain.search.releases import FoundRelease
from tests.support.clock import FakeClock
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
