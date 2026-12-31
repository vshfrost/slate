"""Пошук за вибраним тайтлом питає трекери і запитом, і обома назвами тайтла; блокування трекера видно в примітці."""

from datetime import timedelta
from typing import Any

from anyio.from_thread import BlockingPortal

from application.ports.media import TitleMatch, TrackerState, WorkDetails
from application.search.owned import OwnedLookup
from application.search.run import Found, RunSearch
from domain.search.releases import FoundRelease
from tests.support.clock import FakeClock
from tests.support.concurrency import TaskGroupConcurrently
from tests.support.messenger import FakeMessenger
from tests.support.profile import search_profile
from tests.support.search import FakeCatalog, FakeIndex, FakeTrackerStatus
from tests.support.torrents import FakeDownloads, FakeStreamer

MOVIE = TitleMatch(tmdb_id=7, kind="movie", title="Діґґер")
SERIES = TitleMatch(tmdb_id=8, kind="tv", title="Діґґер")
NAMES = WorkDetails(ua="Діґґер", en="Digger")
CLOCK = FakeClock()


def _release(title: str, link: str, indexer: str = "Toloka") -> FoundRelease:
    return FoundRelease(title=title, indexer=indexer, link=link, seeders=50)


def _run(
    index: FakeIndex,
    catalog: FakeCatalog | None = None,
    trackers: FakeTrackerStatus | None = None,
    **profile: Any,
) -> RunSearch:
    catalog = catalog or FakeCatalog()
    catalog.works[7] = NAMES
    catalog.works[8] = NAMES
    catalog.work = NAMES  # назви, за якими відбираються роздачі
    return RunSearch(
        uow=lambda: (_ for _ in ()).throw(AssertionError("база не потрібна")),
        index=index,
        catalog=catalog,
        messenger=FakeMessenger(),
        clock=CLOCK,
        queue=None,  # type: ignore[arg-type]
        owned=OwnedLookup(streamer=FakeStreamer(CLOCK), downloads=FakeDownloads()),
        concurrently=TaskGroupConcurrently(),
        trackers=trackers,
        **search_profile(**profile),
    )


def _pick(
    portal: BlockingPortal,
    run: RunSearch,
    query: str,
    match: TitleMatch = MOVIE,
    season: int | None = None,
) -> Found:
    return portal.call(
        lambda: run.collect(
            query,
            match,
            title=query,
            year=None,
            chosen=True,
            season=season if match.kind == "tv" else None,
        )
    )


# --- пошук обома назвами ---


def test_ukrainian_query_of_a_picked_title_asks_both_names(
    portal: BlockingPortal,
) -> None:
    index = FakeIndex()
    _pick(portal, _run(index), "Діґґер")
    assert sorted(index.queries) == ["Digger", "Діґґер"]


def test_english_query_of_a_picked_title_asks_both_names(
    portal: BlockingPortal,
) -> None:
    index = FakeIndex()
    english = TitleMatch(tmdb_id=7, kind="movie", title="Digger")
    _pick(portal, _run(index), "Digger", english)
    assert sorted(index.queries) == ["Digger", "Діґґер"]


def test_query_matching_no_name_is_asked_with_both_names(
    portal: BlockingPortal,
) -> None:
    index = FakeIndex()
    _pick(portal, _run(index), "диггер")
    assert sorted(index.queries) == ["Digger", "Діґґер", "диггер"]


def test_release_named_only_in_english_is_in_the_result(portal: BlockingPortal) -> None:
    index = FakeIndex()
    index.releases["Digger"] = [_release("Digger 2025 1080p WEB-DL", "http://p/1")]
    found = _pick(portal, _run(index), "Діґґер")
    assert [row.title for row in found.rows] == ["Digger 2025 1080p WEB-DL"]


def test_release_found_by_several_names_is_listed_once(portal: BlockingPortal) -> None:
    same = _release("Digger 2025 1080p WEB-DL", "http://p/1")
    index = FakeIndex()
    index.releases["Діґґер"] = [same]
    index.releases["Digger"] = [same]
    index.releases["диггер"] = [same]
    found = _pick(portal, _run(index), "диггер")
    assert len(found.rows) == 1


