"""Копії постерів творів: `GET /works/{id}/poster`, менша — `?size=small`."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, FastAPI, Response

from application.works.poster import WorkPoster
from domain.shared.errors import NotFound

DAY = 24 * 3600


def install_work_posters(app: FastAPI, *, poster: WorkPoster) -> None:
    router = APIRouter(tags=["works"])

    @router.get("/works/{work_id}/poster", response_class=Response)
    async def work_poster(
        work_id: UUID, size: Literal["full", "small"] = "full"
    ) -> Response:
        image = await poster.execute(work_id, small=size == "small")
        if image is None:
            raise NotFound("Постера нема")
        return Response(
            content=image,
            media_type="image/jpeg",
            headers={"Cache-Control": f"public, max-age={DAY}"},
        )

    app.include_router(router)
