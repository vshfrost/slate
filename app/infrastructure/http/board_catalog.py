"""`GET /board/catalog?query=`: тайтли каталогу за назвою (до 10), найкращі збіги першими."""

from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, Query

from application.board.catalog_search import SearchCatalog


def install_board_catalog(app: FastAPI, *, search: SearchCatalog) -> None:
    router = APIRouter(prefix="/board/catalog", tags=["board-catalog"])

    @router.get("")
    async def find(query: Annotated[str, Query()] = "") -> dict[str, Any]:
        return {"items": [asdict(title) for title in await search(query)]}

    app.include_router(router)
