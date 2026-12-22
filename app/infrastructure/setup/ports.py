"""Чи вільний порт сервера."""


class LocalPorts:
    def is_busy(self, port: int) -> bool:
        raise NotImplementedError
