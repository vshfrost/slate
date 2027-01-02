from domain.releases.version_order import Version, order

_UK_EN = ("uk", "en")


def _v(
    resolution: str = "1080p",
    range_: str = "SDR",
    source: str = "web-dl",
    languages: tuple[str, ...] = ("uk",),
    episodes: int | None = None,
) -> Version:
    return Version(resolution, range_, source, languages, episodes)


def test_4k_in_english_goes_before_1080p_in_ukrainian() -> None:
    versions = [_v("1080p", languages=("uk",)), _v("4K", languages=("en",))]
    assert order(versions, _UK_EN) == [1, 0]


def test_equal_quality_is_decided_by_the_first_language_of_the_settings() -> None:
    versions = [_v(languages=("en",)), _v(languages=("uk",))]
    assert order(versions, _UK_EN) == [1, 0]
    assert order(versions, ("en", "uk")) == [0, 1]


def test_resolution_goes_before_hdr() -> None:
    versions = [_v("1080p", "Dolby Vision"), _v("4K", "SDR")]
    assert order(versions, _UK_EN) == [1, 0]


def test_hdr_goes_before_source() -> None:
    versions = [_v(range_="SDR", source="remux"), _v(range_="HDR10", source="web-dl")]
    assert order(versions, _UK_EN) == [1, 0]


def test_hdr_steps_go_dolby_vision_then_hdr10_plus_then_hdr10_then_sdr() -> None:
    versions = [
        _v(range_="SDR"),
        _v(range_="HDR10"),
        _v(range_="HDR10+"),
        _v(range_="Dolby Vision"),
    ]
    assert order(versions, _UK_EN) == [3, 2, 1, 0]


def test_source_steps_go_remux_then_web_dl_then_blu_ray() -> None:
    versions = [_v(source="bluray"), _v(source="web-dl"), _v(source="remux")]
    assert order(versions, _UK_EN) == [2, 1, 0]


def test_resolution_steps_go_4k_then_1080p_then_720p() -> None:
    versions = [_v("720p"), _v("4K"), _v("1080p")]
    assert order(versions, _UK_EN) == [1, 2, 0]


def test_regular_720p_goes_before_screener_1080p() -> None:
    versions = [_v("1080p", source="cam"), _v("720p", source="web-dl")]
    assert order(versions, _UK_EN) == [1, 0]


def test_dolby_vision_the_tv_does_not_support_is_not_better_than_hdr10() -> None:
    versions = [_v("4K", "HDR10"), _v("4K", "Dolby Vision")]
    assert order(versions, _UK_EN, tv_dv=False) == [0, 1]
    assert order(versions, _UK_EN, tv_dv=True) == [1, 0]


def test_dolby_vision_the_tv_does_not_support_is_still_better_than_sdr() -> None:
    versions = [_v("4K", "SDR"), _v("4K", "Dolby Vision")]
    assert order(versions, _UK_EN, tv_dv=False) == [1, 0]


def test_equal_quality_and_language_puts_the_version_with_more_episodes_first() -> None:
    versions = [_v(episodes=6), _v(episodes=10), _v(episodes=None)]
    assert order(versions, _UK_EN) == [1, 0, 2]


def test_a_version_without_any_chosen_language_is_not_in_the_list() -> None:
    versions = [_v(languages=("fr",)), _v(languages=("uk",))]
    assert order(versions, _UK_EN) == [1]


def test_a_version_with_unknown_languages_is_in_the_list_after_known_ones_of_the_same_quality() -> (
    None
):
    versions = [_v(languages=()), _v(languages=("en",))]
    assert order(versions, _UK_EN) == [1, 0]


def test_a_version_with_unknown_languages_still_goes_before_lower_quality() -> None:
    versions = [_v("1080p", languages=("uk",)), _v("4K", languages=())]
    assert order(versions, _UK_EN) == [1, 0]


def test_a_full_tie_keeps_the_input_order() -> None:
    versions = [_v(), _v(), _v()]
    assert order(versions, _UK_EN) == [0, 1, 2]
