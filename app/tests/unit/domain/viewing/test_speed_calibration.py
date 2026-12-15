"""Калібрування порадника за журналом замірів: медіана Мбіт/с на сідера й лічера по трекеру."""

from domain.viewing.advisor import AdvisorConfig
from domain.viewing.speed_calibration import MIN_SAMPLES, SpeedSample, calibrate

CFG = AdvisorConfig(link_mbps=380, client_mbps=380, per_seeder=3.0, per_leecher=0.75)


def sample(
    tracker: str = "T",
    seeders: int | None = 10,
    leechers: int | None = 20,
    mbps: float = 60.0,
) -> SpeedSample:
    return SpeedSample(tracker, seeders, leechers, mbps)


# по 10 замірів: Мбіт/с на сідера 2,4,…,20 (медіана 11); на лічера 1,2,…,10 (медіана 5.5)
TEN = [sample(mbps=m) for m in range(20, 201, 20)]


def per(got: AdvisorConfig) -> tuple[float, float]:
    return (got.per_seeder, got.per_leecher)


def test_minimum_is_10_samples() -> None:
    assert MIN_SAMPLES == 10


def test_fewer_than_10_samples_keep_the_defaults() -> None:
    assert per(calibrate(CFG, TEN[:9], "T")) == (3.0, 0.75)


def test_no_samples_keep_the_defaults() -> None:
    assert calibrate(CFG, [], "T") == CFG


def test_10_samples_give_the_median_per_seeder_and_per_leecher() -> None:
    assert per(calibrate(CFG, TEN, "T")) == (11.0, 5.5)


def test_odd_number_of_samples_takes_the_middle_one() -> None:
    got = calibrate(CFG, [*TEN, sample(mbps=220)], "T")  # 2,4,…,22 → 12
    assert got.per_seeder == 12.0


def test_median_is_capped_by_the_line_speed() -> None:
    fast = [sample(seeders=1, leechers=1, mbps=5000)] * 10
    assert per(calibrate(CFG, fast, "T")) == (380.0, 380.0)


def test_samples_of_other_trackers_do_not_count() -> None:
    mixed = [*TEN[:6], *(sample("Other", mbps=m) for m in (60, 80, 100, 120))]
    assert calibrate(CFG, mixed, "T").per_seeder == 3.0
    assert calibrate(CFG, mixed, "Other").per_seeder == 3.0


def test_sample_without_seeders_counts_only_for_per_leecher() -> None:
    samples = [*TEN[:9], sample(seeders=0, leechers=20, mbps=60)]
    # лічерів 10: 1…9 і 3 → (4+5)/2
    assert per(calibrate(CFG, samples, "T")) == (3.0, 4.5)


def test_sample_with_unknown_leechers_counts_only_for_per_seeder() -> None:
    samples = [*TEN[:9], sample(seeders=10, leechers=None, mbps=200)]
    assert per(calibrate(CFG, samples, "T")) == (11.0, 0.75)


def test_negative_speed_is_ignored() -> None:
    samples = [*TEN[:9], sample(mbps=-1)]
    assert per(calibrate(CFG, samples, "T")) == (3.0, 0.75)


def test_other_config_values_are_untouched() -> None:
    got = calibrate(CFG, TEN, "T")
    assert (got.link_mbps, got.client_mbps) == (380, 380)


def test_input_config_is_not_changed() -> None:
    calibrate(CFG, TEN, "T")
    assert per(CFG) == (3.0, 0.75)
