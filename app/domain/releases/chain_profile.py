"""Профіль ланцюга відтворення: конфіг і ефективний HDR (чиста функція без мережі й запису)."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from domain.releases.release_parse import ParsedRelease

_OFF = ("0", "false", "no", "")
_WARN = "кольори можуть бути неправильні"


@dataclass(frozen=True, slots=True)
class ChainConfig:
    dv: bool
    dv_p7: Literal["hdr10", "dv"]
    hdr10plus: bool
    link_mbps: int
    audio_passthrough: bool
    prefer: str


@dataclass(frozen=True, slots=True)
class EffectiveHdr:
    """Що реально покаже екран і попередження (порожнє, коли його нема)."""

    hdr: Literal["Dolby Vision", "HDR10+", "HDR10", "SDR"]
    note: str


def load_chain_config(env: Mapping[str, str]) -> ChainConfig:
    def flag(name: str, default: str) -> bool:
        return env.get(name, default).strip().lower() not in _OFF

    p7 = env.get("TORR_CHAIN_DV_P7", "hdr10").strip().lower()
    return ChainConfig(
        dv=flag("TORR_CHAIN_DV", "1"),
        dv_p7="dv" if p7 == "dv" else "hdr10",
        hdr10plus=flag("TORR_CHAIN_HDR10PLUS", "0"),
        link_mbps=int(env.get("TORR_CLIENT_LINK_MBPS", "150")),
        audio_passthrough=flag("TORR_AUDIO_PASSTHROUGH", "0"),
        prefer=env.get("TORR_PREFER", "dv").strip().lower(),
    )


def effective_hdr(release: ParsedRelease, cfg: ChainConfig) -> EffectiveHdr:
    """Звук (`audio`) тут не враховується: без passthrough він не впливає на HDR."""
    profile = release.dv_profile
    if profile:
        if cfg.dv and (profile != "P7" or cfg.dv_p7 == "dv"):
            return EffectiveHdr("Dolby Vision", "")
        return EffectiveHdr("HDR10", _WARN if profile == "P5" else "")
    if release.hdr == "HDR10+":
        return EffectiveHdr("HDR10+" if cfg.hdr10plus else "HDR10", "")
    return EffectiveHdr(release.hdr or "SDR", "")
