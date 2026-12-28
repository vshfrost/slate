"""Крапка «нове» на постері: та сама, що на стіні борди."""


class PillowPosterDot:
    def apply(self, image: bytes, content_type: str) -> tuple[bytes, str]:
        raise NotImplementedError
