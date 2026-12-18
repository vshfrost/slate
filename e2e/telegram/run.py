"""Запуск процесу slate з каналом telegram у стеку E2E: `python /run_telegram.py <модуль>`.

Код slate той самий, з образу. Підмінено лише адресу Telegram Bot API (вона зашита в адаптері) —
на фейковий Telegram зі змінної E2E_TELEGRAM_API.
"""

import os
import runpy
import sys

from infrastructure.telegram import api

api.API_URL = os.environ["E2E_TELEGRAM_API"]
runpy.run_module(sys.argv[1], run_name="__main__", alter_sys=True)
