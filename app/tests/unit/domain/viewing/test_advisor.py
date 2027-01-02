"""Порадник: бітрейт, швидкість рою з обмеженнями, вердикти, причини 🔴 і переведення P7 → P8.1."""

from dataclasses import replace

import pytest

from domain.releases.chain_profile import load_chain_config
from domain.releases.release_parse import ParsedRelease
from domain.viewing.advisor import (
    DV_AFTER,
    Advice,
    AdviceRequest,
    AdvisorConfig,
    advise,
    bitrate_mbps,
    dv_convertible,
    load_advisor_config,
    swarm_speed,
)

GB = 10**9


def cfg(**env: object) -> AdvisorConfig:
    return load_advisor_config({k: str(v) for k, v in env.items()})


def request(**changes: object) -> AdviceRequest:
    """Фільм 60 ГБ / 150 хв (~53 Мбіт/с), 20 сідерів, місця вдосталь; changes перекриває поля."""
    base = AdviceRequest(
        title="Dune 2024 2160p",
        size_bytes=60 * GB,
        seeders=20,
        leechers=0,
        runtime_min=150,
        episodes=1,
        space_bytes=500 * GB,
    )
    return replace(base, **changes)  # type: ignore[arg-type]


def verdict(**changes: object) -> Advice:
    return advise(request(**changes), cfg())


def test_series_60_gb_6_episodes_55_min_is_about_24_mbps() -> None:
    assert bitrate_mbps(60 * GB, 55, 6) == pytest.approx(24, abs=0.5)


def test_film_60_gb_150_min_is_about_53_mbps() -> None:
    assert bitrate_mbps(60 * GB, 150) == pytest.approx(53, abs=0.5)


def test_unknown_runtime_gives_no_bitrate() -> None:
    assert bitrate_mbps(60 * GB, None) is None


def test_unknown_size_gives_no_bitrate() -> None:
    assert bitrate_mbps(0, 150) is None


def test_config_defaults() -> None:
    assert cfg() == AdvisorConfig(
        link_mbps=380, client_mbps=150, per_seeder=3.0, per_leecher=0.75
    )


def test_config_is_read_from_env() -> None:
    config = cfg(
        TORR_LINK_MBPS=100,
        TORR_CLIENT_LINK_MBPS=50,
        TORR_MBPS_PER_SEEDER=2,
        TORR_MBPS_PER_LEECHER=0.5,
    )
    assert config == AdvisorConfig(100, 50, 2.0, 0.5)


def test_speed_is_seeders_times_3_plus_leechers_times_075() -> None:
    assert swarm_speed(10, 4, cfg()) == (33.0, "сідери")


def test_speed_is_capped_by_client_link_150() -> None:
    assert swarm_speed(100, 0, cfg()) == (150.0, "клієнт")


def test_speed_is_capped_by_line_when_it_is_the_smaller_limit() -> None:
    assert swarm_speed(100, 0, cfg(TORR_LINK_MBPS=100)) == (100.0, "лінія")


def test_speed_is_capped_by_the_smaller_of_line_and_client() -> None:
    assert swarm_speed(100, 0, cfg(TORR_LINK_MBPS=500)) == (150.0, "клієнт")


def test_swarm_exactly_at_the_cap_is_still_limited_by_seeders() -> None:
    assert swarm_speed(50, 0, cfg()) == (150.0, "сідери")


def test_series_with_20_seeders_is_green_stream() -> None:
    assert verdict(runtime_min=55, episodes=6).advice == "🟢 стрім"


def test_film_60_gb_150_min_20_seeders_is_not_green() -> None:
    assert verdict().advice.startswith("🔵")


def test_speed_exactly_2x_bitrate_is_green() -> None:
    # 13.5 ГБ / 60 хв = 30 Мбіт/с; 20 сідерів = 60 Мбіт/с
    assert verdict(size_bytes=13_500_000_000, runtime_min=60).advice == "🟢 стрім"


