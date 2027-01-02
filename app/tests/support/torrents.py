"""Фейки TorrServer, qBittorrent і ffprobe для BDD: віддають задане й запамʼятовують виклики."""

from collections.abc import Awaitable, Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

from application.ports.probe import ProbeData, ProbeFailed
from application.ports.torrents import (
    DownloadTorrent,
    TorrentFile,
    TorrentSource,
    TorrentsUnavailable,
)
from domain.releases.download_problem import TorrentState
from tests.support.clock import FakeClock

GB = 1024**3


def info_hash_of(link: str) -> str:
    """Сталий вигаданий hash роздачі за її лінком."""
    return link.encode().hex().ljust(40, "0")[:40]


class FakeStreamer:
    def __init__(self, clock: FakeClock) -> None:
        self._clock = clock
        self.torrents: dict[str, str] = {}  # hash → назва
        self.added: list[str] = []
        self.removed: list[str] = []
        self.down = False
        self.remove_fails = False
        self.no_files = False
        self.titles_added: dict[str, str] = {}  # hash → назва, з якою додали
        self.kept: set[str] = set()  # збережені в базі TorrServer
        self.preloaded: list[tuple[str, int]] = []
        self.file_list: list[TorrentFile] | None = None
        self.speeds: list[float] = []  # Мбіт/с: по одному на замір, далі нулі
        self.speed_waits: list[float] = []  # скільки секунд просили міряти
        self.files_delay = 0.0  # с, за які TorrServer віддає список файлів
        self.file_waits: list[float] = []  # скільки секунд просили чекати список файлів
        self.peer_count = 3  # скільки пірів бачить TorrServer
        self._waited: dict[str, float] = {}  # hash → скільки вже чекали список файлів
        self.topics: dict[str, str] = {}  # .torrent-лінк → hash, який віддає зараз
        self.dead_links: set[str] = set()
        self.files_by_hash: dict[str, list[TorrentFile]] = {}
        self.marks: dict[str, set[int]] = {}  # hash → переглянуті файли
        # Що робити, коли TorrServer міряє швидкість: тест у цю мить дивиться стан чи вибирає.
        self.on_speed: Callable[[], Awaitable[None]] | None = None

    async def listed(self) -> dict[str, str]:
        self._check()
        return dict(self.torrents)

    async def load(self, link: str, within: float) -> TorrentSource:
        self._check()
        if link in self.dead_links:
            raise TorrentsUnavailable(".torrent не віддано: HTTP 404")
        if link in self.topics:
            return TorrentSource(
                info_hash=self.topics[link], link=link, content=b"d4:infodee"
            )
        return TorrentSource(info_hash=info_hash_of(link), link=link)

    async def add(
        self, source: TorrentSource, title: str, within: float, *, keep: bool = False
    ) -> None:
        self._check()
        self.added.append(source.info_hash)
        self.titles_added[source.info_hash] = title
        # Як TorrServer: назву наявного торента повторне додавання не міняє.
        self.torrents.setdefault(source.info_hash, title)
        if keep:
            self.kept.add(source.info_hash)

    async def files(self, info_hash: str, within: float) -> list[TorrentFile]:
        self._check()
        self.file_waits.append(within)
        if self.no_files:
            self._clock.advance(timedelta(seconds=within))
            return []
        # Список зʼявляється через `files_delay` від першого запиту, скільки б разів не питали.
        remaining = self.files_delay - self._waited.get(info_hash, 0.0)
        if remaining > within:
            self._waited[info_hash] = self._waited.get(info_hash, 0.0) + within
            self._clock.advance(timedelta(seconds=within))
            return []
        self._clock.advance(timedelta(seconds=max(remaining, 0.0)))
        if info_hash in self.files_by_hash:
            return list(self.files_by_hash[info_hash])
        if self.file_list is not None:
            return list(self.file_list)
        return [
            TorrentFile(1, 5_000, "Film/info.nfo"),
            TorrentFile(2, 20 * GB, "Film/film.mkv"),
            TorrentFile(3, 100, "Film/subs.srt"),
        ]

    async def peers(self, info_hash: str) -> int:
        self._check()
        return self.peer_count

    async def viewed(self, info_hash: str) -> set[int]:
        self._check()
        return set(self.marks.get(info_hash, set()))

    async def mark_viewed(self, info_hash: str, file_id: int) -> None:
        self._check()
        self.marks.setdefault(info_hash, set()).add(file_id)

    async def rename(self, info_hash: str, title: str) -> None:
        self._check()
        self.torrents[info_hash] = title

    async def preload(self, info_hash: str, file_id: int) -> None:
        self.preloaded.append((info_hash, file_id))

    async def peak_speed(self, info_hash: str, within: float) -> float | None:
        self._check()
        if info_hash not in self.torrents:
            return None
        self.speed_waits.append(within)
        if self.on_speed is not None:
            await self.on_speed()
        self._clock.advance(timedelta(seconds=within))
        return self.speeds.pop(0) if self.speeds else 0.0

    async def remove(self, info_hash: str) -> None:
        self._check()
        if self.remove_fails:
            raise TorrentsUnavailable("TorrServer не відповідає")
        self.removed.append(info_hash)
        self.torrents.pop(info_hash, None)

    def stream_url(self, info_hash: str, file_id: int) -> str:
        return f"http://torrserver.test/stream?link={info_hash}&index={file_id}&play"

    def _check(self) -> None:
        if self.down:
            raise TorrentsUnavailable("TorrServer не відповідає")


