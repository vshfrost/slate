"""Акаунти борди: `GET /board/viewers` → `{"items": [{"id", "name"}]}`. Лише читання."""

from uuid import UUID

from fastapi import APIRouter, FastAPI
from pydantic import BaseModel

from application.viewers.list import ListViewers


class ViewerBody(BaseModel):
    id: UUID
    name: str


class ViewersBody(BaseModel):
    items: list[ViewerBody]


def install_board_viewers(app: FastAPI, *, viewers: ListViewers) -> None:
    router = APIRouter(tags=["board"])

    @router.get("/board/viewers", response_model=ViewersBody)
    async def list_viewers() -> ViewersBody:
        return ViewersBody(
            items=[
                ViewerBody(id=viewer.id, name=viewer.name)
                for viewer in await viewers.execute()
            ]
        )

    app.include_router(router)
