"""Картка запису `/log`: усе, що журнал зберіг про додавання. Невідоме — «невідомо»."""

from datetime import tzinfo

from application.ports.viewing import JournalCard
from domain.releases.file_facts import AudioFacts, FileFacts, SubtitleFacts, VideoFacts

UNKNOWN = "невідомо"
# Telegram приймає 4096 знаків разом із заголовком повідомлення; решта — запас.
TEXT_LIMIT = 4000
_GB, _MEGA, _KILO = 1_000_000_000, 1_000_000, 1000
_HIDDEN = "Приховано рядків: {}"
_REMUX = {
    "done": "готово",
    "clean": "не потрібен",
    "skipped": "пропущено: кілька відеофайлів",
    "failed": "помилка",
}


def _length(text: str) -> int:
    """Telegram рахує довжину в UTF-16."""
    return len(text.encode("utf-16-le")) // 2


def _count(value: int | None) -> str:
    return UNKNOWN if value is None else str(value)


def _clock(seconds: float) -> str:
    hours, rest = divmod(round(seconds), 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}"


def _mbps(value: float | None) -> str:
    return UNKNOWN if value is None else f"{round(value, 1):g} Мбіт/с"


def _gigabytes(size: int | None) -> str:
    return UNKNOWN if not size else f"{size / _GB:.1f} ГБ"


def _joined(parts: list[str | None]) -> str:
    return " · ".join(part for part in parts if part) or UNKNOWN


def _video(video: VideoFacts | None) -> str:
    if video is None:
        return UNKNOWN
    size = f"{video.width}×{video.height}" if video.width and video.height else None
    return _joined(
        [
            video.codec,
            size,
            video.hdr,
            None if video.frame_rate is None else f"{video.frame_rate:g} к/с",
            None
            if video.bitrate is None
            else f"{round(video.bitrate / _MEGA, 1):g} Мбіт/с",
        ]
    )


def _audio(track: AudioFacts) -> str:
    return _joined(
        [
            track.language,
            track.codec,
            track.spatial,
            None if track.channels is None else f"{track.channels} кан.",
            None if track.bitrate is None else f"{track.bitrate // _KILO} кбіт/с",
            track.title,
        ]
    )


def _subtitle(track: SubtitleFacts) -> str:
    return _joined([track.language, track.format, track.title])


def _tracks(name: str, tracks: list[str] | None) -> tuple[str, list[str]]:
    """Заголовок і рядки доріжок; `None` — файл не перевірявся."""
    if tracks is None:
        return f"{name}: {UNKNOWN}", []
    if not tracks:
        return f"{name}: немає", []
    return f"{name} ({len(tracks)}):", [
        f"  {number}. {line}" for number, line in enumerate(tracks, 1)
    ]


def _duration(file: FileFacts | None) -> str:
    return UNKNOWN if file is None or file.duration is None else _clock(file.duration)


def _download(card: JournalCard) -> list[str]:
    done = card.download_complete
    seconds = card.download_seconds
    return [
        f"Розмір скачаного: {_gigabytes(card.size)}",
        f"Середня швидкість: {_mbps(card.average_mbps)}",
        f"Скачування тривало: {UNKNOWN if seconds is None else _clock(seconds)}",
        "Скачування завершено: "
        + (
            UNKNOWN
            if done is None
            else "так"
            if done
            else "ні (торент прибрано до завершення)"
        ),
        f"Ремукс: {_REMUX.get(card.remux_result or '', card.remux_result or UNKNOWN)}",
    ]


def _replaced(card: JournalCard) -> str:
    line = "Стан: замінено новішою роздачею"
    if card.cleanup_pending:
        line += "; ⚠️ торент ще не прибрано з TorrServer"
    return line


def render(card: JournalCard, zone: tzinfo) -> str:
    file = card.file
    top = [
        card.title,
        f"Хто: {card.who or card.role or UNKNOWN}",
        f"Коли: {card.watched_at.astimezone(zone):%d.%m.%Y %H:%M}",
        f"Спосіб: {'⬇️ скачування' if card.downloaded else '▶️ стрім'}",
        f"Тип: {'серіал' if card.series else 'фільм'}",
        f"Якість: {card.quality or UNKNOWN}",
        f"Назва роздачі: {card.original_title or UNKNOWN}",
        f"Трекер: {card.tracker or UNKNOWN}",
        f"Хеш: {card.info_hash or UNKNOWN}",
        f"Розмір роздачі: {_gigabytes(card.release_size)}",
        f"Сіди: {_count(card.seeders)}",
        f"Лічери: {_count(card.leechers)}",
        f"Порада: {card.advice or UNKNOWN}",
        f"Перевірка файлу: {card.check_verdict or UNKNOWN}",
        f"Тривалість файлу: {_duration(file)}",
        f"Відео: {_video(None if file is None else file.video)}",
    ]
    if card.note:
        top.insert(14, f"Нотатка: {card.note}")
    if card.replaced:
        top.insert(5, _replaced(card))
    sections = [
        _tracks(
            "Аудіо",
            None if file is None else [_audio(t) for t in file.audio],
        ),
        _tracks(
            "Субтитри",
            None if file is None else [_subtitle(t) for t in file.subtitles],
        ),
    ]
    tail = [f"Пікова швидкість: {_mbps(card.peak_mbps)}"]
    if card.downloaded:
        tail += _download(card)
    fixed = [*top, *(head for head, _ in sections), *tail]
    room = TEXT_LIMIT - _length("\n".join(fixed)) - _length(_HIDDEN.format(99_999))
    hidden = 0
    body = list(top)
    for head, tracks in sections:
        body.append(head)
        for line in tracks:
            room -= _length(line) + 1
            if hidden or room < 0:
                hidden += 1
            else:
                body.append(line)
    body += tail
    if hidden:
        body.append(_HIDDEN.format(hidden))
    return "\n".join(body)
