"""План `slate install`: порядок кроків, пропуск готового, порти, закріплені завантаження."""

import re

from application.install.artifacts import (
    DOVI_TOOL,
    FLARESOLVERR,
    JELLYFIN_KEY,
    PROWLARR,
    TORRSERVER,
)
from application.install.plan import make_plan
from application.install.steps import build_steps

KEYS = [
    "slate",
    "postgresql",
    "ffmpeg",
    "mkvtoolnix",
    "qbittorrent-nox",
    "ufw",
    "torrserver",
    "prowlarr",
    "flaresolverr",
    "dovi-tool",
    "jellyfin",
]


def test_steps_follow_the_order_of_the_card() -> None:
    assert [step.key for step in build_steps()] == KEYS


def test_nothing_installed_means_every_step_runs_in_order() -> None:
    plan = make_plan(build_steps(), done=set())
    assert [item.key for item in plan] == KEYS
    assert {item.action for item in plan} == {"install"}


def test_installed_steps_are_skipped_and_the_rest_keep_their_order() -> None:
    plan = make_plan(build_steps(), done={"postgresql", "ffmpeg", "jellyfin"})
    assert [item.key for item in plan if item.action == "skip"] == [
        "postgresql",
        "ffmpeg",
        "jellyfin",
    ]
    assert [item.key for item in plan if item.action == "install"] == [
        key for key in KEYS if key not in {"postgresql", "ffmpeg", "jellyfin"}
    ]


def test_plan_numbers_steps_from_one_out_of_the_total() -> None:
    plan = make_plan(build_steps(), done=set())
    assert [item.number for item in plan] == list(range(1, 12))
    assert {item.total for item in plan} == {11}


def test_everything_installed_means_nothing_runs() -> None:
    plan = make_plan(build_steps(), done=set(KEYS))
    assert {item.action for item in plan} == {"skip"}


def test_services_claim_their_ports() -> None:
    ports = {
        step.key: [(port.number, port.owners) for port in step.ports]
        for step in build_steps()
        if step.ports
    }
    assert ports == {
        "postgresql": [(5432, ("postgres",))],
        "qbittorrent-nox": [(8080, ("qbittorrent-nox",))],
        "torrserver": [(8090, ("TorrServer",))],
        "prowlarr": [(9696, ("Prowlarr",))],
        "flaresolverr": [(8191, ("flaresolverr",))],
        "jellyfin": [(8096, ("jellyfin",))],
    }


def test_github_binaries_are_pinned_to_a_version_and_a_checksum() -> None:
    for artifact in (TORRSERVER, PROWLARR, FLARESOLVERR, DOVI_TOOL):
        assert artifact.version, artifact.name
        assert artifact.url.startswith("https://github.com/"), artifact.name
        assert "/releases/download/" in artifact.url, artifact.name
        assert artifact.version in artifact.url, artifact.name
        assert re.fullmatch(r"[0-9a-f]{64}", artifact.sha256), artifact.name


def test_repository_key_of_jellyfin_is_pinned_by_checksum() -> None:
    assert JELLYFIN_KEY.url.startswith("https://")
    assert re.fullmatch(r"[0-9a-f]{64}", JELLYFIN_KEY.sha256)
