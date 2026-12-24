"""Причини перекодування, які називає Jellyfin (`TranscodeReasons`), людськими словами."""

from collections.abc import Iterable
from typing import Final

_VIDEO_LIMITS: Final = "браузер не тягне параметри відео цього файлу"
_AUDIO_LIMITS: Final = "браузер не тягне параметри звуку цього файлу"
_BITRATE: Final = "бітрейт файлу завеликий для браузера"
_REASONS: Final = {
    "ContainerNotSupported": "браузер не вміє цей контейнер файлу",
    "VideoCodecNotSupported": "браузер не вміє відео цього кодека",
    "AudioCodecNotSupported": "браузер не вміє звук цього кодека",
    "SubtitleCodecNotSupported": "браузер не вміє ці субтитри",
    "VideoRangeTypeNotSupported": "браузер не вміє HDR чи Dolby Vision цього файлу",
    "ContainerBitrateExceedsLimit": _BITRATE,
    "VideoBitrateNotSupported": _BITRATE,
    "AudioBitrateNotSupported": _BITRATE,
    "VideoProfileNotSupported": _VIDEO_LIMITS,
    "VideoLevelNotSupported": _VIDEO_LIMITS,
    "VideoResolutionNotSupported": _VIDEO_LIMITS,
    "VideoBitDepthNotSupported": _VIDEO_LIMITS,
    "VideoFramerateNotSupported": _VIDEO_LIMITS,
    "AudioChannelsNotSupported": _AUDIO_LIMITS,
    "AudioProfileNotSupported": _AUDIO_LIMITS,
    "AudioSampleRateNotSupported": _AUDIO_LIMITS,
    "AudioBitDepthNotSupported": _AUDIO_LIMITS,
}


def reason_texts(codes: Iterable[str]) -> list[str]:
    """Пояснення без повторів, у порядку Jellyfin; невідомий код називається як є."""
    return list(
        dict.fromkeys(
            _REASONS.get(code, f"причина від Jellyfin: {code}") for code in codes
        )
    )
