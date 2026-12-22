"""Чи вільний порт сервера."""

import socket
from contextlib import closing


class LocalPorts:
    def is_busy(self, port: int) -> bool:
        """Спроба зайняти порт на всіх адресах: служба, що вже слухає, не дасть."""
        with closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)) as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind(("0.0.0.0", port))  # noqa: S104 — перевіряємо всі адреси
            except OSError:
                return True
        return False
