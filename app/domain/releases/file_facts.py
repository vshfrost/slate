"""Технічні дані файлу роздачі для журналу: `None` — невідомо, а не нуль."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class VideoFacts:
    codec: str | None = None
    width: int | None = None
    height: int | None = None
    hdr: str | None = None  # «HDR10», «HLG», «Dolby Vision P8», «SDR»
    frame_rate: float | None = None
    bitrate: int | None = None  # біт/с


@dataclass(frozen=True, slots=True)
class AudioFacts:
    language: str | None = None
    codec: str | None = None
    channels: int | None = None
    bitrate: int | None = None  # біт/с
    title: str | None = None


@dataclass(frozen=True, slots=True)
class SubtitleFacts:
    language: str | None = None
    format: str | None = None
    title: str | None = None


@dataclass(frozen=True, slots=True)
class FileFacts:
    duration: float | None = None  # секунд
    video: VideoFacts | None = None
    audio: tuple[AudioFacts, ...] = ()
    subtitles: tuple[SubtitleFacts, ...] = ()
