"""Серії сезону роздачі в рядку журналу."""

from application.ports.viewing import SeasonProgress
from infrastructure.db.viewing.tables import ViewRow


def progress_values(progress: SeasonProgress | None) -> dict[str, object]:
    if progress is None:
        return {}
    return {
        "series_season": progress.season,
        "series_have": progress.have,
        "series_total": progress.total,
        "update_url": progress.update_url or None,
        "watch_block": progress.block or None,
    }


def progress_of(row: ViewRow) -> SeasonProgress | None:
    if row.series_season is None or row.series_have is None:
        return None
    return SeasonProgress(
        season=row.series_season,
        have=row.series_have,
        total=row.series_total,
        update_url=row.update_url or "",
        block=row.watch_block or "",
    )