class FakeDownloads:
    def __init__(self) -> None:
        self.items: dict[str, DownloadTorrent] = {}
        self.from_start: dict[str, int] = {}
        self.free: int | None = 500 * GB
        self.added: list[tuple[str, str, str]] = []  # hash, назва, категорія
        self.folders: dict[str, str] = {}  # hash → підтека скачування
        self.removed: list[tuple[str, bool]] = []  # hash, з файлами
        self.down = False
        self.stopped: list[str] = []
        self.files: dict[str, list[Path]] = {}  # hash → файли на диску

    def put(
        self,
        info_hash: str,
        *,
        name: str = "Фільм",
        category: str = "slate",
        progress: float = 0.0,
        size: int = 10 * GB,
        speed: int = 0,
        eta: int | None = None,
        content_path: str = "",
        finished: bool = True,
        state: TorrentState = TorrentState.ACTIVE,
        idle_seconds: int | None = None,
    ) -> None:
        self.items[info_hash] = DownloadTorrent(
            info_hash=info_hash,
            name=name,
            category=category,
            progress=progress,
            size=size,
            amount_left=int(size * (1 - progress)),
            speed=speed,
            eta=eta,
            content_path=content_path,
            finished=finished,
            state=state,
            idle_seconds=idle_seconds,
        )

    async def progress(self) -> dict[str, float]:
        self._check()
        return {h: t.progress for h, t in self.items.items()}

    async def torrents(self) -> list[DownloadTorrent]:
        self._check()
        return list(self.items.values())

    async def free_space(self) -> int | None:
        self._check()
        return self.free

    async def add(
        self, source: TorrentSource, name: str, category: str, folder: str = ""
    ) -> None:
        self._check()
        self.added.append((source.info_hash, name, category))
        self.folders[source.info_hash] = folder
        # Як qBittorrent з magnet: доки нема метаданих, розмір 0.
        self.put(source.info_hash, name=name, category=category, size=0)

    async def ready_from_start(self, info_hash: str) -> int | None:
        self._check()
        return self.from_start.get(info_hash)

    async def stop(self, info_hash: str) -> None:
        self._check()
        self.stopped.append(info_hash)

    async def remove(self, info_hash: str, *, with_files: bool) -> None:
        self._check()
        self.removed.append((info_hash, with_files))
        self.items.pop(info_hash, None)
        if with_files:
            for file in self.files.pop(info_hash, []):
                file.unlink()
                # Як qBittorrent: спорожнілі теки торента зникають, `movies/` і `shows/` лишаються.
                folder = file.parent
                while folder.name not in ("movies", "shows") and not any(
                    folder.iterdir()
                ):
                    folder.rmdir()
                    folder = folder.parent

    def _check(self) -> None:
        if self.down:
            raise TorrentsUnavailable("qBittorrent не відповідає")


