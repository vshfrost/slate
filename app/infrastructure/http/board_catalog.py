"""`GET /board/catalog?query=`: тайтли каталогу за назвою (до 10), найкращі збіги першими.

З `group=series` серіал іде один раз, а номер сезону в кінці запиту віддається окремо; сезони — `/seasons?group=series`.
"""

from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, Query

from application.board.catalog_search import SearchCatalog


def install_board_catalog(app: FastAPI, *, search: SearchCatalog) -> None:
    router = APIRouter(prefix="/board/catalog", tags=["board-catalog"])

    @router.get("")
    async def find(
        query: Annotated[str, Query()] = "",
        group: Annotated[Literal["series"] | None, Query()] = None,
    ) -> dict[str, Any]:
        if group == "series":
            result = await search.series(query)
            return {
                "title": result.title,
                "season": result.season,
                "items": [asdict(title) for title in result.items],
            }
        return {
            "items": [asdict(title) for title in await search(query, by_season=True)]
        }

    @router.get("/seasons")
    async def seasons(
        tmdb_id: Annotated[int, Query()],
        group: Annotated[Literal["series"] | None, Query()] = None,
    ) -> dict[str, Any]:
        if group == "series":
            status, rows = await search.season_grid(tmdb_id)
            return {"status": status, "items": [asdict(row) for row in rows]}
        return {"items": [asdict(title) for title in await search.seasons_of(tmdb_id)]}

    app.include_router(router)
