"""Задача перевірки запису листа очікування: її вид і дані."""

from application.ports.job_queue import JsonValue
from application.ports.waitlist import WaitEntry

WAIT_CHECK_JOB = "wait_check"


def check_payload(entry: WaitEntry) -> dict[str, JsonValue]:
    return {
        "wait_id": entry.id.hex,
        "user_id": None if entry.user_id is None else str(entry.user_id),
    }