def stream(kind: str, index: int, codec: str, **extra: Any) -> dict[str, Any]:
    return {"codec_type": kind, "index": index, "codec_name": codec, **extra}


class FakeProbe:
    """Відповідь ffprobe: типово HEVC з українською й англійською доріжками."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, float]] = []
        self.video_codec = "hevc"
        self.dv_profile: int | None = None
        self.moov_at_end = False
        self.interleave_gap: int | None = None
        self.failing = False
        self.unreadable: set[str] = set()  # hash роздач, чий файл не читається
        self.no_video: set[str] = (
            set()
        )  # hash роздач, чий файл читається, але без відео
        self.duration = 9600.0  # с
        self.audio_language: str | None = "ukr"  # None — доріжка без мови
        self.audio_title: str | None = "Дубляж"  # None — доріжка без назви
        # hash роздачі → назва її аудіодоріжок; інші роздачі — `audio_title`
        self.audio_titles: dict[str, str | None] = {}
        # hash роздачі → мови її аудіодоріжок (по доріжці на мову); інші роздачі — `audio_language`
        self.audio_languages: dict[str, tuple[str | None, ...]] = {}
        self.av1: set[str] = set()  # hash роздач, чий файл перекодовуватиме
        self.slow: set[str] = set()  # hash роздач, чий файл гальмуватиме (moov у кінці)
        self.bare = False  # доріжки без роздільності, кадрів, каналів і бітрейту
        # Що робити, коли ffprobe читає файл: тест у цю мить дивиться стан.
        self.on_probe: Callable[[], Awaitable[None]] | None = None

    async def probe(self, url: str, within: float) -> ProbeData:
        self.calls.append((url, within))
        if self.on_probe is not None:
            await self.on_probe()
        if self.failing or any(h in url for h in self.unreadable):
            raise ProbeFailed("ffprobe не прочитав файл")
        side = (
            []
            if self.dv_profile is None
            else [
                {
                    "side_data_type": "DOVI configuration record",
                    "dv_profile": self.dv_profile,
                }
            ]
        )
        languages = next(
            (v for h, v in self.audio_languages.items() if h in url),
            (self.audio_language,),
        )
        video_extra: dict[str, Any] = (
            {}
            if self.bare
            else {
                "width": 3840,
                "height": 2160,
                "r_frame_rate": "24000/1001",
                "bit_rate": "15000000",
                "color_transfer": "smpte2084",
            }
        )
        title = next(
            (v for h, v in self.audio_titles.items() if h in url), self.audio_title
        )
        audio_extra: dict[str, Any] = (
            {} if self.bare else {"channels": 6, "bit_rate": "640000"}
        )
        streams = [
            stream(
                "video",
                0,
                "av1" if any(h in url for h in self.av1) else self.video_codec,
                side_data_list=side,
                **video_extra,
            ),
            *(
                stream(
                    "audio",
                    1 + n,
                    "eac3",
                    **audio_extra,
                    tags=({} if title is None else {"title": title})
                    | ({} if language is None else {"language": language}),
                )
                for n, language in enumerate(languages)
            ),
            stream("subtitle", 1 + len(languages), "subrip", tags={"language": "eng"}),
        ]
        if any(h in url for h in self.no_video):
            streams = [s for s in streams if s["codec_type"] != "video"]
        return ProbeData(
            info={"streams": streams, "format": {"duration": str(self.duration)}},
            moov_at_end=self.moov_at_end or any(h in url for h in self.slow),
            interleave_gap=self.interleave_gap,
        )
