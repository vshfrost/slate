"""`POST /board/releases/<hash>/remove`: прибрати стрім, скачане з файлами чи лише торент.

`202` — прибирання поставлено в чергу воркера, `200` — зроблено, `404` — роздачі вже нема (чужа категорія теж).
"""

from fastapi import APIRouter, FastAPI, Response
from pydantic import BaseModel

from application.board.remove import Outcome, RemoveMode, RemoveRelease


class RemoveRequest(BaseModel):
    mode: RemoveMode


class RemoveBody(BaseModel):
    status: Outcome


def install_board_remove(app: FastAPI, *, remove: RemoveRelease) -> None:
    router = APIRouter(tags=["board"])

    @router.post("/board/releases/{info_hash}/remove", response_model=RemoveBody)
    async def remove_release(
        info_hash: str, body: RemoveRequest, response: Response
    ) -> RemoveBody:
        status = await remove.execute(info_hash, body.mode)
        response.status_code = 202 if status == "queued" else 200
        return RemoveBody(status=status)

    app.include_router(router)
