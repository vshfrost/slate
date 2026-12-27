"""Ключі версії: що саме покриває фільм, скачані файли чи `.strm`."""

from domain.releases.versions import MOVIE, download_keys, strm_keys

TITLE = "Дюна S01 2024 1080p WEB-DL"


def test_film_u_skachanomu_odyn_klyuch_za_bud_yakoyu_nazvoyu_faylu() -> None:
    keys = download_keys(
        ["/dl/movies/Dune.2021/Dune.2021.2160p.mkv"], series=False, release_title=TITLE
    )

    assert keys == {MOVIE}


def test_film_bez_videofayliv_klyuchiv_ne_maye() -> None:
    assert (
        download_keys(["/dl/movies/Dune/info.nfo"], series=False, release_title=TITLE)
        == frozenset()
    )


def test_serial_u_skachanomu_daye_sezon_i_seriyu_kozhnoho_faylu() -> None:
    keys = download_keys(
        [
            "/dl/shows/Dune/Dune.S01E01.mkv",
            "/dl/shows/Dune/Dune.S01E02.mkv",
            "/dl/shows/Dune/Dune.S02E01.mkv",
        ],
        series=True,
        release_title=TITLE,
    )

    assert keys == {(1, 1), (1, 2), (2, 1)}


def test_sempl_treyler_i_fayl_bez_nomera_seriyi_ne_rakhuyutsya() -> None:
    keys = download_keys(
        [
            "/dl/shows/Dune/Dune.S01E01.mkv",
            "/dl/shows/Dune/Sample/Dune.S01E02.sample.mkv",
            "/dl/shows/Dune/Dune.Trailer.mkv",
            "/dl/shows/Dune/Dune.bonus.mkv",
            "/dl/shows/Dune/Dune.Making.Of.mkv",
        ],
        series=True,
        release_title=TITLE,
    )

    assert keys == {(1, 1)}


def test_seriya_bez_sezonu_v_nazvi_bere_sezon_z_nazvy_rozdachi() -> None:
    keys = download_keys(
        ["/dl/shows/Dune/Dune - 03.mkv"], series=True, release_title="Дюна S02 2024"
    )

    assert keys == {(2, 3)}


def test_strm_filmu_daye_klyuch_filmu() -> None:
    keys = strm_keys([("movies", "Dune (2021)", "Dune (2021).strm")])

    assert keys == {MOVIE}


def test_strm_seriyi_daye_sezon_iz_teky_i_seriyu_z_nazvy() -> None:
    keys = strm_keys(
        [
            ("shows", "Dune (2024)", "Season 01", "Dune S01E02.strm"),
            ("shows", "Dune (2024)", "Season 02", "Dune S02E10.strm"),
        ]
    )

    assert keys == {(1, 2), (2, 10)}


def test_strm_bez_rozpiznanoho_nomera_klyucha_ne_daye() -> None:
    assert (
        strm_keys([("shows", "Dune (2024)", "Season 01", "Extra.strm")]) == frozenset()
    )
