"""Технічні дані файлу роздачі для журналу: `None` — невідомо, а не нуль."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any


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
    spatial: str | None = None  # «Dolby Atmos», «DTS:X»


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


def facts_to_json(facts: FileFacts) -> dict[str, Any]:
    return asdict(facts)


def facts_from_json(data: Mapping[str, Any]) -> FileFacts:
    video = data.get("video")
    return FileFacts(
        duration=data.get("duration"),
        video=None if video is None else VideoFacts(**video),
        audio=tuple(AudioFacts(**track) for track in data.get("audio") or ()),
        subtitles=tuple(
            SubtitleFacts(**track) for track in data.get("subtitles") or ()
        ),
    )
