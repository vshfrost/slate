"""Перенесення даних старого агента: `python -m bootstrap.import_legacy <тека>`."""

from collections.abc import Sequence

from application.ports.media import TitleCatalog


def main(
    arguments: Sequence[str] | None = None, *, catalog: TitleCatalog | None = None
) -> int:
    pass
