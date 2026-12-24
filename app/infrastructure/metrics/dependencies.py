"""Чи відповідає апка, з якою працює slate."""


class HttpDependency:
    def __init__(self, *, app: str, url: str) -> None:
        self.app = app
        self._url = url

    def up(self) -> bool:
        raise NotImplementedError
