"""Порадник «як дивитись»: іконка і слово з бітрейту релізу й очікуваної швидкості рою (чисті функції)."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from domain.releases.chain_profile import (
    ChainConfig,
    effective_hdr,
    load_chain_config,
)
from domain.releases.release_parse import ParsedRelease

_ISO = re.compile(r"\b(iso|bdmv)\b", re.IGNORECASE)
_GREEN, _YELLOW = 2.0, 1.3  # швидкість / бітрейт
_FEW_SEEDERS = 2  # стільки сідерів і менше — не брати
DV_AFTER = "Dolby Vision (після скачування)"


@dataclass(frozen=True, slots=True)
class AdvisorConfig:
    link_mbps: int
    client_mbps: int
    per_seeder: float
    per_leecher: float


@dataclass(frozen=True, slots=True)
class AdviceRequest:
    """Що відомо про роздачу. `seeders < 0` — невідомо; `file_bytes` — найбільший відеофайл роздачі;
    `measured_mbps` — швидкість, виміряна під час перевірки файлу."""

    title: str
    size_bytes: int
    seeders: int
    leechers: int
    runtime_min: float | None
    episodes: int
    space_bytes: int
    file_bytes: int | None = None
    release: ParsedRelease | None = None
    dv_convert: bool = False
    measured_mbps: float | None = None
    bitrate_mbps: float | None = (
        None  # потрібна швидкість уже відома: тривалість не потрібна
    )


@dataclass(frozen=True, slots=True)
class Advice:
    advice: str
    bitrate_mbps: float | None
    limiter: str
    tv_hdr: str | None = None
    # Очікувана швидкість роздачі, Мбіт/с; None — невідома. Не бере участі в порівнянні порад.
    speed_mbps: float | None = field(default=None, compare=False)


def load_advisor_config(env: Mapping[str, str]) -> AdvisorConfig:
    return AdvisorConfig(
        link_mbps=int(env.get("TORR_LINK_MBPS", "380")),
        client_mbps=load_chain_config(env).link_mbps,
        per_seeder=float(env.get("TORR_MBPS_PER_SEEDER", "3")),
        per_leecher=float(env.get("TORR_MBPS_PER_LEECHER", "0.75")),
    )


def bitrate_mbps(
    size_bytes: float, runtime_min: float | None, episodes: int = 1
) -> float | None:
    """Мбіт/с = розмір × 8 / тривалість; для серіалу розмір ділиться на кількість серій. None — мало даних."""
    if not size_bytes or not runtime_min:
        return None
    return size_bytes * 8 / (episodes or 1) / (runtime_min * 60) / 1e6


def swarm_speed(seeders: int, leechers: int, cfg: AdvisorConfig) -> tuple[float, str]:
    """(Мбіт/с, що обмежує): сідери × per_seeder + лічери × per_leecher, не більше за мінімум лінії й клієнта."""
    raw = seeders * cfg.per_seeder + leechers * cfg.per_leecher
    cap, name = (
        (cfg.link_mbps, "лінія")
        if cfg.link_mbps < cfg.client_mbps
        else (cfg.client_mbps, "клієнт")
    )
    return (float(cap), name) if raw > cap else (float(raw), "сідери")


def _p7_remux(release: ParsedRelease | None) -> bool:
    return bool(release and release.source == "remux" and release.dv_profile == "P7")


def dv_convertible(release: ParsedRelease | None, chain: ChainConfig) -> bool:
    """P7 Remux, який ланцюг покаже як HDR10: переведення в P8.1 при ремуксі дасть Dolby Vision."""
    return (
        release is not None
        and _p7_remux(release)
        and chain.dv
        and effective_hdr(release, chain).hdr != "Dolby Vision"
    )


def _expected_speed(request: AdviceRequest, cfg: AdvisorConfig) -> tuple[float, str]:
    """(Мбіт/с, що обмежує): замір, а без нього — рій; (0, "") — нічого не відомо."""
    if request.measured_mbps is not None:
        return min(request.measured_mbps, cfg.link_mbps, cfg.client_mbps), "замір"
    if request.seeders < 0:
        return 0.0, ""
    return swarm_speed(request.seeders, request.leechers, cfg)


def advise(request: AdviceRequest, cfg: AdvisorConfig) -> Advice:
    """Іконка і слово поради, бітрейт і що обмежує швидкість; `space_bytes` — реальне вільне місце.

    `measured_mbps` важить більше за сідерів: з нею рахується швидкість (не більше за лінію й ТВ),
    а «мало сідерів» не кажеться. Без тривалості «не влізе» не кажеться: невідомо, чи піде стрім.
    `file_bytes` — розмір найбільшого відеофайлу: бітрейт рахується за ним (episodes тоді не
    потрібні), а розмір на диску й час скачування — за `size_bytes`.
    `dv_convert` — переведення P7 → P8.1 увімкнено й ланцюгу воно допоможе (див. dv_convertible):
    P7 Remux, що влазить на диск, — «🟢 скачати» і `tv_hdr` (що покаже ТВ після скачування;
    стрім лишається HDR10).
    """
    size = request.size_bytes
    bitrate = request.bitrate_mbps or (
        bitrate_mbps(request.file_bytes, request.runtime_min)
        if request.file_bytes
        else bitrate_mbps(size, request.runtime_min, request.episodes)
    )
    measured = request.measured_mbps
    known = measured is not None or request.seeders >= 0
    speed, limiter = _expected_speed(request, cfg)
    speed_mbps = round(speed, 1) if limiter else None
    tv_hdr = None

    if measured is None and 0 <= request.seeders <= _FEW_SEEDERS:
        advice = "🔴 не брати (мало сідерів)"
    elif _ISO.search(request.title):
        advice = "🔴 не брати (ISO)"
    elif (
        request.dv_convert
        and _p7_remux(request.release)
        and size
        and size <= request.space_bytes
    ):
        advice = "🟢 скачати"
        tv_hdr = DV_AFTER
    elif bitrate and known and speed / bitrate >= _GREEN:
        advice = "🟢 стрім"
    elif bitrate and known and speed / bitrate >= _YELLOW:
        advice = "🟡 стрім, дай буфер"
    elif size and size > request.space_bytes:
        if bitrate:
            advice, limiter = "🔴 не брати (не влізе)", "диск"
        else:
            advice = "🔵 мало даних"
    elif bitrate and known:
        hours = max(1, round(size * 8 / (speed * 1e6) / 3600))
        advice = f"🔵 скачати ~{hours} год"
    else:
        advice = "🔵 скачати (мало даних)"
    return Advice(
        advice=advice,
        bitrate_mbps=None if bitrate is None else round(bitrate, 1),
        limiter=limiter,
        tv_hdr=tv_hdr,
        speed_mbps=speed_mbps,
    )
