"""Мови версії за файлом: позначка доріжки, її назва, назва роздачі."""

from domain.releases.file_facts import AudioFacts
from domain.search.language_state import (
    Judgement,
    TrackLanguage,
    judge,
    track_languages,
)

WANTED = ("uk", "ru")
BARE = "Dune 2021 2160p WEB-DL"


def track(language: str | None = None, title: str | None = None) -> AudioFacts:
    return AudioFacts(language=language, title=title)


def test_track_with_a_language_tag_is_confirmed() -> None:
    assert track_languages([track("ukr")], BARE) == (TrackLanguage("uk", "confirmed"),)


def test_two_letter_tag_is_the_same_language() -> None:
    assert track_languages([track("uk")], BARE) == (TrackLanguage("uk", "confirmed"),)


def test_track_title_ukrainian_without_a_tag_is_likely() -> None:
    result = track_languages([track(None, "Ukrainian")], BARE)
    assert result == (TrackLanguage("uk", "likely"),)


def test_track_title_dubbing_without_a_tag_is_likely_ukrainian() -> None:
    result = track_languages([track(None, "Дубляж")], BARE)
    assert result == (TrackLanguage("uk", "likely"),)


def test_track_title_does_not_override_the_tag() -> None:
    result = track_languages([track("eng", "Ukrainian")], BARE)
    assert result == (TrackLanguage("en", "confirmed"),)


def test_unlabeled_track_takes_the_language_from_the_release_title() -> None:
    result = track_languages([track("eng"), track()], "Dune 2021 2160p WEB-DL Ukr/Eng")
    assert result == (TrackLanguage("en", "confirmed"), TrackLanguage("uk", "likely"))


def test_release_title_is_not_used_for_a_labeled_track() -> None:
    result = track_languages([track("eng")], "Dune 2021 2160p WEB-DL Ukr")
    assert result == (TrackLanguage("en", "confirmed"),)


def test_unlabeled_track_with_a_silent_title_is_unknown() -> None:
    assert track_languages([track()], BARE) == (TrackLanguage(None, "unknown"),)


def test_wanted_language_on_a_tag_is_confirmed() -> None:
    assert judge([track("ukr")], "Dune 2021 2160p Eng", WANTED) == Judgement(
        "confirmed", ("uk",)
    )


def test_wanted_language_only_from_the_release_title_is_likely() -> None:
    result = judge([track("eng"), track()], "Dune 2021 2160p Ukr", WANTED)
    assert result == Judgement("likely", ("uk", "en"))


def test_wanted_language_from_the_track_title_is_likely() -> None:
    result = judge([track(None, "Ukrainian")], BARE, WANTED)
    assert result == Judgement("likely", ("uk",))


def test_confirmed_wins_over_likely() -> None:
    result = judge([track("rus"), track(None, "Ukrainian")], BARE, WANTED)
    assert result.state == "confirmed"


def test_no_track_is_labeled_and_the_title_is_silent_is_unknown() -> None:
    assert judge([track(), track()], BARE, WANTED) == Judgement("unknown", ())


def test_no_audio_tracks_is_unknown() -> None:
    assert judge([], BARE, WANTED) == Judgement("unknown", ())


def test_all_tracks_labeled_without_a_wanted_language_is_hidden() -> None:
    assert judge([track("eng"), track("fra")], "Dune 2021 2160p Ukr", WANTED) == (
        Judgement(None, ("en", "fr"))
    )


def test_one_unlabeled_track_keeps_the_version_unknown() -> None:
    assert judge([track("eng"), track()], BARE, WANTED) == Judgement("unknown", ("en",))


def test_languages_of_the_settings_go_first_in_their_order() -> None:
    result = judge([track("eng"), track("rus"), track("ukr")], BARE, WANTED)
    assert result.languages == ("uk", "ru", "en")


def test_unlabeled_track_and_a_release_title_naming_more_languages_is_likely() -> None:
    result = judge([track("eng"), track()], "Dune 2021 2160p Rus Ukr", ("uk",))
    assert result.state == "likely"


def test_unlabeled_track_and_a_release_title_naming_only_another_language_is_unknown() -> (
    None
):
    result = judge([track("eng"), track()], "Dune 2021 2160p Rus", ("uk",))
    assert result.state == "unknown"