def test_picked_series_is_asked_with_both_names_and_filtered_by_season(
    portal: BlockingPortal,
) -> None:
    index = FakeIndex()
    index.releases["Digger"] = [
        _release("Digger S02 1080p WEB-DL", "http://p/2"),
        _release("Digger S01 1080p WEB-DL", "http://p/1"),
    ]
    found = _pick(portal, _run(index), "Діґґер", SERIES, season=2)
    assert sorted(index.queries) == ["Digger", "Діґґер"]
    assert [row.title for row in found.rows] == ["Digger S02 1080p WEB-DL"]


def test_an_extra_name_failed_keeps_the_rest_with_a_note(
    portal: BlockingPortal,
) -> None:
    index = FakeIndex()
    index.releases["Діґґер"] = [_release("Діґґер 2025 1080p WEB-DL", "http://p/1")]
    index.releases["диггер"] = [_release("Діґґер 2025 2160p WEB-DL", "http://p/2")]
    index.failing.add("Digger")
    found = _pick(portal, _run(index), "диггер")
    assert len(found.rows) == 2
    assert found.notes == ("другою мовою не перевірено",)


# --- примітка про трекер ---

WEEK = timedelta(days=7)


def _state(name: str, **values: object) -> TrackerState:
    return TrackerState(name=name, enabled=True, **values)  # type: ignore[arg-type]


def _noted(
    portal: BlockingPortal, trackers: FakeTrackerStatus, **profile: Any
) -> tuple[str, ...]:
    return _pick(
        portal, _run(FakeIndex(), trackers=trackers, **profile), "Діґґер"
    ).notes


def test_a_blocked_tracker_is_named_in_a_note(portal: BlockingPortal) -> None:
    trackers = FakeTrackerStatus()
    trackers.trackers = [
        _state("Toloka.to", blocked_till=CLOCK.now() + WEEK),
        _state("RuTracker"),
    ]
    assert _noted(portal, trackers) == (
        "Toloka.to тимчасово не відповідає, його роздач тут нема",
    )


def test_several_blocked_trackers_make_one_note_with_all_names(
    portal: BlockingPortal,
) -> None:
    trackers = FakeTrackerStatus()
    trackers.trackers = [
        _state("Toloka.to", blocked_till=CLOCK.now() + WEEK),
        _state("RuTracker", blocked_till=CLOCK.now() + timedelta(hours=2)),
    ]
    assert _noted(portal, trackers) == (
        "Toloka.to, RuTracker тимчасово не відповідають, їхніх роздач тут нема",
    )


def test_equal_names_are_asked_once(portal: BlockingPortal) -> None:
    catalog = FakeCatalog()
    index = FakeIndex()
    run = _run(index, catalog)
    catalog.works[7] = WorkDetails(ua="Діґґер", en="Діґґер")
    _pick(portal, run, "Діґґер")
    assert index.queries == ["Діґґер"]


def test_title_without_english_name_is_asked_once_and_does_not_fail(
    portal: BlockingPortal,
) -> None:
    catalog = FakeCatalog()
    index = FakeIndex()
    run = _run(index, catalog)
    catalog.works[7] = WorkDetails(ua="Діґґер", en="")
    found = _pick(portal, run, "Діґґер")
    assert index.queries == ["Діґґер"]
    assert found.notes == ()


def test_an_expired_block_has_no_note(portal: BlockingPortal) -> None:
    trackers = FakeTrackerStatus()
    trackers.trackers = [_state("Toloka.to", blocked_till=CLOCK.now() - WEEK)]
    assert _noted(portal, trackers) == ()


def test_a_tracker_disabled_in_prowlarr_has_no_note(portal: BlockingPortal) -> None:
    trackers = FakeTrackerStatus()
    trackers.trackers = [
        TrackerState(name="Toloka.to", enabled=False, blocked_till=CLOCK.now() + WEEK)
    ]
    assert _noted(portal, trackers) == ()


def test_a_tracker_disabled_in_slate_has_no_note(portal: BlockingPortal) -> None:
    trackers = FakeTrackerStatus()
    trackers.trackers = [_state("Toloka.to", blocked_till=CLOCK.now() + WEEK)]
    assert _noted(portal, trackers, disabled_trackers=frozenset({"toloka.to"})) == ()


def test_unknown_tracker_state_leaves_the_search_as_it_was(
    portal: BlockingPortal,
) -> None:
    trackers = FakeTrackerStatus()
    trackers.down = True
    index = FakeIndex()
    index.releases["Діґґер"] = [_release("Діґґер 2025 1080p WEB-DL", "http://p/1")]
    found = _pick(portal, _run(index, trackers=trackers), "Діґґер")
    assert found.notes == ()
    assert len(found.rows) == 1
