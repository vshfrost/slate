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
        # Справжня мертва роздача: напіввідкриті з'єднання DHT у total_peers, живих пірів нема.
        return json.dumps(
            {"hash": HASH, "total_peers": 3, "active_peers": None}
        ).encode()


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


class _LivePeers(_NoMetadata):
    def _call(
        self, path: str, data: bytes | None = None, *args: object, **kw: object
    ) -> bytes:
        if path.startswith("/stream"):
            raise TorrentsUnavailable("TorrServer не відповідає")
        return json.dumps(
            {"hash": HASH, "total_peers": 5, "active_peers": 2, "connected_seeders": 1}
        ).encode()


@pytest.mark.anyio
async def test_peers_counts_active_ones_not_half_open_total() -> None:
    live = _LivePeers(base_url="http://ts", prowlarr_url="", api_key="")
    assert await live.peers(HASH) == 2
