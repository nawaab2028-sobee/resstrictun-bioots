"""
FloodWait handling for API requests (fetching, sending, login export).
File transfer requests use the per-account gate in engine.speedlimit.

The deadline is remembered per (account, request type), so no other task repeats a
request Telegram has already refused. Waiting is cancellable.
"""
import asyncio
import time

from engine.speedlimit import MAX_FLOOD_WAIT, QUIET_SECONDS, FloodTooLong, is_flood
from logger import LOGGER

logger = LOGGER(__name__)

_UNTIL = {}


def block(key, error):
    seconds = int(getattr(error, "value", 5) or 5)
    now = time.monotonic()
    if now >= _UNTIL.get(key, 0):  # one log line per pause
        logger.warning(f"{type(error).__name__} {seconds}s on {key}")
    _UNTIL[key] = max(_UNTIL.get(key, 0), now + seconds + 0.5)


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
        except Exception as e:
            if not is_flood(e):
                raise
            block(key, e)
