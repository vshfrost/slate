"""Рекомендація версії: вибір, спосіб, обмеження й текст причини."""

import re
from dataclasses import replace

from application.ports.searches import SearchRecord, SearchRow
from application.search.owned import Owned
from application.search.recommendation import Advice, recommend
from domain.series.episode_count import EpisodeCount
from tests.support.search_rows import TOO_SLOW, checked, record, unread

NOTHING_OWNED = Owned(frozenset(), {})
JARGON = re.compile(r"бітрейт|remux|сідер", re.IGNORECASE)


def advised(found: SearchRecord) -> Advice:
    return recommend(found, NOTHING_OWNED)


def shape(advice: Advice) -> tuple[int, str, str] | None:
    """Номер версії, спосіб і код причини; `None` — нічого не радимо."""
    pick = advice.recommendation
    return None if pick is None else (pick.n, pick.action, pick.reason_code)


def speeds(row: SearchRow, have: float, need: float) -> SearchRow:
    return replace(row, speed_mbps=have, bitrate_mbps=need)


def test_4k_only_for_download_beats_1080p_without_it_when_space_allows() -> None:
    found = record(
        checked(res="1080p"),
        checked(res="2160p", advice=TOO_SLOW),
    )
    assert shape(advised(found)) == (2, "download", "download_better")


def test_enough_speed_recommends_streaming() -> None:
    found = record(checked(res="1080p"))
    assert shape(advised(found)) == (1, "stream", "speed_ok")


def test_not_enough_speed_recommends_downloading() -> None:
    found = record(checked(res="1080p", advice=TOO_SLOW))
    assert shape(advised(found)) == (1, "download", "download_better")


def test_4k_with_six_of_ten_episodes_beats_1080p_with_all_ten() -> None:
    partial = replace(checked(res="2160p"), episodes=EpisodeCount(6, 10, "files"))
    full = replace(checked(res="1080p"), episodes=EpisodeCount(10, 10, "files"))
    assert shape(advised(record(full, partial))) == (2, "stream", "speed_ok")


def test_a_version_with_unknown_languages_is_never_recommended() -> None:
    found = record(checked(res="2160p", langs=""), checked(res="1080p"))
    advice = advised(found)
    assert shape(advice) == (2, "stream", "speed_ok")
    assert advice.recommendation is not None
    assert advice.recommendation.better is None


def test_only_versions_with_unknown_languages_give_no_recommendation() -> None:
    advice = advised(record(checked(res="2160p", langs="")))
    assert shape(advice) is None
    assert advice.message


def test_a_file_that_was_not_read_is_not_recommended() -> None:
    found = record(replace(unread(), unwanted=False), checked(res="1080p"))
    advice = advised(found)
    assert shape(advice) == (2, "stream", "speed_ok")
    assert advice.recommendation is not None
    better = advice.recommendation.better
    assert better is not None
    assert (better.n, better.reason_code, better.missing_bytes) == (1, "unread", None)


def test_a_lone_file_that_was_not_read_gives_no_recommendation_and_a_reason() -> None:
    advice = advised(record(replace(unread(), unwanted=False)))
    assert shape(advice) is None
    assert advice.message


def test_reason_is_one_plain_ukrainian_sentence_without_jargon() -> None:
    streams = speeds(checked(res="1080p"), have=27.0, need=18.0)
    slow = speeds(checked(res="2160p", advice=TOO_SLOW), have=5.0, need=40.0)
    unmeasured = replace(checked(res="1080p", advice=TOO_SLOW), speed_mbps=None)
    reasons = []
    for found in (record(streams), record(slow), record(unmeasured)):
        pick = advised(found).recommendation
        assert pick is not None
        reasons.append(pick.reason)
    for reason in reasons:
        assert re.fullmatch(r"[А-ЯІЇЄҐ][^.!?]*[а-яіїєґ0-9]\.", reason), reason
        assert not JARGON.search(reason), reason
    assert (
        reasons[0]
        == "Можна дивитися без повного завантаження, швидкість 1,5× від потрібної."
    )
    assert reasons[1] == "Краще спершу завантажити, близько 5 год."
    assert reasons[2] == "Краще спершу завантажити, бо швидкість не виміряно."
