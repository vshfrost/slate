"""Знайдений у TMDB твір у даних задачі (JSON)."""

from application.ports.job_queue import JsonValue
from application.ports.media import TitleMatch


def match_to_json(match: TitleMatch | None) -> JsonValue:
    if match is None:
        return None
    return {
        "tmdb_id": match.tmdb_id,
        "kind": match.kind,
        "title": match.title,
        "poster": match.poster,
    }


def match_from_json(data: JsonValue) -> TitleMatch | None:
    if not isinstance(data, dict):
        return None
    poster = data.get("poster")
    return TitleMatch(
        tmdb_id=int(str(data["tmdb_id"])),
        kind="tv" if data["kind"] == "tv" else "movie",
        title=str(data["title"]),
        poster=None if poster is None else str(poster),
    )
