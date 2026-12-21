"""Додавання торента в TorrServer назовсім, поки поруч може йти перевірка тієї самої роздачі.

TorrServer не міняє назву наявного торента й не зберігає його повторним додаванням, а перевірка
прибирає лише торент під своєю назвою. Тому її торент прибираємо перед додаванням, і ще раз,
якщо перевірка встигла між нашими запитами.
"""

from application.ports.torrents import TorrentSource, TorrentStreamer
from domain.releases.ownership import CHECK_TITLE


async def keep_torrent(
    streamer: TorrentStreamer, source: TorrentSource, title: str, within: float
) -> None:
    for _ in range(2):
        if (await streamer.listed()).get(source.info_hash) == CHECK_TITLE:
            await streamer.remove(source.info_hash)
        await streamer.add(source, title, within, keep=True)
        if (await streamer.listed()).get(source.info_hash) != CHECK_TITLE:
            return
