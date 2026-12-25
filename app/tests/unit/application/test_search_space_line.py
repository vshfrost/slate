"""Рядок про брак місця у видачі: коли з'являється, як виглядить і чи міняє нумерацію."""

from datetime import UTC, datetime
from uuid import UUID

from application.ports.searches import SearchRecord, SearchRow
from application.search import replies

GB = 1024**3
OK = "✅ стрім ок"


def row(
    *,
    res: str = "1080p",
    hdr: str = "SDR",
    source: str = "web-dl",
    size: float = 9,
    advice: str = "🟢 стрім",
    check: str = OK,
    langs: str = "ukr",
) -> SearchRow:
    return SearchRow(
        title="Дюна",
        link="x",
        indexer="Toloka",
        size=int(size * GB),
        seeders=50,
        res=res,
        source=source,
        hdr=hdr,
        ua=True,
        advice=advice,
        check=check,
        langs=langs,
        on_disk=size * GB <= 18 * GB,
    )


def big(**values: object) -> SearchRow:
    base: dict[str, object] = {
        "res": "2160p",
        "hdr": "Dolby Vision",
        "size": 29.7,
        "advice": "🔴 не брати (не влізе)",
    }
    return row(**{**base, **values})  # type: ignore[arg-type]


def record(
    *rows: SearchRow,
    left: int | None = 18 * GB,
    counted: bool = True,
    screeners: bool = False,
) -> SearchRecord:
    return SearchRecord(
        id=UUID(int=1),
        query="Дюна",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        message_id="",
        rows=rows,
        rated=True,
        trailers=0,
        languages=("uk", "en"),
        space_left=left,
        space_counted=counted,
        screeners=screeners,
    )


def shown(*rows: SearchRow, **values: object) -> str:
    return replies.results(record(*rows, **values))[0]  # type: ignore[arg-type]


def test_better_screen_quality_that_does_not_fit_gives_the_line() -> None:
    assert shown(big(), row(hdr="HDR10")) == (
        "Українською\n"
        "1. 1080p HDR10 · ▶️ стрім\n"
        "Є 4K Dolby Vision, 29,7 ГБ — бракує місця: лишилося 18 ГБ"
    )


def test_release_smaller_than_the_limit_but_bigger_than_the_remainder() -> None:
    text = shown(big(size=12, advice="🔵 скачати ~5 год"), row(), left=8 * GB)
    assert text == (
        "Українською\n"
        "1. 1080p · ▶️ стрім\n"
        "Є 4K Dolby Vision, 12 ГБ — бракує місця: лишилося 8 ГБ"
    )


def test_negative_remainder_is_shown_as_zero() -> None:
    assert shown(big(), row(), left=0).endswith("бракує місця: лишилося 0 ГБ")


def test_unknown_remainder_names_the_limit_instead() -> None:
    text = shown(big(), row(), counted=False)
    assert text.endswith("бракує місця: ліміт 18 ГБ")


def test_language_with_only_oversized_releases_is_shown_with_the_line() -> None:
    text, keyboard = replies.results(record(big()))
    assert text == (
        "Українською\nЄ 4K Dolby Vision, 29,7 ГБ — бракує місця: лишилося 18 ГБ"
    )
    assert [b.text for line in keyboard for b in line] == ["⏳ Чекати"]


def test_several_oversized_releases_of_a_language_give_one_line_about_the_best() -> (
    None
):
    text = shown(big(), big(hdr="HDR10", size=25), row())
    assert text.count("бракує місця") == 1
    assert "Є 4K Dolby Vision, 29,7 ГБ" in text


def test_numbering_of_the_rest_does_not_change() -> None:
    text = shown(
        big(langs="ukr"),
        row(langs="ukr"),
        row(langs="eng"),
    )
    assert text == (
        "Українською\n"
        "1. 1080p · ▶️ стрім\n"
        "Є 4K Dolby Vision, 29,7 ГБ — бракує місця: лишилося 18 ГБ\n"
        "\n"
        "Англійською\n"
        "2. 1080p · ▶️ стрім"
    )


def test_same_screen_quality_with_another_source_is_no_line() -> None:
    text = shown(big(res="1080p", hdr="SDR", source="bdrip"), row())
    assert text == "Українською\n1. 1080p · ▶️ стрім"


def test_release_that_fits_the_remainder_is_a_download_and_no_space_line() -> None:
    text = shown(big(size=12, advice="🔵 скачати ~5 год"), row(), left=18 * GB)
    assert text == (
        "Українською\n"
        "1. 1080p · ▶️ стрім\n"
        "2. 4K Dolby Vision · ⬇️ скачати\n"
        "4K для стріму нема"
    )


def test_unchecked_release_is_no_line() -> None:
    text = shown(big(check=""), row())
    assert text == "Українською\n1. 1080p · ▶️ стрім\n\n⏳ Перевірка триває"


def test_screener_is_no_line() -> None:
    assert (
        shown(big(source="cam"), row(), screeners=True)
        == "Українською\n1. 1080p · ▶️ стрім"
    )


def test_another_release_verdict_is_no_line() -> None:
    other = big(check="⛔ інша роздача")
    assert shown(other, row()) == "Українською\n1. 1080p · ▶️ стрім"


def test_the_line_has_no_number_and_no_button() -> None:
    _, keyboard = replies.results(record(big(), row()))
    assert [b.text for line in keyboard for b in line] == ["1", "⏳ Чекати"]
