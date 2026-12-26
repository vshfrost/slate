"""Ліміт місця й профіль ТВ, як їх бачать пошук, скачування й лист очікування: читаються з бази щоразу."""

from dataclasses import dataclass, replace
from typing import Protocol

from application.settings.desk import AppSettings, CurrentSettings
from domain.releases.chain_profile import ChainConfig, load_chain_config
from domain.settings.values import DEFAULT_LANGUAGES, DEFAULT_MIN_QUALITY
from domain.viewing.advisor import AdvisorConfig, load_advisor_config

GIB = 1024**3


@dataclass(frozen=True, slots=True)
class ViewProfile:
    limit_bytes: int
    chain: ChainConfig
    advisor: AdvisorConfig
    languages: tuple[str, ...] = DEFAULT_LANGUAGES  # мови озвучення в порядку груп
    min_quality: str = (
        DEFAULT_MIN_QUALITY  # нижчі роздачі не перевіряємо й не показуємо
    )
    screeners: bool = False  # чи брати екранки
    disabled_trackers: frozenset[str] = frozenset()  # трекери, чиїх роздач не показуємо


class CurrentProfile(Protocol):
    async def current(self) -> ViewProfile: ...


def profile_of(settings: AppSettings) -> ViewProfile:
    chain = replace(
        load_chain_config({}),
        dv=settings.tv_dolby_vision,
        link_mbps=settings.tv_max_mbps,
    )
    return ViewProfile(
        limit_bytes=settings.download_limit_gb * GIB,
        chain=chain,
        advisor=replace(load_advisor_config({}), client_mbps=chain.link_mbps),
        languages=settings.languages,
        min_quality=settings.min_quality,
        screeners=settings.screeners,
        disabled_trackers=settings.disabled_trackers,
    )


@dataclass(frozen=True, slots=True)
class LiveProfile:
    settings: CurrentSettings

    async def current(self) -> ViewProfile:
        return profile_of(await self.settings.current())
