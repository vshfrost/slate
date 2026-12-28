import pytest

from domain.works.record_title import RecordTitle, read_record_title


@pytest.mark.parametrize(
    ("title", "names", "year"),
    [
        (
            "Quiet Shore (2010) BDRip 1080p H.265 2xUkr/Eng / Sub Eng [Extra]",
            ("Quiet Shore",),
            2010,
        ),
        (
            "Тихий Берег / Quiet Shore [2010, Канада, комедия, BDRip 1080p] Dub + Original (Eng)",
            ("Тихий Берег", "Quiet Shore"),
            2010,
        ),
        (
            "Тихий Берег / Тиха Гавань / Quiet Shore (2010)",
            ("Тихий Берег", "Тиха Гавань", "Quiet Shore"),
            2010,
        ),
        (
            "Тихий Берег / Quiet Shore BDRip 1080p (2010)",
            ("Тихий Берег", "Quiet Shore"),
            2010,
        ),
        ("Quiet.Shore.2010.2160p.UHD.BDRemux.mkv", ("Quiet Shore",), 2010),
        ("Quiet_Shore_2010_1080p_x264.mp4", ("Quiet Shore",), 2010),
        ("Тихий Берег (2010) 4K.mkv", ("Тихий Берег",), 2010),
        ("Тихий Берег 4K.mkv (2010)", ("Тихий Берег",), 2010),
    ],
)
def test_release_title_gives_names_and_year(
    title: str, names: tuple[str, ...], year: int
) -> None:
    assert read_record_title(title) == RecordTitle(names, year)


@pytest.mark.parametrize(
    ("title", "names", "year"),
    [
        (
            "Скляний Сад / Glass Garden / S1E1-8 of 8 [2026, США, WEB-DL 2160p] 3 x MVO",
            ("Скляний Сад", "Glass Garden"),
            2026,
        ),
        (
            "Glass Garden (S1) (2026) WEB-DL 1080p 2xUkr/Eng (S1)",
            ("Glass Garden",),
            2026,
        ),
        (
            "Скляний Сад / Glass Garden · S01 (2026)",
            ("Скляний Сад", "Glass Garden"),
            2026,
        ),
        ("Glass.Garden.S01.2026.WEB-DL.1080p", ("Glass Garden",), 2026),
        ("Скляний Сад (Сезон 2, серії 1-5 з 10) [2026]", ("Скляний Сад",), 2026),
        ("Glass Garden Season 2 1080p (2026)", ("Glass Garden",), 2026),
    ],
)
def test_season_in_title_marks_series(
    title: str, names: tuple[str, ...], year: int
) -> None:
    assert read_record_title(title) == RecordTitle(names, year, series=True)


@pytest.mark.parametrize(
    ("title", "name", "year"),
    [
        ("Harbor 2099 (2020)", "Harbor 2099", 2020),
        ("Harbor 2099 WEB-DL 1080p (2020)", "Harbor 2099", 2020),
        ("Harbor.2099.2020.1080p.mkv", "Harbor 2099", 2020),
        ("7 7 7 (2012)", "7 7 7", 2012),
        ("7.7.7.2012.1080p", "7 7 7", 2012),
        ("2012 (2009) BDRip", "2012", 2009),
        ("1917.2019.1080p", "1917", 2019),
        ("Station 101 BDRip 1080p (2015)", "Station 101", 2015),
        ("Harbor 2 (2010)", "Harbor 2", 2010),
        ("Quiet vs. Loud (2013) BDRip", "Quiet vs. Loud", 2013),
        (
            "Dr. Quiet or: Long Subtitle (1964) 1080p",
            "Dr. Quiet or: Long Subtitle",
            1964,
        ),
        ("Quiet Shore: Part One [2021, США]", "Quiet Shore: Part One", 2021),
        (
            "Quiet Shore (The Unexpected Calm) (2014) 1080p",
            "Quiet Shore (The Unexpected Calm)",
            2014,
        ),
    ],
)
def test_numbers_and_punctuation_stay_in_the_name(
    title: str, name: str, year: int
) -> None:
    assert read_record_title(title) == RecordTitle((name,), year)


@pytest.mark.parametrize(
    ("title", "name"),
    [
        ("Quiet Shore", "Quiet Shore"),
        ("Quiet Shore BDRip 1080p", "Quiet Shore"),
        ("Harbor 2099", "Harbor 2099"),
    ],
)
def test_title_without_year_has_no_year(title: str, name: str) -> None:
    assert read_record_title(title) == RecordTitle((name,), None)
