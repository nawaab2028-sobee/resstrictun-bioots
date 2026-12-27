"""
Central FloodWait handling.

The deadline is remembered per (account, request type), so no other task repeats a
request Telegram has already refused. Waiting is visible to the user and cancellable.
"""
import asyncio
import os
import time

from engine.speedlimit import FLOOD_ERRORS
from logger import LOGGER

logger = LOGGER(__name__)

MAX_FLOOD_WAIT = int(os.environ.get("MAX_FLOOD_WAIT", "3600"))  # longer than this -> stop the task
_UNTIL = {}
QUIET_SECONDS = 60  # shorter pauses are waited out without telling the user


class FloodTooLong(Exception):
    def __init__(self, seconds):
        super().__init__(f"Telegram asked to wait {seconds} seconds")
        self.seconds = seconds


def block(key, error):
    seconds = int(getattr(error, "value", 5) or 5) + 2
    _UNTIL[key] = max(_UNTIL.get(key, 0), time.monotonic() + seconds)
    logger.warning(f"FloodWait {seconds}s on {key}")


def remaining(key):
    return max(0.0, _UNTIL.get(key, 0) - time.monotonic())


async def wait(key, on_wait=None):
    while True:
        left = remaining(key)
        if left <= 0:
            return
        if left > MAX_FLOOD_WAIT:
            raise FloodTooLong(int(left))
        if on_wait and left > QUIET_SECONDS:
            try:
                await on_wait(int(left) + 1)
            except Exception:
                pass
        await asyncio.sleep(min(left, 10))


async def run(key, factory, on_wait=None):
    """factory() -> a fresh coroutine for the request (called again after a wait)."""
    while True:
        await wait(key, on_wait)
        try:
            return await factory()
        except FLOOD_ERRORS as e:
            block(key, e)
