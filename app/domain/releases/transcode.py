"""Причини перекодування, які називає Jellyfin (`TranscodeReasons`), людськими словами."""

from collections.abc import Iterable


def reason_texts(codes: Iterable[str]) -> list[str]:
    raise NotImplementedError