def test_speed_between_1_3x_and_2x_is_yellow_with_buffer() -> None:
    # ~53 Мбіт/с, 30 сідерів = 90 Мбіт/с (1.7×)
    assert verdict(seeders=30).advice == "🟡 стрім, дай буфер"


def test_speed_exactly_1_3x_bitrate_is_yellow() -> None:
    # 30 Мбіт/с; 13 сідерів = 39 Мбіт/с
    advice = verdict(size_bytes=13_500_000_000, runtime_min=60, seeders=13).advice
    assert advice == "🟡 стрім, дай буфер"


def test_speed_below_1_3x_is_blue_download_with_estimated_hours() -> None:
    # 60 ГБ при 60 Мбіт/с = 8000 с ≈ 2.2 год
    assert verdict().advice == "🔵 скачати ~2 год"


def test_two_seeders_is_red_few_seeders() -> None:
    assert verdict(seeders=2).advice == "🔴 не брати (мало сідерів)"


def test_three_seeders_is_not_red() -> None:
    assert verdict(seeders=3).advice.startswith("🔵")


def test_iso_is_red_iso() -> None:
    assert verdict(title="Dune 2024 Blu-ray ISO").advice == "🔴 не брати (ISO)"


def test_bdmv_is_red_iso() -> None:
    assert verdict(title="Dune 2024 BDMV 2160p").advice == "🔴 не брати (ISO)"


def test_blue_that_does_not_fit_the_free_space_is_red_does_not_fit() -> None:
    got = verdict(space_bytes=50 * GB)
    assert (got.advice, got.limiter) == ("🔴 не брати (не влізе)", "диск")


def test_green_is_not_red_even_when_it_would_not_fit() -> None:
    got = verdict(runtime_min=55, episodes=6, space_bytes=10 * GB)
    assert got.advice == "🟢 стрім"


def test_yellow_is_not_red_even_when_it_would_not_fit() -> None:
    # 24 Мбіт/с на серію, рій 39 → 1.6×
    got = verdict(runtime_min=55, episodes=6, seeders=13, space_bytes=10 * GB)
    assert got.advice == "🟡 стрім, дай буфер"


def test_unknown_runtime_is_blue_download_few_data() -> None:
    assert verdict(runtime_min=None).advice == "🔵 скачати (мало даних)"


def test_unknown_seeders_is_blue_download_few_data() -> None:
    assert verdict(seeders=-1).advice == "🔵 скачати (мало даних)"


def test_few_seeders_beat_unknown_runtime() -> None:
    assert verdict(runtime_min=None, seeders=1).advice == "🔴 не брати (мало сідерів)"


def test_unknown_runtime_that_does_not_fit_is_not_called_does_not_fit() -> None:
    got = verdict(runtime_min=None, space_bytes=50 * GB)
    assert got.advice == "🔵 мало даних"


def test_file_size_is_used_for_the_bitrate_instead_of_episodes() -> None:
    # найбільший файл 13.5 ГБ / 60 хв = 30 Мбіт/с, а не 60 ГБ / 6 серій
    got = verdict(runtime_min=60, episodes=6, file_bytes=13_500_000_000)
    assert (got.bitrate_mbps, got.advice) == (30.0, "🟢 стрім")


def test_result_carries_rounded_bitrate_and_limiter() -> None:
    assert verdict(seeders=100) == Advice("🟢 стрім", 53.3, "клієнт")


def test_limiter_is_seeders_when_the_swarm_is_below_the_caps() -> None:
    assert verdict().limiter == "сідери"


def test_unknown_runtime_has_no_bitrate() -> None:
    assert verdict(runtime_min=None) == Advice(
        "🔵 скачати (мало даних)", None, "сідери"
    )


def test_measured_speed_outweighs_few_seeders() -> None:
    got = verdict(seeders=2, measured_mbps=120.0)
    assert (got.advice, got.limiter) == ("🟢 стрім", "замір")


def test_measured_speed_below_the_bitrate_is_not_stream_despite_many_seeders() -> None:
    # 53 Мбіт/с, рій обіцяє 150, а заміряно 20
    assert verdict(seeders=100, measured_mbps=20.0).advice == "🔵 скачати ~7 год"


