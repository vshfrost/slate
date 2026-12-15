"""Порадник «як дивитись»: іконка і слово з бітрейту релізу й очікуваної швидкості рою (чисті функції)."""

from collections.abc import Mapping
from dataclasses import dataclass

from domain.releases.chain_profile import ChainConfig
from domain.releases.release_parse import ParsedRelease

DV_AFTER = "Dolby Vision (після скачування)"


@dataclass(frozen=True, slots=True)
class AdvisorConfig:
    link_mbps: int
    client_mbps: int
    per_seeder: float
    per_leecher: float


@dataclass(frozen=True, slots=True)
class AdviceRequest:
    """Що відомо про роздачу. `seeders < 0` — невідомо; `file_bytes` — найбільший відеофайл з .torrent."""

    title: str
    size_bytes: int
    seeders: int
    leechers: int
    runtime_min: int | None
    episodes: int
    space_bytes: int
    file_bytes: int | None = None
    release: ParsedRelease | None = None
    dv_convert: bool = False


@dataclass(frozen=True, slots=True)
class Advice:
    advice: str
    bitrate_mbps: float | None
    limiter: str
    tv_hdr: str | None = None


def load_advisor_config(env: Mapping[str, str]) -> AdvisorConfig:
    return AdvisorConfig(0, 0, 0.0, 0.0)


def bitrate_mbps(
    size_bytes: float, runtime_min: float | None, episodes: int = 1
) -> float | None:
    return 0.0


def swarm_speed(seeders: int, leechers: int, cfg: AdvisorConfig) -> tuple[float, str]:
    return (0.0, "")


def dv_convertible(release: ParsedRelease | None, chain: ChainConfig) -> bool:
    return False


def advise(request: AdviceRequest, cfg: AdvisorConfig) -> Advice:
    return Advice("", None, "")
