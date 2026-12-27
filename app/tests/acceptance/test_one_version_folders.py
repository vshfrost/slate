"""Видалення скачаного й `.strm` за шляхами: лише те, що названо, і лише всередині своїх тек."""

from pathlib import Path

import pytest
from anyio.from_thread import BlockingPortal

from application.ports.library import LibraryUnavailable
from infrastructure.library.downloads import FilesystemDownloadsFolder
from infrastructure.library.strm import FilesystemStrmLibrary

HASH = "ab" * 20
OTHER = "cd" * 20


def _line(info_hash: str, index: int = 1) -> str:
    return f"http://tv.lan:8090/stream?link={info_hash}&index={index}&play"


def _downloads(tmp_path: Path) -> tuple[Path, FilesystemDownloadsFolder]:
    root = tmp_path / "downloads"
    (root / "movies").mkdir(parents=True)
    (root / "shows").mkdir()
    return root, FilesystemDownloadsFolder(str(root), "/qbit/downloads")


def test_vydalyaye_fayl_torenta_v_movies(
    tmp_path: Path, portal: BlockingPortal
) -> None:
    root, folder = _downloads(tmp_path)
    (root / "movies" / "Dune.mkv").write_bytes(b"x")

    portal.call(folder.remove_files, "/qbit/downloads/movies/Dune.mkv")

    assert not (root / "movies" / "Dune.mkv").exists()
    assert (root / "movies").is_dir()


def test_vydalyaye_teku_torenta_v_shows_razom_z_vmistom(
    tmp_path: Path, portal: BlockingPortal
) -> None:
    root, folder = _downloads(tmp_path)
    (root / "shows" / "Dune").mkdir()
    (root / "shows" / "Dune" / "S01E01.mkv").write_bytes(b"x")

    portal.call(folder.remove_files, "/qbit/downloads/shows/Dune")

    assert not (root / "shows" / "Dune").exists()
    assert (root / "shows").is_dir()


def test_shlyakhu_vzhe_nema_ne_pomylka(tmp_path: Path, portal: BlockingPortal) -> None:
    _, folder = _downloads(tmp_path)

    portal.call(folder.remove_files, "/qbit/downloads/movies/Gone.mkv")


@pytest.mark.parametrize(
    "path",
    [
        "/qbit/downloads",
        "/qbit/downloads/movies",
        "/qbit/downloads/shows",
        "/qbit/downloads/movies/../../secret.txt",
        "/elsewhere/movies/Dune.mkv",
        "/qbit/downloads/other/Dune.mkv",
    ],
)
def test_poza_movies_i_shows_vidmova_i_fayly_tsili(
    tmp_path: Path, path: str, portal: BlockingPortal
) -> None:
    root, folder = _downloads(tmp_path)
    (tmp_path / "secret.txt").write_bytes(b"x")
    (root / "other").mkdir()
    (root / "other" / "Dune.mkv").write_bytes(b"x")

    with pytest.raises(LibraryUnavailable):
        portal.call(folder.remove_files, path)

    assert (tmp_path / "secret.txt").exists()
    assert (root / "other" / "Dune.mkv").exists()


def test_strm_biblioteky_entries_viddaye_shlyakhy_lyshe_tsoho_torenta(
    tmp_path: Path, portal: BlockingPortal
) -> None:
    library = FilesystemStrmLibrary(str(tmp_path))
    portal.call(
        library.write,
        [
            (
                ("shows", "Dune (2024)", "Season 01", "Dune S01E01.strm"),
                _line(HASH),
            ),
            (
                ("shows", "Dune (2024)", "Season 01", "Dune S01E02.strm"),
                _line(OTHER),
            ),
        ],
    )

    found = portal.call(library.entries, HASH)

    assert found == [("shows", "Dune (2024)", "Season 01", "Dune S01E01.strm")]


def test_strm_biblioteky_remove_entries_prybyraye_lyshe_nazvani_i_porozhni_teky(
    tmp_path: Path, portal: BlockingPortal
) -> None:
    library = FilesystemStrmLibrary(str(tmp_path))
    first = ("shows", "Dune (2024)", "Season 01", "Dune S01E01.strm")
    second = ("shows", "Dune (2024)", "Season 01", "Dune S01E02.strm")
    movie = ("movies", "Dune (2021)", "Dune (2021).strm")
    portal.call(
        library.write,
        [(first, _line(HASH)), (second, _line(HASH)), (movie, _line(OTHER))],
    )

    removed = portal.call(library.remove_entries, [first])

    assert removed == 1
    assert not tmp_path.joinpath(*first).exists()
    assert tmp_path.joinpath(*second).exists()
    assert tmp_path.joinpath(*movie).exists()

    portal.call(library.remove_entries, [second])

    assert not (tmp_path / "shows" / "Dune (2024)").exists()
    assert tmp_path.joinpath(*movie).exists()
