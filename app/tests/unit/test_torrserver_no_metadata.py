"""TorrServer без метаданих: `/stream?stat` висить до тайм-ауту, `/torrents get` відповідає одразу."""

import json

import pytest

from application.ports.torrents import TorrentsUnavailable
from infrastructure.torrents.torrserver import TorrServer

HASH = "a" * 40


class _NoMetadata(TorrServer):
    def _call(
        self, path: str, data: bytes | None = None, *args: object, **kw: object
    ) -> bytes:
        if path.startswith("/stream"):
            raise TorrentsUnavailable("TorrServer не відповідає")  # тайм-аут запиту
        return json.dumps({"hash": HASH, "total_peers": 0}).encode()


@pytest.fixture
def adapter() -> TorrServer:
    return _NoMetadata(base_url="http://ts", prowlarr_url="", api_key="")


@pytest.mark.anyio
async def test_files_without_metadata_is_empty_list_not_error(
    adapter: TorrServer,
) -> None:
    assert await adapter.files(HASH, 0.3) == []


@pytest.mark.anyio
async def test_peers_read_without_waiting_for_metadata(adapter: TorrServer) -> None:
    assert await adapter.peers(HASH) == 0