def test_measured_speed_is_capped_by_the_tv() -> None:
    # 144 Мбіт/с, ТВ тягне 150: заміряні 900 не роблять стрім можливим
    got = verdict(runtime_min=55, measured_mbps=900.0)
    assert got.advice == "🔵 скачати ~1 год"


# --- переведення P7 Remux у P8.1 (TORR_REMUX_DV_CONVERT) ---

P7_REMUX = ParsedRelease("2160p", "remux", "HDR10", "P7", False, "", False)


def converting(**changes: object) -> Advice:
    fields: dict[str, object] = {
        "title": "Dune 2024 2160p UHD Remux",
        "release": P7_REMUX,
        "dv_convert": True,
        **changes,
    }
    return verdict(**fields)


def test_p7_remux_that_fits_is_green_download_with_dolby_vision_after() -> None:
    got = converting()
    assert (got.advice, got.tv_hdr) == ("🟢 скачати", DV_AFTER)


def test_p7_remux_is_green_download_also_when_the_swarm_could_stream_it() -> None:
    assert converting(seeders=100).advice == "🟢 скачати"


def test_p7_remux_is_green_download_also_when_the_swarm_is_slow() -> None:
    assert converting(seeders=5).advice == "🟢 скачати"


def test_with_the_switch_off_advice_is_unchanged_and_has_no_tv_hdr() -> None:
    got = converting(dv_convert=False)
    assert (got.advice, got.tv_hdr) == ("🔵 скачати ~2 год", None)


def test_p7_remux_that_does_not_fit_stays_red_with_no_tv_hdr() -> None:
    got = converting(space_bytes=50 * GB)
    assert (got.advice, got.tv_hdr) == ("🔴 не брати (не влізе)", None)


def test_p7_remux_with_few_seeders_stays_red() -> None:
    assert converting(seeders=1).advice == "🔴 не брати (мало сідерів)"


def test_p8_remux_is_unchanged() -> None:
    got = converting(release=replace(P7_REMUX, dv_profile="P8"))
    assert (got.advice, got.tv_hdr) == ("🔵 скачати ~2 год", None)


def test_p7_web_dl_is_unchanged() -> None:
    got = converting(release=replace(P7_REMUX, source="web-dl"))
    assert (got.advice, got.tv_hdr) == ("🔵 скачати ~2 год", None)


def test_release_without_parsed_fields_is_unchanged() -> None:
    assert converting(release=None).advice == "🔵 скачати ~2 год"


def test_default_chain_shows_p7_as_hdr10_so_conversion_helps() -> None:
    assert dv_convertible(P7_REMUX, load_chain_config({}))


def test_chain_that_already_shows_p7_as_dolby_vision_needs_no_conversion() -> None:
    assert not dv_convertible(P7_REMUX, load_chain_config({"TORR_CHAIN_DV_P7": "dv"}))


def test_chain_without_dolby_vision_gains_nothing_from_conversion() -> None:
    assert not dv_convertible(P7_REMUX, load_chain_config({"TORR_CHAIN_DV": "0"}))


def test_non_p7_release_is_not_convertible() -> None:
    assert not dv_convertible(replace(P7_REMUX, dv_profile="P8"), load_chain_config({}))
    assert not dv_convertible(None, load_chain_config({}))


def test_a_known_bitrate_is_used_without_a_runtime() -> None:
    """Потрібна швидкість 20 Мбіт/с, виміряно 45: удвічі більше — «стрім»."""
    advice = advise(
        request(runtime_min=None, measured_mbps=45.0, bitrate_mbps=20.0), cfg()
    )
    assert (advice.advice, advice.bitrate_mbps) == ("🟢 стрім", 20.0)


def test_a_known_bitrate_and_a_low_measurement_say_to_download() -> None:
    advice = advise(
        request(runtime_min=None, measured_mbps=10.0, bitrate_mbps=20.0), cfg()
    )
    assert advice.advice.startswith("🔵 скачати")
