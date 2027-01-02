"""Трекери на борді: `GET /board/trackers` і `POST /board/trackers/<id>/test`.

Перелік — трекери Prowlarr зі станом; Prowlarr мовчить → `items: null`. Перевірка бере тіло трекера з Prowlarr сама,
тож пароль удруге не вводять; відповідь несе лише `status` і просте `reason`, без тексту від Prowlarr. Перевірка одна за раз:
друга під час першої — 409 `test_running`. Відповіді `POST` — `ok`, `failed`, `timeout`, `gone`, `off`; Prowlarr недосяжний — 503.
"""

from typing import Any

from fastapi import APIRouter, FastAPI

from application.settings.trackers import TrackerBoard


def install_board_trackers(app: FastAPI, *, board: TrackerBoard) -> None:
    router = APIRouter(prefix="/board/trackers", tags=["board-trackers"])

    @router.get("")
    async def listing() -> dict[str, Any]:
        rows = await board.listing()
        if rows is None:
            return {"items": None}
        return {
            "items": [
                {
                    "id": row.id,
                    "name": row.name,
                    "privacy": row.privacy,
                    "enabled": row.enabled,
                    "problem": row.problem,
                }
                for row in rows
            ]
        }

    @router.post("/{tracker_id}/test")
    async def test(tracker_id: int) -> dict[str, str]:
        result = await board.test(tracker_id)
        return {"status": result.status, "reason": result.reason}

    app.include_router(router)
