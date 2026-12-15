"""Профіль ланцюга відтворення (заглушка: реалізація в наступному коміті)."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from domain.releases.release_parse import ParsedRelease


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
    hdr: Literal["Dolby Vision", "HDR10+", "HDR10", "SDR"]
    note: str


def load_chain_config(env: Mapping[str, str]) -> ChainConfig:
    return ChainConfig(False, "hdr10", False, 0, False, "")


def effective_hdr(release: ParsedRelease, cfg: ChainConfig) -> EffectiveHdr:
    return EffectiveHdr("SDR", "stub")
