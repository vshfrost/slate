"""Вердикт за даними ffprobe: стрім ок, гальмуватиме чи краще інша роздача (чисті функції)."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from domain.releases.file_facts import (
    AudioFacts,
    FileFacts,
    SubtitleFacts,
    VideoFacts,
)

# Звук і відео в один момент часу далі одне від одного за цей поріг → погане переплетення.
MAX_INTERLEAVE_GAP = 100 * 1024 * 1024
SAMPLE_SECONDS = 10
_SAMPLE_POINTS = (0, 0.25, 0.5, 0.75, 0.95)  # частки тривалості, де міряємо


class Verdict(StrEnum):
    STREAM_OK = "stream_ok"
    SLOW = "slow"
    BETTER_RELEASE = "better_release"
    UNKNOWN = "unknown"


_DV = "Dolby Vision "  # початок `VideoFacts.hdr` для Dolby Vision: далі профіль
_WARN = "на клієнті без підтримки Jellyfin перекодовуватиме"
# (тип доріжки, codec_name) → (повідомлення, чи радимо іншу роздачу).
# PGS/DTS/TrueHD клієнт (Xiaomi TV Stick 4K) декодує сам: лише попередження.
_TRANSCODE = {
    ("subtitle", "hdmv_pgs_subtitle"): (f"PGS-субтитри: {_WARN}", False),
    ("video", "av1"): ("AV1: Jellyfin перекодовуватиме, сервер не потягне", True),
    ("audio", "dts"): (f"DTS: {_WARN}", False),
    ("audio", "truehd"): (f"TrueHD: {_WARN}", False),
}


@dataclass(frozen=True, slots=True)
class Track:
    index: int
    codec: str
    language: str
    title: str


@dataclass(frozen=True, slots=True, kw_only=True)
class FileAnalysis:
    verdict: Verdict
    problems: tuple[str, ...] = ()
    video: tuple[Track, ...] = ()
    audio: tuple[Track, ...] = ()
    subtitles: tuple[Track, ...] = ()
    dv_profile: str | None = None  # «P7» — з DOVI configuration record
    slow: bool = False  # погане переплетення чи moov у кінці: лікується ремуксом
    slowness: tuple[str, ...] = ()  # чому `slow`: для памʼяті прочитаних доріжок
    duration: float | None = None  # секунд
    frame_rate: str = ""  # «24000/1001»
    facts: FileFacts | None = None  # для журналу; None — файл не читали


def _streams(info: Mapping[str, Any], kind: str) -> list[Mapping[str, Any]]:
    return [s for s in info.get("streams") or [] if s.get("codec_type") == kind]


def _track(stream: Mapping[str, Any]) -> Track:
    tags = stream.get("tags") or {}
    return Track(
        stream.get("index", -1),
        str(stream.get("codec_name", "")),
        str(tags.get("language") or "und").lower(),
        str(tags.get("title", "")),
    )


def _dv_profile(video: Sequence[Mapping[str, Any]]) -> str | None:
    for stream in video:
        for data in stream.get("side_data_list") or []:
            if (
                data.get("side_data_type") == "DOVI configuration record"
                and "dv_profile" in data
            ):
                return f"P{int(data['dv_profile'])}"
    return None


def _judge(
    slow: Sequence[str], profile: str | None, codecs: Iterable[tuple[str, str]]
) -> tuple[Verdict, tuple[str, ...]]:
    """(вердикт, проблеми) за причинами повільності, профілем DV і кодеками доріжок (тип, codec_name)."""
    warnings: list[str] = []
    if profile == "P5":
        warnings.append("Dolby Vision профілю 5: лише DV-плеєр")
    other: list[str] = []
    seen: set[str] = set()
    for kind, codec in codecs:
        hit = _TRANSCODE.get((kind, codec))
        if hit and hit[0] not in seen:
            seen.add(hit[0])
            (other if hit[1] else warnings).append(hit[0])
    verdict = (
        Verdict.BETTER_RELEASE if other else Verdict.SLOW if slow else Verdict.STREAM_OK
    )
    return verdict, (*slow, *other, *warnings)


def analysis_of_facts(facts: FileFacts, slowness: Sequence[str] = ()) -> FileAnalysis:
    """Вердикт за фактами, колись прочитаними з файлу, і причинами його повільності."""
    video = facts.video
    hdr = video.hdr if video else None
    profile = hdr.removeprefix(_DV) if hdr and hdr.startswith(_DV) else None
    verdict, problems = _judge(
        slowness,
        profile,
        [
            *([("video", video.codec or "")] if video else []),
            *(("audio", track.codec or "") for track in facts.audio),
            *(("subtitle", track.format or "") for track in facts.subtitles),
        ],
    )
    return FileAnalysis(
        verdict=verdict,
        problems=problems,
        dv_profile=profile,
        slow=bool(slowness),
        slowness=tuple(slowness),
        duration=facts.duration,
        facts=facts,
    )


def analyze(
    info: Mapping[str, Any],
    *,
    moov_at_end: bool = False,
    interleave_gap: int | None = None,
) -> FileAnalysis:
    """Вердикт за JSON `ffprobe -show_format -show_streams` і двома ознаками контейнера."""
    by_kind = {kind: _streams(info, kind) for kind in ("video", "audio", "subtitle")}
    slow: list[str] = []
    if interleave_gap is not None and interleave_gap > MAX_INTERLEAVE_GAP:
        slow.append("погане переплетення відео й звуку у файлі")
    if moov_at_end:
        slow.append("повільний старт стріму: moov у кінці файлу")

    profile = _dv_profile(by_kind["video"])
    verdict, problems = _judge(
        slow,
        profile,
        [
            (kind, str(stream.get("codec_name", "")))
            for kind, streams in by_kind.items()
            for stream in streams
        ],
    )
    return FileAnalysis(
        verdict=verdict,
        problems=problems,
        video=tuple(map(_track, by_kind["video"])),
        audio=tuple(map(_track, by_kind["audio"])),
        subtitles=tuple(map(_track, by_kind["subtitle"])),
        dv_profile=profile,
        slow=bool(slow),
        slowness=tuple(slow),
        duration=_duration(info),
        frame_rate=str(by_kind["video"][0].get("r_frame_rate", ""))
        if by_kind["video"]
        else "",
        facts=_facts(info, by_kind, profile),
    )


def _facts(
    info: Mapping[str, Any],
    by_kind: Mapping[str, Sequence[Mapping[str, Any]]],
    dv_profile: str | None,
) -> FileFacts:
    """Усе, що ffprobe сказав про файл; чого не сказав — `None`."""
    video = by_kind["video"]
    return FileFacts(
        duration=_duration(info),
        video=_video_facts(video[0], dv_profile) if video else None,
        audio=tuple(
            AudioFacts(
                language=_tag(s, "language"),
                codec=_text(s.get("codec_name")),
                channels=_number(s.get("channels")),
                bitrate=_bitrate(s),
                title=_tag(s, "title"),
                spatial=_spatial(s),
            )
            for s in by_kind["audio"]
        ),
        subtitles=tuple(
            SubtitleFacts(
                language=_tag(s, "language"),
                format=_text(s.get("codec_name")),
                title=_tag(s, "title"),
            )
            for s in by_kind["subtitle"]
        ),
    )


_HDR = {"smpte2084": "HDR10", "arib-std-b67": "HLG"}


def _video_facts(stream: Mapping[str, Any], dv_profile: str | None) -> VideoFacts:
    transfer = _text(stream.get("color_transfer"))
    if dv_profile is not None:
        hdr: str | None = f"Dolby Vision {dv_profile}"
    elif transfer is None:
        hdr = None
    else:
        hdr = _HDR.get(transfer, "SDR")
    return VideoFacts(
        codec=_text(stream.get("codec_name")),
        width=_number(stream.get("width")),
        height=_number(stream.get("height")),
        hdr=hdr,
        frame_rate=_frame_rate(stream.get("r_frame_rate")),
        bitrate=_bitrate(stream),
    )


def _spatial(stream: Mapping[str, Any]) -> str | None:
    """Обʼємний звук за `profile` ffprobe: «… + Dolby Atmos», «… + DTS:X»."""
    profile = str(stream.get("profile") or "").lower()
    if "atmos" in profile:
        return "Dolby Atmos"
    if "dts:x" in profile:
        return "DTS:X"
    return None


def _text(value: object) -> str | None:
    return str(value) if value else None


def _tag(stream: Mapping[str, Any], name: str) -> str | None:
    value = _text((stream.get("tags") or {}).get(name))
    return value.lower() if value and name == "language" else value


def _number(value: object) -> int | None:
    try:
        number = int(str(value))
    except ValueError:
        return None
    return number if number > 0 else None


def _bitrate(stream: Mapping[str, Any]) -> int | None:
    # mkv не пише `bit_rate` у доріжку, а кладе в тег `BPS`.
    return _number(stream.get("bit_rate")) or _number(
        (stream.get("tags") or {}).get("BPS")
    )


def _frame_rate(value: object) -> float | None:
    try:
        top, _, bottom = str(value).partition("/")
        rate = float(top) / float(bottom or 1)
    except ValueError, ZeroDivisionError:
        return None
    return round(rate, 3) if rate > 0 else None


def _duration(info: Mapping[str, Any]) -> float | None:
    try:
        return float((info.get("format") or {})["duration"])
    except KeyError, TypeError, ValueError:
        return None


def sample_starts(info: Mapping[str, Any]) -> list[float]:
    """З яких секунд читати пакети, щоб виміряти переплетення."""
    duration = _duration(info) or 0.0
    return sorted({round(duration * point, 3) for point in _SAMPLE_POINTS})


def interleave_gap(
    info: Mapping[str, Any],
    packets: Sequence[Mapping[str, Any]],
    starts: Sequence[float],
) -> int | None:
    """Найбільша відстань у файлі між відео й аудіо в одному вікні часу; `None` — не виміряти."""
    video = next((s["index"] for s in _streams(info, "video")), None)
    audio = {s["index"] for s in _streams(info, "audio")}
    if video is None or not audio:
        return None
    # У кожному вікні — найраніша позиція пакета кожної доріжки; пакети до початку вікна
    # (відео стартує з попереднього ключового кадру) не рахуються.
    windows: list[dict[int, int]] = [{} for _ in starts]
    for packet in packets:
        try:
            pts, position = float(packet["pts_time"]), int(packet["pos"])
        except KeyError, ValueError:
            continue
        for first, start in zip(windows, starts, strict=True):
            if start <= pts <= start + SAMPLE_SECONDS:
                index = packet["stream_index"]
                first[index] = min(first.get(index, position), position)
                break
    gaps = [
        abs(window[track] - window[video])
        for window in windows
        if video in window
        for track in audio
        if track in window
    ]
    return max(gaps, default=None)
