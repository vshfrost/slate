"""Відомості про систему для майстра: часова зона й вільне місце."""

from pathlib import Path

from infrastructure.setup.system import LocalSystem


def _system(tmp_path: Path) -> LocalSystem:
    return LocalSystem(
        timezone_file=tmp_path / "timezone",
        localtime=tmp_path / "localtime",
    )


def test_timezone_is_read_from_the_timezone_file(tmp_path: Path) -> None:
    (tmp_path / "timezone").write_text("Europe/Warsaw\n")
    assert _system(tmp_path).timezone() == "Europe/Warsaw"


def test_timezone_comes_from_the_localtime_link_without_the_timezone_file(
    tmp_path: Path,
) -> None:
    (tmp_path / "localtime").symlink_to("/usr/share/zoneinfo/Europe/Prague")
    assert _system(tmp_path).timezone() == "Europe/Prague"


def test_timezone_is_unknown_when_the_system_gives_nothing(tmp_path: Path) -> None:
    assert _system(tmp_path).timezone() is None


def test_timezone_is_unknown_when_localtime_is_not_a_zoneinfo_link(
    tmp_path: Path,
) -> None:
    (tmp_path / "localtime").symlink_to("/somewhere/else")
    assert _system(tmp_path).timezone() is None


def test_free_space_of_a_folder_that_does_not_exist_yet_is_taken_from_its_disk(
    tmp_path: Path,
) -> None:
    assert _system(tmp_path).free_gb(str(tmp_path / "not" / "yet")) > 0
