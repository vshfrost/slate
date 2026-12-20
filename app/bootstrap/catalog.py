"""Каталог назв зі налаштувань: контейнер і перенесення зі старого агента збирають його однаково."""

from sqlalchemy.ext.asyncio import AsyncEngine

from bootstrap.settings import Settings
from infrastructure.db.runtimes.repository import StoredMovieRuntimes
from infrastructure.media.jellyfin_catalog import JellyfinCatalog
from infrastructure.media.tvmaze import TvmazeShows
from infrastructure.media.wikidata import WikidataRuntimes


def build_catalog(settings: Settings, engine: AsyncEngine) -> JellyfinCatalog:
    """Назву, рік, постер і id дає Jellyfin; серіали (серії, сезон, тривалість серії) — TVmaze, тривалість фільму — Wikidata (знайдену запам'ятовує база)."""
    return JellyfinCatalog(
        base_url=str(settings.jellyfin_url),
        api_key=settings.jellyfin_api_key.get_secret_value(),
        timeout=settings.catalog_timeout_seconds,
        wikidata=StoredMovieRuntimes(
            WikidataRuntimes(
                base_url=str(settings.wikidata_url),
                timeout=settings.wikidata_timeout_seconds,
            ),
            engine,
        ),
        tvmaze=TvmazeShows(
            base_url=str(settings.tvmaze_url), timeout=settings.catalog_timeout_seconds
        ),
    )
